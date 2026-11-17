"""
Build data/format.json — the legal pool for the current Pokemon Champions VGC regulation.

Source: Pokemon Showdown's open data (the `champions` mod tracks the live regulation):
  - legal species + Mega forms  (data/mods/champions/formats-data.ts)
  - per-species learnsets       (data/mods/champions/learnsets.ts)
  - legal items / move changes  (data/mods/champions/items.ts, moves.ts)
  - base stats, types, abilities, move details (play.pokemonshowdown.com/data)

Re-run this whenever a new regulation starts:

    python scripts/build_data.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "format.json"

# Update these three when the regulation changes.
FORMAT = {
    "id": "gen9championsvgc2026regmc",
    "name": "Regulation M-C",
    "game": "Pokemon Champions",
    "season": "September 9 - December 2, 2026",
}
MOD = "champions"  # Showdown mod folder holding the current regulation

RAW = "https://raw.githubusercontent.com/smogon/pokemon-showdown/master"
PLAY = "https://play.pokemonshowdown.com/data"
HEADERS = {"User-Agent": "vgc-teambuilder/1.0"}

RULES = {
    "battle_type": "Doubles (2v2)",
    "team_size": 6,
    "bring": 4,
    "level": 50,
    "species_clause": True,
    "item_clause": True,
    "mega_evolution": True,
    "megas_per_battle": 1,
    "terastallization": False,
    "stat_points_total": 66,
    "stat_points_per_stat": 32,
    "banned": "Mythical and Restricted Legendary Pokemon",
}


def get(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


def to_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def ts_entries(src: str) -> dict[str, str]:
    """Top-level `key: { ... },` blocks of a Showdown data table (tab-indented)."""
    return dict(re.findall(r"\n\t(\w+): \{\n(.*?)\n\t\},", src, flags=re.S))


def nonstandard(block: str) -> str | None | bool:
    """Return the isNonstandard override in a mod block: a string, None (legal), or False (absent)."""
    m = re.search(r"isNonstandard: (null|\"(\w+)\")", block)
    if not m:
        return False
    return m.group(2)  # None when `null`


def js_table(src: str) -> dict[str, dict]:
    """Parse a client data file (`exports.X = {id:{name:"..",...},...}`) into {id: {name, body}}."""
    out = {}
    for m in re.finditer(r'(\w+):\{(?:[^{}]*?,)?name:"([^"]*)"', src):
        out[m.group(1)] = {"name": m.group(2), "start": m.start()}
    ids = list(out)
    for i, key in enumerate(ids):
        end = out[ids[i + 1]]["start"] if i + 1 < len(ids) else len(src)
        out[key]["body"] = src[out[key]["start"]:end]
    return out


def main() -> None:
    print("Downloading Showdown data...")
    pokedex = json.loads(get(f"{PLAY}/pokedex.json"))
    base_moves = json.loads(get(f"{PLAY}/moves.json"))
    base_items = js_table(get(f"{PLAY}/items.js"))
    mod_species = ts_entries(get(f"{RAW}/data/mods/{MOD}/formats-data.ts"))
    mod_learnsets = ts_entries(get(f"{RAW}/data/mods/{MOD}/learnsets.ts"))
    mod_items = ts_entries(get(f"{RAW}/data/mods/{MOD}/items.ts"))
    mod_moves = ts_entries(get(f"{RAW}/data/mods/{MOD}/moves.ts"))

    # ── Moves ────────────────────────────────────────────────────────────────
    moves: dict[str, dict] = {}
    for mid, mv in base_moves.items():
        block = mod_moves.get(mid, "")
        ns = nonstandard(block)
        status = mv.get("isNonstandard") if ns is False else ns
        if status:
            continue
        entry = {
            "name": mv["name"],
            "type": mv["type"],
            "category": mv["category"],
            "power": mv.get("basePower", 0),
            "accuracy": mv.get("accuracy"),
            "priority": mv.get("priority", 0),
            "target": mv.get("target"),
        }
        for field, key in (("basePower", "power"), ("accuracy", "accuracy"), ("priority", "priority")):
            m = re.search(rf"\b{field}: (\d+|true)", block)
            if m:
                entry[key] = True if m.group(1) == "true" else int(m.group(1))
        moves[mid] = entry

    # ── Items ────────────────────────────────────────────────────────────────
    items: dict[str, dict] = {}
    for iid, item in base_items.items():
        base_ns = re.search(r'isNonstandard:"(\w+)"', item["body"])
        ns = nonstandard(mod_items.get(iid, ""))
        status = (base_ns.group(1) if base_ns else None) if ns is False else ns
        if status:
            continue
        mega = re.search(r'megaStone:\{([^}]*)\}', item["body"])
        entry = {"name": item["name"]}
        if mega:
            entry["mega_stone_for"] = sorted(set(re.findall(r'"([^"]+)"', mega.group(1))))
        items[iid] = entry

    # ── Species ──────────────────────────────────────────────────────────────
    def learnset_for(sid: str) -> list[str]:
        mon = pokedex[sid]
        chain = [sid, to_id(mon.get("changesFrom", "")), to_id(mon.get("baseSpecies", ""))]
        battle_only = mon.get("battleOnly")
        if isinstance(battle_only, str):
            chain.insert(1, to_id(battle_only))
        for key in chain:
            block = mod_learnsets.get(key)
            if block and "learnset: {" in block:
                body = block.split("learnset: {", 1)[1]
                ids = re.findall(r"\n\t\t\t(\w+): \[", body)
                return sorted(moves[m]["name"] for m in ids if m in moves)
        return []

    species: dict[str, dict] = {}
    megas: dict[str, list[str]] = {}
    for sid, block in mod_species.items():
        if "isNonstandard" in block or '"Illegal"' in block or sid not in pokedex:
            continue
        mon = pokedex[sid]
        if any(t in ("Mythical", "Restricted Legendary") for t in mon.get("tags", [])):
            continue
        is_mega = "Mega" in mon.get("forme", "")
        entry = {
            "name": mon["name"],
            "types": mon["types"],
            "stats": mon["baseStats"],
            "bst": sum(mon["baseStats"].values()),
            "abilities": list(dict.fromkeys(mon["abilities"].values())),
        }
        if is_mega:
            base = mon["battleOnly"] if isinstance(mon.get("battleOnly"), str) else mon["baseSpecies"]
            entry["mega_of"] = base
            entry["mega_stone"] = mon.get("requiredItem")
            base_id = to_id(base)
            if base_id not in mod_species:  # e.g. Meowstic-F shares Meowstic's entry
                base_id = to_id(mon["baseSpecies"])
                entry["mega_of"] = mon["baseSpecies"]
            megas.setdefault(base_id, []).append(mon["name"])
        else:
            entry["moves"] = learnset_for(sid)
            if not entry["moves"]:
                print(f"  warning: no learnset found for {mon['name']}", file=sys.stderr)
        species[sid] = entry

    for base_id, forms in megas.items():
        if base_id in species:
            species[base_id]["megas"] = forms
        else:
            print(f"  warning: Mega base {base_id} is not legal", file=sys.stderr)

    # Only keep moves something legal can actually learn.
    learnable = {to_id(m) for s in species.values() for m in s.get("moves", [])}
    moves = {k: v for k, v in moves.items() if k in learnable}

    data = {
        "format": FORMAT,
        "rules": RULES,
        "generated": date.today().isoformat(),
        "source": "Pokemon Showdown (smogon/pokemon-showdown, mod: %s)" % MOD,
        "species": dict(sorted(species.items())),
        "items": dict(sorted(items.items())),
        "moves": dict(sorted(moves.items())),
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    n_mega = sum(1 for s in species.values() if "mega_of" in s)
    print(f"Wrote {OUT.name}: {len(species) - n_mega} Pokemon + {n_mega} Mega forms, "
          f"{len(items)} items, {len(moves)} moves ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
