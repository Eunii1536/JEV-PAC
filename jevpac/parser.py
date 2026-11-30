"""Text normalisation and incremental constraint parsing for JEV-PAC.

The parser is deliberately deterministic and stdlib-only.  It is re-run over the
whole prefix on every ``observe`` call (prefixes are tiny, so this is cheap) and
uses *last mention wins* semantics.  That single rule resolves almost every
mid-request correction without special cases:

    "black running shoes, no wait, white"      -> colour = white
    "size M, oops, XS"                          -> size = XS
    "by Pacevo ... actually, make it Kudova"    -> brand = kudova

The parser also reports structural signals (revision cue, dangling modifier,
incomplete trailing price) that the commit controller uses to decide whether it
is safe to show a product yet.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Lexicons
# ---------------------------------------------------------------------------

BOUNDARY = "|"

CATEGORY_PHRASES: Dict[Tuple[str, ...], str] = {
    # running shoes
    ("running", "shoes"): "running shoes",
    ("running", "shoe"): "running shoes",
    ("running", "sneakers"): "running shoes",
    ("running", "sneaker"): "running shoes",
    ("running", "trainers"): "running shoes",
    ("running",): "running shoes",
    ("jogging", "shoes"): "running shoes",
    ("jogging", "sneakers"): "running shoes",
    ("jogging", "trainers"): "running shoes",
    ("jogging",): "running shoes",
    ("runners",): "running shoes",
    ("runner",): "running shoes",
    # sneakers
    ("casual", "shoes"): "sneakers",
    ("casual", "shoe"): "sneakers",
    ("casual", "sneakers"): "sneakers",
    ("casual", "sneaker"): "sneakers",
    ("casual", "trainers"): "sneakers",
    ("sneakers",): "sneakers",
    ("sneaker",): "sneakers",
    ("trainers",): "sneakers",
    ("trainer",): "sneakers",
    ("kicks",): "sneakers",
    ("shoes",): "sneakers",
    ("shoe",): "sneakers",
    # sandals
    ("slides",): "sandals",
    ("slide",): "sandals",
    ("floaters",): "sandals",
    ("floater",): "sandals",
    ("sandals",): "sandals",
    ("sandal",): "sandals",
    ("chappals",): "sandals",
    ("chappal",): "sandals",
    ("slippers",): "sandals",
    ("slipper",): "sandals",
    ("flip", "flops"): "sandals",
    ("flip", "flop"): "sandals",
    ("hawai", "chappal"): "sandals",
    # t-shirts
    ("tshirts",): "t-shirts",
    ("tshirt",): "t-shirts",
    ("tee",): "t-shirts",
    ("tees",): "t-shirts",
    # shirts
    ("shirts",): "shirts",
    ("shirt",): "shirts",
    ("casual", "shirt"): "shirts",
    ("formal", "shirt"): "shirts",
    # jeans
    ("jeans",): "jeans",
    ("jean",): "jeans",
    ("denims",): "jeans",
    ("denim",): "jeans",
    # dresses
    ("dresses",): "dresses",
    ("dress",): "dresses",
    ("gown",): "dresses",
    ("gowns",): "dresses",
    ("frock",): "dresses",
    ("frocks",): "dresses",
    # kurtas
    ("kurtas",): "kurtas",
    ("kurta",): "kurtas",
    ("kurtis",): "kurtas",
    ("kurti",): "kurtas",
    # hoodies
    ("hoodies",): "hoodies",
    ("hoodie",): "hoodies",
    ("hoody",): "hoodies",
    ("hooded", "sweatshirt"): "hoodies",
    ("hooded", "sweatshirts"): "hoodies",
    ("sweatshirt",): "hoodies",
    ("sweatshirts",): "hoodies",
    ("pullover",): "hoodies",
    ("pullovers",): "hoodies",
    # jackets
    ("jackets",): "jackets",
    ("jacket",): "jackets",
    ("windbreaker",): "jackets",
    ("windbreakers",): "jackets",
    ("overcoat",): "jackets",
    # track pants
    ("trackpants",): "track pants",
    ("trackpant",): "track pants",
    ("track", "pants"): "track pants",
    ("track", "pant"): "track pants",
    ("joggers",): "track pants",
    ("jogger",): "track pants",
    ("sweatpants",): "track pants",
    ("sweatpant",): "track pants",
    # backpacks
    ("backpacks",): "backpacks",
    ("backpack",): "backpacks",
    ("rucksack",): "backpacks",
    ("rucksacks",): "backpacks",
    ("knapsack",): "backpacks",
    ("knapsacks",): "backpacks",
    ("bag", "pack"): "backpacks",
    ("bags", "pack"): "backpacks",
    ("bag",): "backpacks",
    ("bags",): "backpacks",
    # caps
    ("caps",): "caps",
    ("cap",): "caps",
    ("hat",): "caps",
    ("hats",): "caps",
    ("beanie",): "caps",
    # headphones
    ("headphones",): "headphones",
    ("headphone",): "headphones",
    ("headset",): "headphones",
    ("headsets",): "headphones",
    ("earphones",): "headphones",
    ("earphone",): "headphones",
    ("earbuds",): "headphones",
    ("earbud",): "headphones",
    # watches
    ("watches",): "watches",
    ("watch",): "watches",
    ("wristwatch",): "watches",
    ("wristwatches",): "watches",
    ("wrist", "watch"): "watches",
    ("smartwatch",): "watches",
    ("smartwatches",): "watches",
    # wallets
    ("wallets",): "wallets",
    ("wallet",): "wallets",
    ("purse",): "wallets",
    ("purses",): "wallets",
}

COLOUR_PHRASES: Dict[Tuple[str, ...], str] = {
    ("navy", "blue"): "navy",
    ("olive", "green"): "olive",
    ("grey", "blue"): "grey",
    ("gray", "blue"): "grey",
    ("sky", "blue"): "blue",
    ("royal", "blue"): "blue",
    ("dark", "blue"): "navy",
    ("light", "blue"): "blue",
    ("dark", "green"): "green",
    ("light", "green"): "green",
    ("dark", "grey"): "grey",
    ("dark", "gray"): "grey",
    ("light", "grey"): "grey",
    ("light", "gray"): "grey",
}

# Base colour vocabulary.  The catalogue adapter can extend this at runtime via
# ``set_colours``; these defaults keep the parser useful on its own.
COLOUR_VOCAB = {
    "beige", "black", "blue", "brown", "gold", "green", "grey", "gray",
    "maroon", "navy", "olive", "pink", "red", "silver", "tan", "white",
    "yellow", "orange", "purple", "teal", "cream", "peach",
}

# Injected by the catalogue adapter at init time.
_BRAND_PHRASES: Dict[Tuple[str, ...], str] = {}
_COLOUR_VOCAB: set = set(COLOUR_VOCAB)

COLOUR_ALIASES: Dict[str, str] = {
    # spelling / inflection
    "gray": "grey",
    "golden": "gold",
    # Hinglish / transliterations
    "kala": "black",
    "kaala": "black",
    "kaali": "black",
    "safed": "white",
    "safaid": "white",
    "neela": "blue",
    "nila": "blue",
    "neeli": "blue",
    "hara": "green",
    "hari": "green",
    "peela": "yellow",
    "pila": "yellow",
    "peeli": "yellow",
    "laal": "red",
    "lal": "red",
    "gulabi": "pink",
    "bhura": "brown",
    "bhuraa": "brown",
    "sunehra": "gold",
    "sunhara": "gold",
    "chandi": "silver",
    "chaandi": "silver",
    # common English synonyms
    "crimson": "red",
    "scarlet": "red",
    "ivory": "white",
    "charcoal": "grey",
    "ash": "grey",
    "wine": "maroon",
    "burgundy": "maroon",
    "cream": "beige",
    "khaki": "beige",
    "mustard": "yellow",
    "rust": "brown",
}

SIZE_WORD_ALIASES: Dict[str, str] = {
    "small": "S",
    "medium": "M",
    "large": "L",
    "xs": "XS",
    "s": "S",
    "m": "M",
    "l": "L",
    "xl": "XL",
    "xxl": "XXL",
    "2xl": "XXL",
    "3xl": "XXXL",
}

SIZE_PHRASES: Dict[Tuple[str, ...], str] = {
    ("extra", "small"): "XS",
    ("extra", "large"): "XL",
    ("double", "xl"): "XXL",
    ("double", "extra", "large"): "XXL",
    ("extra", "extra", "large"): "XXL",
    ("triple", "xl"): "XXXL",
}

SIZE_CUES = {"size", "uk", "us", "eu", "waist", "number", "fit"}

PRICE_CUES = {
    "under", "below", "within", "max", "maximum", "budget",
    "upto", "price", "cost", "approx", "approximately",
}

PRICE_PHRASES = {
    ("less", "than"),
    ("not", "more", "than"),
    ("no", "more", "than"),
    ("nothing", "more", "than"),
    ("up", "to"),
    ("more", "than"),
    ("se", "kam"),
    ("se", "niche"),
    ("se", "neeche"),
    ("ke", "andar"),
    ("ke", "niche"),
    ("se", "zyada"),
}

POSTFIX_PRICE_CUES = {
    ("se", "kam"), ("se", "niche"), ("se", "neeche"),
    ("ke", "andar"), ("ke", "niche"), ("se", "zyada"),
}

CURRENCY = {"rs", "inr", "rupees", "rupee", "₹"}

REVISION_CUES = {
    "actually", "wait", "oops", "sorry", "meant", "matlab", "nahi",
    "ruko", "rather", "instead", "nope", "change", "correction", "mean",
    "scratch", "rethink",
}

REVISION_PHRASES = {
    ("no", "wait"), ("make", "that"), ("change", "that"),
    ("i", "mean"), ("i", "meant"), ("no", "no"), ("not", "really"),
    ("on", "second", "thought"), ("scratch", "that"),
}

# Tokens that strongly suggest a constraint is still being introduced.  This is
# intentionally narrower than "any filler word": a commit is only blocked when
# the *next* word is likely to change the hard constraints (a value, a price, a
# brand, a revision, ...).  Low-risk fillers such as "for" or "please" are not
# listed because blocking on them costs real earliness and they never introduce
# a constraint on their own.
DANGLING = {
    # conjunctions / negation / comparisons
    "and", "or", "not", "less", "more", "than", "between",
    # price cues and currency-ish lead-ins
    "under", "below", "within", "budget", "max", "up", "around", "about",
    # size cues
    "size", "uk", "us", "eu", "waist", "number", "fit",
    # brand lead-ins
    "from", "by",
    # colour / value lead-ins
    "in", "with",
    # revision cues and revision prefixes
    "actually", "wait", "no", "oops", "sorry", "meant", "make", "change",
    "that", "i",
    # determiners / linkers that can still be followed by a value
    "the", "a", "an", "of", "to",
}

# English number words
EN_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
EN_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
# Hindi / Hinglish number words (transliterated)
HI_ONES = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5,
    "panch": 5, "chhe": 6, "chah": 6, "che": 6, "saat": 7, "sat": 7,
    "aath": 8, "ath": 8, "nau": 9, "das": 10, "dus": 10, "gyarah": 11,
    "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "pandra": 15,
    "solah": 16, "satrah": 17, "satara": 17, "atharah": 18, "unnis": 19,
    "bees": 20, "pachas": 50,
}
MULTS = {
    "hundred": 100, "thousand": 1000, "lakh": 100000, "million": 1000000,
    "sau": 100, "hazaar": 1000, "hajar": 1000, "hazar": 1000,
}
HALF = {"saadhe", "sadhe"}
SPECIAL_NUM = {"dhai": 2.5, "dedh": 1.5, "dedha": 1.5}


# ---------------------------------------------------------------------------
# Tokenisation and number handling
# ---------------------------------------------------------------------------

def tokenize(text: str) -> List[str]:
    """Lower-case, normalise punctuation, and split into tokens.

    Sentence/clause punctuation becomes a ``|`` boundary token so that number
    phrases never merge across clauses ("... five hundred. one more thing ...").
    Commas and periods inside numbers are preserved.
    """
    t = text.lower()
    t = t.replace("₹", " rs ")
    t = t.replace("'", "").replace("`", "").replace("’", "")
    # t-shirt / t shirt / tshirt -> tshirt(s)
    t = re.sub(
        r"\bt\s*[- ]\s*shirts?\b",
        lambda m: "tshirts" if m.group(0).rstrip().endswith("s") else "tshirt",
        t,
    )
    # Sentence/clause boundaries: periods and commas that are not inside numbers.
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " | ", t)
    t = re.sub(r"(?<!\d),|,(?!\d)", " | ", t)
    t = re.sub(r"[;!?]", " | ", t)
    toks = re.findall(r"[a-z]+|\d+(?:[.,]\d+)*[a-z]*|\|", t)
    # merge a stray "t" + "shirt(s)" (defensive)
    merged: List[str] = []
    i = 0
    while i < len(toks):
        if toks[i] == "t" and i + 1 < len(toks) and toks[i + 1] in ("shirt", "shirts"):
            merged.append("tshirt" if toks[i + 1] == "shirt" else "tshirts")
            i += 2
            continue
        merged.append(toks[i])
        i += 1
    return merged


def _num_token(tok: str) -> Optional[int]:
    """Return the integer value of a digit token (``7,500``, ``0.8k``), else None."""
    s = tok.replace(",", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(k|m)?", s)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2) == "k":
        v *= 1000
    elif m.group(2) == "m":
        v *= 1000000
    return int(round(v))


def _is_number_word(tok: str) -> bool:
    return (tok in EN_ONES or tok in EN_TENS or tok in HI_ONES
            or tok in MULTS or tok in HALF or tok in SPECIAL_NUM)


def numberify(tokens: List[str]) -> List[str]:
    """Collapse runs of number words into single integer tokens.

    Handles English and Hinglish forms, including ``forty five hundred`` (4500),
    ``one thousand five hundred`` (1500), ``pandrah sau`` (1500),
    ``saadhe teen hazaar`` (3500), ``dhai hazaar`` (2500), ``0.8k`` (800).
    """
    out: List[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        nv = _num_token(tok)
        if nv is not None:
            out.append(str(nv))
            i += 1
            continue
        if _is_number_word(tok):
            # "do" is both the Hindi two and the English auxiliary verb.
            if tok in ("do", "char", "chaar") and not (
                (i + 1 < n and _is_number_word(tokens[i + 1]))
                or (i > 0 and tokens[i - 1] in SIZE_CUES)
            ):
                out.append(tok)
                i += 1
                continue
            total = 0.0
            current = 0.0
            half = False
            used = False
            j = i
            while j < n:
                t = tokens[j]
                if t in SPECIAL_NUM:
                    current += SPECIAL_NUM[t]
                    used = True
                    j += 1
                    continue
                if t in HALF:
                    half = True
                    used = True
                    j += 1
                    continue
                if t in EN_ONES:
                    current += EN_ONES[t]
                    used = True
                    j += 1
                    continue
                if t in EN_TENS:
                    current += EN_TENS[t]
                    used = True
                    j += 1
                    continue
                if t in HI_ONES:
                    if t in ("do", "char", "chaar") and not (
                        used or half or (j + 1 < n and tokens[j + 1] in MULTS)
                    ):
                        break
                    current += HI_ONES[t]
                    used = True
                    j += 1
                    continue
                if t in MULTS:
                    m = MULTS[t]
                    base = current if current else 1.0
                    if half:
                        base += 0.5
                        half = False
                    if m >= 1000:
                        total += base * m
                        current = 0.0
                    else:
                        current = base * m
                    used = True
                    j += 1
                    continue
                nv2 = _num_token(t)
                if nv2 is not None and not used:
                    current += nv2
                    used = True
                    j += 1
                    continue
                break
            if used:
                val = total + current
                if half:
                    val += 0.5
                out.append(str(int(round(val))))
                i = j
                continue
        out.append(tok)
        i += 1
    return out


def _phrase_matches(tokens: List[str], phrases: Dict[Tuple[str, ...], str]):
    """Return non-overlapping longest phrase matches as ``(start, end, value)``."""
    if not phrases:
        return []
    res: List[Tuple[int, int, str]] = []
    i = 0
    n = len(tokens)
    maxlen = max(len(k) for k in phrases)
    while i < n:
        best = None
        for length in range(min(maxlen, n - i), 0, -1):
            key = tuple(tokens[i:i + length])
            if key in phrases:
                best = (i, i + length, phrases[key])
                break
        if best is not None:
            res.append(best)
            i = best[1]
        else:
            i += 1
    return res


# ---------------------------------------------------------------------------
# Parse result
# ---------------------------------------------------------------------------

@dataclass
class ParseResult:
    filters: Dict[str, Any] = field(default_factory=dict)
    tokens: List[str] = field(default_factory=list)
    ntokens: List[str] = field(default_factory=list)
    spans: Dict[str, Tuple[int, int, str]] = field(default_factory=dict)
    price_incomplete: bool = False
    price_evidence: bool = False
    revision_cue: bool = False
    dangling: bool = False
    last_token: str = ""
    last_type: str = "other"

    @property
    def effective_filters(self) -> Dict[str, Any]:
        """Filters used for hard candidate filtering.

        A tentative trailing price is *not* removed here: keeping it lets the
        candidate set converge to a singleton while the commit controller's
        ``price_incomplete`` gate blocks an actual commit until the phrase can
        no longer be extended.  Removing it would delay every price-bearing
        request by an extra word without improving safety.
        """
        return dict(self.filters)


def _last_token_meta(ntokens: List[str], spans: Dict[str, Tuple[int, int, str]]):
    """Return (last token, attribute type of the last token)."""
    if not ntokens:
        return "", "other"
    last = ntokens[-1]
    pos = len(ntokens) - 1
    # boundary -> look at the previous real token
    if last == BOUNDARY:
        for idx in range(len(ntokens) - 2, -1, -1):
            if ntokens[idx] != BOUNDARY:
                last = ntokens[idx]
                pos = idx
                break
    # Which span covers the final position?
    for attr, (start, end, _val) in spans.items():
        if start <= pos < end:
            return last, attr
    if _num_token(last) is not None or last in PRICE_CUES or last in CURRENCY:
        return last, "price"
    if last in REVISION_CUES:
        return last, "revision"
    return last, "other"


def parse(text: str) -> ParseResult:
    """Parse a request prefix into structured constraints plus safety signals."""
    toks = tokenize(text)
    nt = numberify(toks)
    filters: Dict[str, Any] = {}
    spans: Dict[str, Tuple[int, int, str]] = {}

    # ---- category (last mention wins) ----
    cat_matches = _phrase_matches(nt, CATEGORY_PHRASES)
    if cat_matches:
        start, end, val = cat_matches[-1]
        filters["category"] = val
        spans["category"] = (start, end, val)

    # ---- colour ----
    colour_map: Dict[Tuple[str, ...], str] = dict(COLOUR_PHRASES)
    for col in _COLOUR_VOCAB:
        colour_map[(col,)] = col
    for alias, val in COLOUR_ALIASES.items():
        colour_map[(alias,)] = val
    colour_matches = _phrase_matches(nt, colour_map)
    if colour_matches:
        start, end, val = colour_matches[-1]
        filters["colour"] = val
        spans["colour"] = (start, end, val)

    # ---- brand ----
    # Filled by the catalogue adapter through ``parse_with_brands``; the default
    # parser recognises the competition's brand vocabulary lazily.
    if _BRAND_PHRASES:
        brand_matches = _phrase_matches(nt, _BRAND_PHRASES)
        if brand_matches:
            start, end, val = brand_matches[-1]
            filters["brand"] = val
            spans["brand"] = (start, end, val)

    # ---- price ----
    max_price: Optional[int] = None
    price_pos = -1
    price_num_idx = -1
    price_evidence = False
    for i, tok in enumerate(nt):
        is_cue = tok in PRICE_CUES
        phrase_len = 1
        if not is_cue:
            for pl in PRICE_PHRASES:
                if tuple(nt[i:i + len(pl)]) == pl:
                    is_cue = True
                    phrase_len = len(pl)
                    break
        if is_cue:
            price_evidence = True
            j = i + phrase_len
            while j < len(nt) and (nt[j] in CURRENCY or nt[j] in {"only", "rs", BOUNDARY}):
                j += 1
            if j < len(nt) and _num_token(nt[j]) is not None:
                max_price = _num_token(nt[j])
                price_pos = i
                price_num_idx = j
    # currency-adjacent numbers: "Rs. 4000", "2000 rupees"
    for i, tok in enumerate(nt):
        if tok in CURRENCY:
            price_evidence = True
            for j in (i + 1, i - 1):
                if 0 <= j < len(nt) and _num_token(nt[j]) is not None:
                    if i > price_pos:
                        max_price = _num_token(nt[j])
                        price_pos = i
                        price_num_idx = j
        nv = _num_token(tok)
        if nv is not None:
            nxt1 = nt[i + 1] if i + 1 < len(nt) else ""
            nxt2 = tuple(nt[i + 1:i + 3])
            if nxt1 in ("rupees", "rs", "inr") or nxt2 in POSTFIX_PRICE_CUES or nxt1 == "tak":
                price_evidence = True
                if i > price_pos:
                    max_price = nv
                    price_pos = i
                    price_num_idx = i
    price_incomplete = False
    if max_price is not None and max_price >= 50:
        filters["max_price"] = max_price
        spans["max_price"] = (price_num_idx, price_num_idx + 1, str(max_price))
        # A trailing *number word* may still be extended by the next word
        # ("one thousand five" -> "one thousand five hundred").  Bare digits
        # such as "2000" are complete, so they must not suppress the filter.
        if price_num_idx == len(nt) - 1:
            raw = [t for t in toks if t != BOUNDARY]
            if raw and raw[-1] in (
                set(EN_ONES) | set(EN_TENS) | set(HI_ONES) | set(MULTS)
                | set(HALF) | set(SPECIAL_NUM)
            ):
                price_incomplete = True
    if price_evidence:
        # cue with no number yet is also incomplete
        if max_price is None:
            price_incomplete = True

    # ---- size ----
    size: Optional[str] = None
    best_pos = -1
    consumed: set = set()
    for start, end, val in _phrase_matches(nt, SIZE_PHRASES):
        if start > best_pos:
            size = val
            best_pos = start
            spans["size"] = (start, end, val)
        consumed.update(range(start, end))
    for i, tok in enumerate(nt):
        if i in consumed or tok not in SIZE_WORD_ALIASES:
            continue
        val = SIZE_WORD_ALIASES[tok]
        if tok in ("s", "m", "l"):
            prev1 = nt[i - 1] if i >= 1 else ""
            nxt1 = nt[i + 1] if i + 1 < len(nt) else ""
            if prev1 not in SIZE_CUES and nxt1 not in SIZE_CUES:
                continue
        if i > best_pos:
            size = val
            best_pos = i
            spans["size"] = (i, i + 1, val)
    cat = filters.get("category")
    if cat in ("running shoes", "sneakers", "sandals"):
        lo, hi = 4, 13
    elif cat == "jeans":
        lo, hi = 26, 40
    else:
        lo, hi = 5, 12
    for i, tok in enumerate(nt):
        nv = _num_token(tok)
        if nv is None or not (lo <= nv <= hi):
            continue
        prev1 = nt[i - 1] if i >= 1 else ""
        prev2 = nt[i - 2] if i >= 2 else ""
        nxt1 = nt[i + 1] if i + 1 < len(nt) else ""
        near_cue = (
            prev1 in SIZE_CUES
            or nxt1 in SIZE_CUES
            or (prev1 in ("uk", "us", "eu") and prev2 in ("size",))
            or prev1 in REVISION_CUES
            or prev2 in REVISION_CUES
        )
        if prev1 in PRICE_CUES or prev1 in CURRENCY:
            near_cue = False
        if near_cue and i > best_pos:
            size = str(nv)
            best_pos = i
            spans["size"] = (i, i + 1, str(nv))
    if size:
        filters["size"] = size

    # ---- structural signals ----
    last_token, last_type = _last_token_meta(nt, spans)
    revision_cue = False
    if last_token in REVISION_CUES:
        revision_cue = True
    if len(nt) >= 2:
        if (nt[-1] in REVISION_CUES) or (tuple(nt[-2:]) in REVISION_PHRASES):
            revision_cue = True
    dangling = last_token in DANGLING

    return ParseResult(
        filters=filters,
        tokens=toks,
        ntokens=nt,
        spans=spans,
        price_incomplete=price_incomplete,
        price_evidence=price_evidence,
        revision_cue=revision_cue,
        dangling=dangling,
        last_token=last_token,
        last_type=last_type,
    )


# Brand and colour vocabularies are injected by the catalogue adapter so that
# the parser stays catalogue-agnostic.
def set_brands(brands) -> None:
    """Install the catalogue's brand vocabulary (call once at init)."""
    global _BRAND_PHRASES
    _BRAND_PHRASES = {tuple(str(b).lower().split()): str(b) for b in brands}


def set_colours(colours) -> None:
    """Install the catalogue's colour vocabulary (call once at init)."""
    global _COLOUR_VOCAB
    merged = set(COLOUR_VOCAB)
    merged.update(str(c).lower() for c in colours)
    _COLOUR_VOCAB = merged
