"""L5 memory: SQLite-backed conversation memory.

Two distinct kinds of memory are kept per session (session_id):

* Long-term **criteria profile** (`profile` table): structured user criteria such as category, monthly income,
  age, fee / balance limits and soft preferences. It survives process restarts, so a user who comes back with
  the same session id is not asked again. Every change is written to `profile_events` (an audit trail that is
  also shown in the transcripts as evidence of memory updates).
* Short-term **working memory** (`working_state` + `turns`): the last shortlist shown to the user (needed to
  resolve "the second one", "compare them"), the product currently in focus, and the recent dialogue turns that
  are passed to the LLM as a sliding window.

Owner: Lanjewar Ruchika Murlidhar (2025ab05091)
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (
    session_id TEXT NOT NULL,
    key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    source_turn INTEGER,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (session_id, key)
);
CREATE TABLE IF NOT EXISTS profile_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    turn_no INTEGER,
    key TEXT NOT NULL,
    action TEXT NOT NULL,          -- set | update | forget | reset
    old_json TEXT,
    new_json TEXT,
    ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turns (
    session_id TEXT NOT NULL,
    turn_no INTEGER NOT NULL,
    role TEXT NOT NULL,            -- user | assistant
    text TEXT NOT NULL,
    intent TEXT,
    meta_json TEXT,
    ts TEXT NOT NULL,
    PRIMARY KEY (session_id, turn_no, role)
);
CREATE TABLE IF NOT EXISTS working_state (
    session_id TEXT NOT NULL,
    key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (session_id, key)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MemoryStore:
    """Thin, explicit data-access layer over SQLite. One instance can serve many sessions."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()  # FastAPI may call from worker threads
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    # ------------------------------------------------------------------ sessions
    def ensure_session(self, session_id: str) -> bool:
        """Create the session row if needed. Returns True when the session already existed (returning user)."""
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM sessions WHERE session_id=?", (session_id,)).fetchone()
            if row is None:
                self._conn.execute("INSERT INTO sessions VALUES (?,?,?)", (session_id, _now(), _now()))
                self._conn.commit()
                return False
            return True

    def _touch(self, session_id: str) -> None:
        self._conn.execute("UPDATE sessions SET updated_at=? WHERE session_id=?", (_now(), session_id))

    # ------------------------------------------------------------------ long-term criteria profile
    def get_profile(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT key, value_json FROM profile WHERE session_id=? ORDER BY key", (session_id,)
            ).fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}

    def update_profile(self, session_id: str, updates: dict[str, Any], turn_no: int | None = None) -> list[dict]:
        """Upsert criteria. List values (preferences) are merged as a set union. Returns the list of real changes."""
        changes: list[dict] = []
        current = self.get_profile(session_id)
        with self._lock:
            for key, new in updates.items():
                if new is None:
                    continue
                old = current.get(key)
                if isinstance(new, list):
                    merged = sorted(set(old or []) | set(new))
                    new = merged
                if old == new:
                    continue
                self._conn.execute(
                    "INSERT INTO profile VALUES (?,?,?,?,?) ON CONFLICT(session_id,key) DO UPDATE SET "
                    "value_json=excluded.value_json, source_turn=excluded.source_turn, updated_at=excluded.updated_at",
                    (session_id, key, json.dumps(new), turn_no, _now()),
                )
                action = "set" if old is None else "update"
                self._log_event(session_id, turn_no, key, action, old, new)
                changes.append({"key": key, "action": action, "old": old, "new": new})
            self._touch(session_id)
            self._conn.commit()
        return changes

    def forget(self, session_id: str, keys: list[str], turn_no: int | None = None) -> list[dict]:
        changes: list[dict] = []
        current = self.get_profile(session_id)
        with self._lock:
            for key in keys:
                if key in current:
                    self._conn.execute("DELETE FROM profile WHERE session_id=? AND key=?", (session_id, key))
                    self._log_event(session_id, turn_no, key, "forget", current[key], None)
                    changes.append({"key": key, "action": "forget", "old": current[key], "new": None})
            self._touch(session_id)
            self._conn.commit()
        return changes

    def reset(self, session_id: str, turn_no: int | None = None) -> list[dict]:
        """Forget the whole profile and working memory (dialogue history is kept for audit)."""
        changes = self.forget(session_id, list(self.get_profile(session_id).keys()), turn_no)
        with self._lock:
            self._conn.execute("DELETE FROM working_state WHERE session_id=?", (session_id,))
            self._log_event(session_id, turn_no, "*", "reset", None, None)
            self._conn.commit()
        return changes

    def events(self, session_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT turn_no, key, action, old_json, new_json, ts FROM profile_events WHERE session_id=? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [
            {"turn": r["turn_no"], "key": r["key"], "action": r["action"],
             "old": json.loads(r["old_json"]) if r["old_json"] else None,
             "new": json.loads(r["new_json"]) if r["new_json"] else None, "ts": r["ts"]}
            for r in rows
        ]

    def _log_event(self, session_id, turn_no, key, action, old, new) -> None:
        self._conn.execute(
            "INSERT INTO profile_events (session_id, turn_no, key, action, old_json, new_json, ts) VALUES (?,?,?,?,?,?,?)",
            (session_id, turn_no, key, action,
             json.dumps(old) if old is not None else None,
             json.dumps(new) if new is not None else None, _now()),
        )

    # ------------------------------------------------------------------ dialogue turns
    def next_turn_no(self, session_id: str) -> int:
        with self._lock:
            row = self._conn.execute("SELECT MAX(turn_no) AS m FROM turns WHERE session_id=?", (session_id,)).fetchone()
        return (row["m"] or 0) + 1

    def add_turn(self, session_id: str, turn_no: int, role: str, text: str,
                 intent: str | None = None, meta: dict | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO turns VALUES (?,?,?,?,?,?,?)",
                (session_id, turn_no, role, text, intent, json.dumps(meta or {}), _now()),
            )
            self._touch(session_id)
            self._conn.commit()

    def recent_turns(self, session_id: str, n_turns: int) -> list[dict]:
        """The last n user/assistant messages in chronological order (sliding window for the LLM prompt)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT turn_no, role, text FROM turns WHERE session_id=? "
                "ORDER BY turn_no DESC, CASE role WHEN 'assistant' THEN 0 ELSE 1 END LIMIT ?",
                (session_id, n_turns),
            ).fetchall()
        return [{"turn": r["turn_no"], "role": r["role"], "text": r["text"]} for r in reversed(rows)]

    # ------------------------------------------------------------------ short-term working state
    def set_state(self, session_id: str, key: str, value: Any) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO working_state VALUES (?,?,?,?) ON CONFLICT(session_id,key) DO UPDATE SET "
                "value_json=excluded.value_json, updated_at=excluded.updated_at",
                (session_id, key, json.dumps(value), _now()),
            )
            self._conn.commit()

    def get_state(self, session_id: str, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute(
                "SELECT value_json FROM working_state WHERE session_id=? AND key=?", (session_id, key)
            ).fetchone()
        return json.loads(row["value_json"]) if row else default

    def close(self) -> None:
        with self._lock:
            self._conn.close()
