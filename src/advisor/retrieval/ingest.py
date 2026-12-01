"""L6 ingestion: load the product catalogue and split every product into section-level chunks.

Each product page has five sections (overview, features, interest, fees, eligibility). One chunk per section keeps
chunks short (one topic each), lets answers cite the exact section, e.g. [CC-03 §fees], and lets the
"tell me the fees of the second one" path retrieve only the fees chunk of that product.

Owner: Keerthi Lokesh Sai Arjun (2025aa05722)
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from advisor.memory.extractor import CATEGORY_LABELS

SECTIONS = ("overview", "features", "interest", "fees", "eligibility")
REQUIRED_FIELDS = ("id", "bank", "name", "category", "sections", "tags")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str        # e.g. "CC-03#fees"
    product_id: str
    section: str
    text: str            # text that is embedded and shown to the LLM

    def to_dict(self) -> dict:
        return asdict(self)


def catalogue_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def load_catalogue(path: Path) -> dict[str, dict]:
    """Load and validate the catalogue. Returns {product_id: product}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    products: dict[str, dict] = {}
    for p in data["products"]:
        missing = [f for f in REQUIRED_FIELDS if f not in p]
        if missing:
            raise ValueError(f"product {p.get('id', '?')} is missing fields {missing}")
        if p["category"] not in CATEGORY_LABELS:
            raise ValueError(f"product {p['id']} has unknown category {p['category']}")
        if set(p["sections"]) != set(SECTIONS):
            raise ValueError(f"product {p['id']} must have sections {SECTIONS}")
        if p["id"] in products:
            raise ValueError(f"duplicate product id {p['id']}")
        products[p["id"]] = p
    return products


def build_chunks(products: dict[str, dict]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for pid, p in products.items():
        header = f"{p['name']} ({p['bank']}, {CATEGORY_LABELS[p['category']]})"
        for section in SECTIONS:
            body = p["sections"][section]
            if section == "overview":
                # tags help semantic matching of short keyword-like queries ("lounge", "zero balance")
                body = f"{body} Keywords: {', '.join(t.replace('_', ' ') for t in p['tags'])}."
            chunks.append(Chunk(f"{pid}#{section}", pid, section, f"{header} - {section}: {body}"))
    return chunks
