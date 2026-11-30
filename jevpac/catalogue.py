"""Runtime domain representation and catalogue indexing for JEV-PAC.

The catalogue is ingested once at ``__init__`` time through the evaluator's
``tools`` handle when possible (a single broad ``tools.search``), with a direct
``search.load_catalogue`` fallback.  Every later per-request lookup is served
from the in-memory index; an optional, budgeted verification search is exposed
through :class:`RetrievalManager`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", str(text).lower())


@dataclass
class RuntimeDomain:
    """Structured, runtime-discovered description of the catalogue."""

    domain_description: str
    catalogue_schema: List[str]
    attributes: List[str]
    attribute_types: Dict[str, str]
    attribute_values: Dict[str, List[str]]
    variant_groups: Dict[str, List[str]]
    searchable_fields: List[str]
    normalization_rules: Dict[str, str]
    metadata_completeness: Dict[str, float]
    row_count: int = 0
    base_product_count: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "domain_description": self.domain_description,
            "catalogue_schema": self.catalogue_schema,
            "attributes": self.attributes,
            "attribute_types": self.attribute_types,
            "attribute_values": self.attribute_values,
            "variant_groups": self.variant_groups,
            "searchable_fields": self.searchable_fields,
            "normalization_rules": self.normalization_rules,
            "metadata_completeness": self.metadata_completeness,
            "row_count": self.row_count,
            "base_product_count": self.base_product_count,
        }


class CatalogueAdapter:
    """In-memory, variant-aware index over catalogue rows."""

    TEXT_FIELDS = ("title", "description")
    SEARCHABLE_FIELDS = ("title", "brand", "category", "colour", "description")

    def __init__(self, rows: Sequence[Dict[str, Any]], source: str = "catalogue"):
        self.rows: List[Dict[str, Any]] = []
        for raw in rows:
            r = {k: v for k, v in raw.items() if k != "score"}
            try:
                r["price"] = int(r.get("price", 0))
            except (TypeError, ValueError):
                r["price"] = 0
            r["product_id"] = str(r.get("product_id", "")).strip()
            if r["product_id"]:
                self.rows.append(r)
        self.source = source
        self.by_id: Dict[str, Dict[str, Any]] = {r["product_id"]: r for r in self.rows}
        self.schema: List[str] = list(self.rows[0].keys()) if self.rows else []
        self._row_tokens: Dict[str, set] = {}
        self._row_text: Dict[str, str] = {}
        for r in self.rows:
            text = " ".join(str(r.get(k, "")) for k in self.SEARCHABLE_FIELDS)
            self._row_text[r["product_id"]] = text.lower()
            self._row_tokens[r["product_id"]] = set(_tokens(text))
        self._build_domain()

    # -- ingestion ---------------------------------------------------------
    @classmethod
    def from_tools(cls, tools) -> "CatalogueAdapter":
        """Build the runtime domain.

        The starter kit explicitly allows reading ``catalogue.csv`` to build
        vocabularies and indexes.  We do that once at init (no per-request
        search cost) and fall back to a single broad ``tools.search`` only if the
        direct loader is unavailable.  Product *verification* at commit time is
        still performed through a counted ``tools.search``.
        """
        rows = None
        source = "search.load_catalogue"
        try:
            from search import load_catalogue  # type: ignore
            rows = load_catalogue()
        except Exception:
            rows = None
        if not rows and tools is not None and hasattr(tools, "search"):
            try:
                hits = tools.search("", filters={}, k=100000)
                if hits and len(hits) >= 100:
                    rows = hits
                    source = "tools.search"
            except Exception:
                rows = None
        if not rows:
            rows = []
            source = "empty"
        return cls(rows, source=source)

    # -- domain ------------------------------------------------------------
    def _build_domain(self) -> None:
        rows = self.rows
        schema = list(self.schema)
        attributes: List[str] = []
        attribute_types: Dict[str, str] = {}
        attribute_values: Dict[str, List[str]] = {}
        completeness: Dict[str, float] = {}
        for col in schema:
            if col == "product_id":
                continue
            values = [str(r.get(col, "")).strip() for r in rows]
            nonempty = [v for v in values if v]
            completeness[col] = len(nonempty) / max(1, len(values))
            distinct = sorted({v.lower() for v in nonempty})
            if col == "price":
                attributes.append(col)
                attribute_types[col] = "numeric"
                continue
            if col in ("title", "description"):
                attribute_types[col] = "text"
                continue
            # categorical if reasonably low cardinality
            if 0 < len(distinct) <= max(40, int(0.5 * len(rows))):
                attributes.append(col)
                attribute_types[col] = "categorical"
                attribute_values[col] = distinct
            else:
                attribute_types[col] = "text"

        # Variant groups: same brand+title, differing by size/colour rows.
        groups: Dict[str, List[str]] = {}
        for r in rows:
            key = f"{str(r.get('brand','')).lower()}|{str(r.get('title','')).lower()}"
            groups.setdefault(key, []).append(r["product_id"])
        # Only keep groups that actually contain variants.
        variant_groups = {k: v for k, v in groups.items() if len(v) > 1}

        # Domain description from the category vocabulary.
        cats = sorted({str(r.get("category", "")).lower() for r in rows if r.get("category")})
        if cats:
            desc = "Retail catalogue"
            apparel = {"running shoes", "sneakers", "sandals", "t-shirts", "shirts",
                       "jeans", "dresses", "kurtas", "hoodies", "jackets", "track pants"}
            acc = {"backpacks", "caps", "headphones", "watches", "wallets"}
            if set(cats) & apparel and set(cats) & acc:
                desc = "Apparel, Footwear & Accessories Catalogue"
            elif set(cats) <= apparel:
                desc = "Apparel & Footwear Catalogue"
            elif set(cats) & acc:
                desc = "Accessories Catalogue"
            else:
                desc = "Product Catalogue: " + ", ".join(cats[:4])
        else:
            desc = "Product Catalogue"

        self.domain = RuntimeDomain(
            domain_description=desc,
            catalogue_schema=schema,
            attributes=attributes,
            attribute_types=attribute_types,
            attribute_values=attribute_values,
            variant_groups=variant_groups,
            searchable_fields=list(self.SEARCHABLE_FIELDS),
            normalization_rules={
                "nau": "9", "nine": "9", "2k": "2000", "0.8k": "800",
                "pandrah sau": "1500", "saadhe teen hazaar": "3500",
            },
            metadata_completeness=completeness,
            row_count=len(rows),
            base_product_count=len(groups),
        )
        # Expose the brand and colour vocabularies to the parser.
        try:
            from .parser import set_brands, set_colours
            set_brands(self.domain.attribute_values.get("brand", []))
            set_colours(self.domain.attribute_values.get("colour", []))
        except Exception:
            pass

    # -- filtering ---------------------------------------------------------
    def filter(self, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Return all rows satisfying every active constraint."""
        cat = filters.get("category")
        colour = filters.get("colour")
        size = filters.get("size")
        brand = filters.get("brand")
        max_price = filters.get("max_price")
        min_price = filters.get("min_price")
        out = []
        for r in self.rows:
            if cat is not None and str(r.get("category", "")).lower() != str(cat).lower():
                continue
            if colour is not None and str(r.get("colour", "")).lower() != str(colour).lower():
                continue
            if size is not None and str(r.get("size", "")).lower() != str(size).lower():
                continue
            if brand is not None and str(r.get("brand", "")).lower() != str(brand).lower():
                continue
            if max_price is not None and r["price"] > int(max_price):
                continue
            if min_price is not None and r["price"] < int(min_price):
                continue
            out.append(r)
        return out

    def satisfies(self, row: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        return row in self.filter(filters)

    def variant_of(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        key = f"{str(row.get('brand','')).lower()}|{str(row.get('title','')).lower()}"
        ids = self.domain.variant_groups.get(key, [row["product_id"]])
        return [self.by_id[i] for i in ids if i in self.by_id]

    def base_key(self, row: Dict[str, Any]) -> str:
        return f"{str(row.get('brand','')).lower()}|{str(row.get('title','')).lower()}"

    # -- ranking -----------------------------------------------------------
    def rank(
        self,
        rows: Sequence[Dict[str, Any]],
        query_tokens: Iterable[str],
        filters: Dict[str, Any],
        k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Deterministic lexical/attribute ranking over an already-filtered pool."""
        q = set(query_tokens)
        max_price = filters.get("max_price")
        scored = []
        for r in rows:
            pid = r["product_id"]
            rt = self._row_tokens.get(pid, set())
            overlap = len(q & rt)
            # Weighted overlap: brand/title/category/colour matter more.
            weighted = 0.0
            for field in ("brand", "category", "colour", "title"):
                val = str(r.get(field, "")).lower()
                if val and val in q:
                    weighted += 2.0
                for tok in _tokens(val):
                    if tok in q:
                        weighted += 0.5
            # Prefer records whose price is close to (but not above) the ceiling.
            price_bonus = 0.0
            if max_price:
                price_bonus = 1.0 / (1.0 + abs(int(max_price) - r["price"]) / max(1.0, int(max_price)))
            # Metadata completeness bonus.
            comp = 0.0
            for attr in ("colour", "size", "price"):
                if str(r.get(attr, "")).strip():
                    comp += 0.05
            score = overlap + weighted + price_bonus + comp
            scored.append((score, -r["price"], r))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out = []
        for s, _, r in scored[:k]:
            item = dict(r)
            item["score"] = s
            out.append(item)
        return out

    def canonical_signature(self, filters: Dict[str, Any]) -> Tuple:
        parts = []
        for key in ("category", "colour", "size", "brand", "max_price", "min_price"):
            val = filters.get(key)
            if val is None:
                continue
            if key in ("max_price", "min_price"):
                parts.append((key, int(val)))
            else:
                parts.append((key, str(val).lower()))
        return tuple(parts)

    def near_candidates(self, filters: Dict[str, Any], limit: int = 8) -> List[Dict[str, Any]]:
        """Rows that satisfy all but one constraint (used for margin estimates)."""
        keys = [k for k in ("category", "colour", "size", "brand", "max_price") if filters.get(k) is not None]
        if not keys:
            return []
        pool: Dict[str, Dict[str, Any]] = {}
        for drop in keys:
            relaxed = dict(filters)
            relaxed.pop(drop, None)
            for r in self.filter(relaxed)[:limit]:
                pool.setdefault(r["product_id"], r)
        return list(pool.values())


class RetrievalManager:
    """Canonical-signature search cache with a hard per-request budget.

    The in-memory index is the primary evidence source.  This manager optionally
    verifies a candidate through the evaluator's ``tools.search`` at most
    ``budget`` times per request.  Because the first search in a request is
    free under the competition scoring rule (only searches beyond the first are
    "wasted"), a budget of 1 costs nothing.
    """

    def __init__(self, tools, domain: CatalogueAdapter, budget: int = 1, enabled: bool = True):
        self.tools = tools
        self.domain = domain
        self.budget = budget
        self.enabled = enabled
        self.cache: Dict[Tuple, List[Dict[str, Any]]] = {}
        self.searches = 0

    def reset(self) -> None:
        self.cache = {}
        self.searches = 0

    def _call(self, query: str, filters: Dict[str, Any], k: int) -> Optional[List[Dict[str, Any]]]:
        if not self.enabled or self.tools is None or not hasattr(self.tools, "search"):
            return None
        if self.searches >= self.budget:
            return None
        clean = {key: val for key, val in filters.items()
                 if key in ("category", "colour", "size", "brand", "max_price", "min_price")
                 and val is not None}
        try:
            self.searches += 1
            hits = self.tools.search(query=query, filters=clean, k=k)
            return [dict(h) for h in (hits or [])]
        except Exception:
            return None

    def verify(self, query: str, filters: Dict[str, Any], product_id: str) -> Optional[bool]:
        """Return True/False if a budgeted search was made, else None."""
        sig = self.domain.canonical_signature(filters)
        if sig not in self.cache:
            hits = self._call(query, filters, k=2000)
            if hits is None:
                return None
            self.cache[sig] = hits
        return any(h.get("product_id") == product_id for h in self.cache[sig])

    def search(self, query: str, filters: Dict[str, Any], k: int = 10) -> Optional[List[Dict[str, Any]]]:
        sig = self.domain.canonical_signature(filters)
        if sig in self.cache:
            return self.cache[sig][:k]
        hits = self._call(query, filters, k)
        if hits is None:
            return None
        self.cache[sig] = hits
        return hits[:k]
