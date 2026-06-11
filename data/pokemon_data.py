"""
pokemon_data.py
---------------
Two data sources:
  1. MetaVGC — scrapes the Regulation M-A legal Pokemon, items, and moves list
  2. PokeAPI  — fetches real base stats, types, abilities, and learnset for any Pokemon

Results are cached locally in data/cache/ so we only hit the network once per Pokemon.
"""

import json
import os
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# ── Cache directory ────────────────────────────────────────────────────────────
CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(exist_ok=True)

REGULATION_CACHE  = CACHE_DIR / "regulation_ma.json"
POKEAPI_CACHE_DIR = CACHE_DIR / "pokeapi"
POKEAPI_CACHE_DIR.mkdir(exist_ok=True)

# ── Source URLs ────────────────────────────────────────────────────────────────
METAVGC_URL = "https://metavgc.com/guides/pokemon-champions-format-legal-pokemon-items-moves"
POKEAPI_BASE = "https://pokeapi.co/api/v2"

HEADERS = {
    "User-Agent": "pokemon-vgc-coach/1.0 (personal project)"
}


# ==============================================================================
# Regulation M-A — legal Pokemon / items / moves
# ==============================================================================

def fetch_regulation_ma(force_refresh: bool = False) -> dict:
    """
    Return a dict with keys: pokemon (list), items (list), moves (list).
    Scrapes MetaVGC and caches the result locally.
    """
    if not force_refresh and REGULATION_CACHE.exists():
        try:
            data = json.loads(REGULATION_CACHE.read_text())
            if data.get("pokemon"):
                return data
        except (json.JSONDecodeError, KeyError):
            pass  # cache corrupt — re-fetch

    print("  [data] Fetching Regulation M-A legal list from MetaVGC...")
    try:
        resp = requests.get(METAVGC_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"  [data] Warning: could not reach MetaVGC ({e}). Using cached data if available.")
        if REGULATION_CACHE.exists():
            return json.loads(REGULATION_CACHE.read_text())
        return {"pokemon": [], "items": [], "moves": []}

    soup = BeautifulSoup(resp.text, "html.parser")

    # Each section is a <h2> or <strong> followed by a table
    data = {"pokemon": [], "items": [], "moves": []}
    current_section = None

    for tag in soup.find_all(["h2", "strong", "table", "td"]):
        text = tag.get_text(strip=True).lower()

        if tag.name in ("h2", "strong"):
            if "legal pokémon" in text or "legal pokemon" in text:
                current_section = "pokemon"
            elif "allowed items" in text or "allowed item" in text:
                current_section = "items"
            elif "allowed moves" in text or "allowed move" in text:
                current_section = "moves"

        elif tag.name == "td" and current_section:
            entry = tag.get_text(strip=True)
            # Skip empty cells and pure whitespace
            if entry and len(entry) > 1:
                # Normalise: "Kommo O" → "Kommo-o", "Mr Rime" → "Mr. Rime"
                entry = _normalise_name(entry)
                if entry not in data[current_section]:
                    data[current_section].append(entry)

    # Deduplicate and sort
    for key in data:
        data[key] = sorted(set(data[key]))

    if data["pokemon"]:
        REGULATION_CACHE.write_text(json.dumps(data, indent=2))
        print(f"  [data] Cached {len(data['pokemon'])} legal Pokemon, "
              f"{len(data['items'])} items, {len(data['moves'])} moves.")
    else:
        print("  [data] Warning: scrape returned 0 Pokemon — site structure may have changed.")

    return data


def _normalise_name(name: str) -> str:
    """Fix spacing quirks from the scraped table text."""
    name = name.strip()
    # "Kommo O" → "Kommo-o"
    if name.lower() == "kommo o":
        return "Kommo-o"
    # "Mr Rime" → "Mr. Rime"
    if name.lower().startswith("mr "):
        return "Mr. " + name[3:]
    return name


# ==============================================================================
# PokeAPI — real stats, types, abilities, moves for a single Pokemon
# ==============================================================================

