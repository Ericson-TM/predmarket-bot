import re
from dataclasses import dataclass
from datetime import datetime, timedelta

DATE_WINDOW = timedelta(days=14)

CATEGORY_MAPPING: dict[str, dict[str, str]] = {
    "kalshi": {
        "POL": "politics",
        "POLITICS": "politics",
        "CRYPTO": "crypto",
        "ECON": "economics",
        "FINANCE": "economics",
        "CLIMATE": "climate",
        "WEATHER": "climate",
        "WORLD": "world",
        "SPORTS": "sports",
        "ENTERTAINMENT": "entertainment",
        "TECH": "tech",
        "SCIENCE": "science",
    },
    "polymarket": {
        "politics": "politics",
        "crypto": "crypto",
        "economics": "economics",
        "climate": "climate",
        "world": "world",
        "sports": "sports",
        "entertainment": "entertainment",
        "tech": "tech",
        "science": "science",
    },
}

STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "will",
        "be",
        "by",
        "on",
        "at",
        "in",
        "of",
        "to",
        "for",
        "and",
        "or",
        "but",
        "is",
        "are",
        "was",
        "were",
        "does",
        "did",
        "do",
        "this",
        "that",
        "it",
        "as",
        "with",
        "from",
        "than",
        "then",
        "so",
        "if",
        "when",
        "what",
        "which",
        "who",
        "whom",
        "how",
        "why",
        "any",
        "some",
        "all",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def extract_keywords(title: str) -> set[str]:
    tokens = _TOKEN_RE.findall(title.lower())
    return {t for t in tokens if t not in STOPWORDS and len(t) >= 2}


def map_category(raw: str | None, platform: str) -> str | None:
    if not raw:
        return None
    mapping = CATEGORY_MAPPING.get(platform, {})
    return mapping.get(raw) or mapping.get(raw.upper()) or mapping.get(raw.lower())


@dataclass(frozen=True)
class MarketRef:
    id: str
    title: str
    category: str | None
    end_date: datetime | None


def find_candidate_pairs(
    polymarket_markets: list[MarketRef],
    kalshi_markets: list[MarketRef],
    excluded_pairs: set[tuple[str, str]],
) -> list[tuple[MarketRef, MarketRef]]:
    """Return (polymarket, kalshi) pairs passing category/keyword/date filters.

    excluded_pairs must contain (polymarket_id, kalshi_id) tuples in that order —
    reversed tuples will silently not match. This contract must be preserved when
    loading previously-evaluated pairs from the match_candidates table.
    """
    results: list[tuple[MarketRef, MarketRef]] = []

    pm_prepped = [
        (m, map_category(m.category, "polymarket"), extract_keywords(m.title))
        for m in polymarket_markets
    ]
    ks_prepped = [
        (m, map_category(m.category, "kalshi"), extract_keywords(m.title)) for m in kalshi_markets
    ]

    for pm, pm_cat, pm_kw in pm_prepped:
        if not pm_cat or not pm.end_date:
            continue
        for ks, ks_cat, ks_kw in ks_prepped:
            if not ks_cat or not ks.end_date:
                continue
            if pm_cat != ks_cat:
                continue
            if abs((pm.end_date - ks.end_date).total_seconds()) > DATE_WINDOW.total_seconds():
                continue
            if not (pm_kw & ks_kw):
                continue
            if (pm.id, ks.id) in excluded_pairs:
                continue
            results.append((pm, ks))

    return results
