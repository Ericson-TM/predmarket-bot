"""Shared prompt-building utilities for the Claude matcher.

Extracted from ClaudeMatcherClient so that both the Claude API client and
the matcher job orchestration (Task 12) can construct user content without
duplicating logic.

Note: pair titles are inserted verbatim into plain-text content (not JSON),
so no JSON-escaping is needed. Titles from Polymarket/Kalshi APIs are
single-line strings; a title containing a literal newline would break the
pair structure visible to Claude, but that case is not observed in practice.
"""

from typing import Any


def build_user_content(
    pairs: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
) -> str:
    """Build the user-message content string for a batch of market pairs.

    Each pair is a (pm_title, ks_title, pm_meta, ks_meta) tuple.
    Returns a plain-text block that Claude can read and evaluate.
    Handles an empty list without raising (returns a '0 market pairs' header).
    """
    lines = [f"Evaluate these {len(pairs)} market pairs:\n"]
    for i, (pm_title, ks_title, pm_meta, ks_meta) in enumerate(pairs):
        lines.append(f"--- Pair {i} ---")
        lines.append(f"Polymarket: {pm_title}")
        lines.append(
            f"  category={pm_meta.get('category')}, end_date={pm_meta.get('end_date')}"
        )
        lines.append(f"Kalshi: {ks_title}")
        lines.append(
            f"  category={ks_meta.get('category')}, end_date={ks_meta.get('end_date')}"
        )
        lines.append("")
    return "\n".join(lines)
