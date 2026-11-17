"""
Live metagame data from Pikalytics' machine-readable pages (https://www.pikalytics.com/llms.txt).
Responses are cached in memory so we fetch each page at most once per TTL.
"""

from __future__ import annotations

import os
import re
import threading
import time

import requests

from . import knowledge

BASE = "https://www.pikalytics.com/ai/pokedex"
TTL_SECONDS = int(os.getenv("META_CACHE_HOURS", "12")) * 3600
HEADERS = {"User-Agent": "vgc-teambuilder/1.0"}

_cache: dict[str, tuple[float, str]] = {}
_lock = threading.Lock()


def _fetch(path: str) -> str | None:
    """Return page text (fresh, or stale if the site is unreachable); None if never fetched."""
    now = time.time()
    with _lock:
        hit = _cache.get(path)
    if hit and now - hit[0] < TTL_SECONDS:
        return hit[1]
    try:
        resp = requests.get(f"{BASE}/{path}", headers=HEADERS, timeout=20)
        resp.raise_for_status()
        resp.encoding = "utf-8"
        text = resp.text
    except requests.RequestException:
        return hit[1] if hit else None
    with _lock:
        _cache[path] = (now, text)
    return text


def _section(text: str, start: str, stop: str) -> str:
    """Slice from the heading containing `start` up to the heading containing `stop`."""
    a = text.find(start)
    if a < 0:
        return ""
    b = text.find(stop, a + len(start))
    return text[a: b if b > 0 else len(text)].strip()


def meta_overview() -> str:
    fmt = knowledge.FORMAT["id"]
    text = _fetch(fmt)
    if text is None:
        return "Live usage data is unavailable right now (could not reach Pikalytics)."
    body = _section(text, "## Format Notes", "## Quick Access")
    # Drop the per-row link columns from the usage table.
    body = re.sub(r" \[View\]\([^)]*\) \| \[AI\]\([^)]*\) \|", "", body)
    body = body.replace("| Web Page | AI Data |", "|").replace("|----------|----------|\n", "|\n")
    return f"Source: Pikalytics, {knowledge.FORMAT['game']} {knowledge.FORMAT['name']}\n\n{body}"


def pokemon_usage(name: str) -> str:
    mon, suggestions = knowledge.find_species(name)
    if not mon:
        hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
        return f"'{name}' is not legal in {knowledge.FORMAT['name']}.{hint}"
    species = knowledge.base_form(mon)["name"]
    text = _fetch(f"{knowledge.FORMAT['id']}/{species}")
    if text is None:
        return (f"No usage page for {species}: it is either too rare to have tracked data, "
                "or Pikalytics is unreachable. Use get_pokemon_data for its stats and moves instead.")
    usage = re.search(r"\*\*Usage\*\* \| ([^|]+) \|", text)
    win = re.search(r"\*\*Win Rate\*\* \| ([^|]+) \|", text)
    body = _section(text, "## Common Moves", "## FAQ")
    # Keep at most 4 featured tournament sets.
    parts = re.split(r"(?=\n### Team \d+ )", body)
    body = "".join(parts[:5]).strip()
    head = f"{species} in {knowledge.FORMAT['name']} (Pikalytics)"
    if usage:
        head += f" - usage {usage.group(1).strip()}"
    if win:
        head += f", win rate {win.group(1).strip()}"
    return f"{head}\n\n{body}"