def fetch_pokemon_data(name: str) -> dict | None:
    """
    Fetch base stats, types, abilities, and learnset for a Pokemon.
    Returns a dict, or None if not found.
    Results are cached per-Pokemon indefinitely (stats don't change).
    """
    slug = _to_api_slug(name)
    cache_file = POKEAPI_CACHE_DIR / f"{slug}.json"

    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text())
        except json.JSONDecodeError:
            pass

    try:
        resp = requests.get(f"{POKEAPI_BASE}/pokemon/{slug}", headers=HEADERS, timeout=10)
        if resp.status_code == 404:
            # Try the base form (e.g. "charizard-mega-x" → "charizard")
            base_slug = slug.split("-")[0]
            resp = requests.get(f"{POKEAPI_BASE}/pokemon/{base_slug}", headers=HEADERS, timeout=10)
        resp.raise_for_status()
    except requests.RequestException:
        return None

    raw = resp.json()

    # Parse stats
    stats = {s["stat"]["name"]: s["base_stat"] for s in raw["stats"]}

    # Parse types
    types = [t["type"]["name"].capitalize() for t in raw["types"]]

    # Parse abilities (filter out hidden for brevity, but include it)
    abilities = []
    for a in raw["abilities"]:
        entry = a["ability"]["name"].replace("-", " ").title()
        if a["is_hidden"]:
            entry += " (Hidden)"
        abilities.append(entry)

    # Parse learnset — only level-up and TM moves to keep it manageable
    moves = []
    for m in raw["moves"]:
        for vg in m["version_group_details"]:
            method = vg["move_learn_method"]["name"]
            if method in ("level-up", "machine"):
                move_name = m["move"]["name"].replace("-", " ").title()
                if move_name not in moves:
                    moves.append(move_name)
                break

    result = {
        "name": raw["name"].replace("-", " ").title(),
        "types": types,
        "abilities": abilities,
        "base_stats": {
            "hp":      stats.get("hp", 0),
            "attack":  stats.get("attack", 0),
            "defense": stats.get("defense", 0),
            "sp_atk":  stats.get("special-attack", 0),
            "sp_def":  stats.get("special-defense", 0),
            "speed":   stats.get("speed", 0),
        },
        "moves": sorted(moves),
        "base_stat_total": sum(stats.values()),
    }

    cache_file.write_text(json.dumps(result, indent=2))
    return result


def _to_api_slug(name: str) -> str:
    """Convert a display name to the PokeAPI URL slug."""
    slug = name.lower().strip()
    # Common special cases
    replacements = {
        "kommo-o":    "kommo-o",
        "mr. rime":   "mr-rime",
        "mr rime":    "mr-rime",
        "nidoran♀":   "nidoran-f",
        "nidoran♂":   "nidoran-m",
        "farfetch'd": "farfetchd",
        "sirfetch'd": "sirfetchd",
        "flabébé":    "flabebe",
    }
    if slug in replacements:
        return replacements[slug]
    # Replace spaces and dots with hyphens
    slug = re.sub(r"[\s.']", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


# ==============================================================================
# Detect Pokemon names mentioned in a user message
# ==============================================================================

def extract_pokemon_names(text: str, legal_pokemon: list[str]) -> list[str]:
    """
    Return any legal Pokemon names mentioned in the user's message.
    Case-insensitive. Returns a list of canonical names.
    """
    lower_text = text.lower()
    found = []
    for name in legal_pokemon:
        # Use word-boundary-like check
        slug = name.lower()
        if slug in lower_text:
            found.append(name)
    return found


# ==============================================================================
# Format data for injection into the AI prompt
# ==============================================================================

def format_regulation_context(regulation: dict) -> str:
    """Return a compact string summarising what's legal in Reg M-A."""
    if not regulation["pokemon"]:
        return ""
    lines = [
        "=== REGULATION M-A LEGAL POOL ===",
        f"Legal Pokemon ({len(regulation['pokemon'])}): " + ", ".join(regulation["pokemon"]),
        "",
        f"Allowed Items ({len(regulation['items'])}): " + ", ".join(regulation["items"]),
        "",
        "IMPORTANT: Only suggest Pokemon, items, and moves from these lists. "
        "Do NOT suggest anything not listed above.",
        "=================================",
    ]
    return "\n".join(lines)


def format_pokemon_context(pokemon_data_list: list[dict]) -> str:
    """Return a readable summary of fetched Pokemon data for prompt injection."""
    if not pokemon_data_list:
        return ""
    lines = ["=== REAL POKEAPI DATA FOR MENTIONED POKEMON ==="]
    for p in pokemon_data_list:
        bs = p["base_stats"]
        lines += [
            f"\n{p['name']}",
            f"  Types:      {' / '.join(p['types'])}",
            f"  Abilities:  {', '.join(p['abilities'])}",
            f"  Base Stats: HP {bs['hp']} | Atk {bs['attack']} | Def {bs['defense']} "
            f"| SpA {bs['sp_atk']} | SpD {bs['sp_def']} | Spe {bs['speed']} "
            f"(BST {p['base_stat_total']})",
            f"  Learnable moves (sample): {', '.join(p['moves'][:30])}{'...' if len(p['moves']) > 30 else ''}",
        ]
    lines.append("\n=== USE THE ABOVE REAL DATA IN YOUR ANSWER ===")
    return "\n".join(lines)
