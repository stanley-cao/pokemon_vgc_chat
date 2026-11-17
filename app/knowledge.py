"""
Static knowledge about the current regulation: legal Pokemon, items, moves, rules.
Loaded once from data/format.json (built by scripts/build_data.py).
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "format.json"

_data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

FORMAT: dict = _data["format"]
RULES: dict = _data["rules"]
GENERATED: str = _data["generated"]
SPECIES: dict[str, dict] = _data["species"]
ITEMS: dict[str, dict] = _data["items"]
MOVES: dict[str, dict] = _data["moves"]

STATS = ("hp", "atk", "def", "spa", "spd", "spe")

# nature -> (boosted stat, lowered stat); neutral natures map to None
NATURES: dict[str, tuple[str, str] | None] = {
    "Hardy": None, "Docile": None, "Serious": None, "Bashful": None, "Quirky": None,
    "Lonely": ("atk", "def"), "Brave": ("atk", "spe"), "Adamant": ("atk", "spa"), "Naughty": ("atk", "spd"),
    "Bold": ("def", "atk"), "Relaxed": ("def", "spe"), "Impish": ("def", "spa"), "Lax": ("def", "spd"),
    "Timid": ("spe", "atk"), "Hasty": ("spe", "def"), "Jolly": ("spe", "spa"), "Naive": ("spe", "spd"),
    "Modest": ("spa", "atk"), "Mild": ("spa", "def"), "Quiet": ("spa", "spe"), "Rash": ("spa", "spd"),
    "Calm": ("spd", "atk"), "Gentle": ("spd", "def"), "Sassy": ("spd", "spe"), "Careful": ("spd", "spa"),
}

TYPES = ["Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground",
         "Flying", "Psychic", "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel", "Fairy"]

# attacking type -> (super effective vs, not very effective vs, no effect vs)
_CHART = {
    "Normal": ("", "Rock Steel", "Ghost"),
    "Fire": ("Grass Ice Bug Steel", "Fire Water Rock Dragon", ""),
    "Water": ("Fire Ground Rock", "Water Grass Dragon", ""),
    "Electric": ("Water Flying", "Electric Grass Dragon", "Ground"),
    "Grass": ("Water Ground Rock", "Fire Grass Poison Flying Bug Dragon Steel", ""),
    "Ice": ("Grass Ground Flying Dragon", "Fire Water Ice Steel", ""),
    "Fighting": ("Normal Ice Rock Dark Steel", "Poison Flying Psychic Bug Fairy", "Ghost"),
    "Poison": ("Grass Fairy", "Poison Ground Rock Ghost", "Steel"),
    "Ground": ("Fire Electric Poison Rock Steel", "Grass Bug", "Flying"),
    "Flying": ("Grass Fighting Bug", "Electric Rock Steel", ""),
    "Psychic": ("Fighting Poison", "Psychic Steel", "Dark"),
    "Bug": ("Grass Psychic Dark", "Fire Fighting Poison Flying Ghost Steel Fairy", ""),
    "Rock": ("Fire Ice Flying Bug", "Fighting Ground Steel", ""),
    "Ghost": ("Psychic Ghost", "Dark", "Normal"),
    "Dragon": ("Dragon", "Steel", "Fairy"),
    "Dark": ("Psychic Ghost", "Fighting Dark Fairy", ""),
    "Steel": ("Ice Rock Fairy", "Fire Water Electric Steel", ""),
    "Fairy": ("Fighting Dragon Dark", "Fire Poison Steel", ""),
}


def to_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def effectiveness(attack_type: str, defender_types: list[str]) -> float:
    strong, weak, none = (s.split() for s in _CHART[attack_type])
    mult = 1.0
    for t in defender_types:
        mult *= 2 if t in strong else 0.5 if t in weak else 0 if t in none else 1
    return mult


def matchups(types: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"weak": [], "resist": [], "immune": []}
    for atk in TYPES:
        m = effectiveness(atk, types)
        if m == 0:
            out["immune"].append(atk)
        elif m > 1:
            out["weak"].append(f"{atk} ({m:g}x)")
        elif m < 1:
            out["resist"].append(f"{atk} ({m:g}x)")
    return out


# ── Lookups ───────────────────────────────────────────────────────────────────

def _resolve(name: str, table: dict[str, dict]) -> tuple[str | None, list[str]]:
    """Return (id, suggestions). id is None when there is no confident match."""
    key = to_id(name)
    if key in table:
        return key, []
    close = difflib.get_close_matches(key, table.keys(), n=4, cutoff=0.75)
    partial = [k for k in table if key and (k.startswith(key) or key.startswith(k))][:4]
    suggestions = [table[k]["name"] for k in dict.fromkeys(close + partial)]
    return None, suggestions


def find_species(name: str) -> tuple[dict | None, list[str]]:
    key, suggestions = _resolve(name, SPECIES)
    return (SPECIES[key] if key else None), suggestions


def base_form(mon: dict) -> dict:
    """The Pokemon you actually put on the team (Megas resolve to their base form)."""
    if "mega_of" in mon:
        return SPECIES.get(to_id(mon["mega_of"]), mon)
    return mon


def final_stats(base: dict[str, int], points: dict[str, int], nature: str) -> dict[str, int]:
    """Level 50 stats in Pokemon Champions: base + Stat Points + 20 (HP: + 75), then nature."""
    mod = NATURES.get(nature)
    out = {}
    for s in STATS:
        if s == "hp":
            out[s] = base[s] + points.get(s, 0) + 75
            continue
        value = base[s] + points.get(s, 0) + 20
        if mod and mod[0] == s:
            value = value * 110 // 100
        elif mod and mod[1] == s:
            value = value * 90 // 100
        out[s] = value
    return out


def pokemon_data(name: str) -> dict:
    mon, suggestions = find_species(name)
    if not mon:
        return {"error": f"'{name}' is not legal in {FORMAT['name']} (or is misspelled).",
                "did_you_mean": suggestions}
    base = base_form(mon)
    out = {
        "name": base["name"],
        "types": base["types"],
        "base_stats": base["stats"],
        "abilities": base["abilities"],
        "matchups": matchups(base["types"]),
        "learnable_moves": base.get("moves", []),
    }
    megas = []
    for mega_name in base.get("megas", []):
        m = SPECIES[to_id(mega_name)]
        megas.append({"name": m["name"], "mega_stone": m["mega_stone"], "types": m["types"],
                      "base_stats": m["stats"], "ability": m["abilities"][0],
                      "matchups": matchups(m["types"])})
    if megas:
        out["mega_evolutions"] = megas
    return out


def move_data(name: str) -> dict:
    key, suggestions = _resolve(name, MOVES)
    if not key:
        return {"error": f"'{name}' is not a legal move in {FORMAT['name']}.", "did_you_mean": suggestions}
    return MOVES[key]


def search_pokemon(types: list[str] | None = None, move: str | None = None,
                   ability: str | None = None, min_speed: int | None = None,
                   max_speed: int | None = None, has_mega: bool | None = None) -> dict:
    """Filter the legal pool. All filters are ANDed."""
    want_types = {t.capitalize() for t in (types or [])}
    move_name = None
    if move:
        mv = move_data(move)
        if "error" in mv:
            return mv
        move_name = mv["name"]
    ability_id = to_id(ability) if ability else None

    results = []
    for mon in SPECIES.values():
        if "mega_of" in mon:
            continue
        forms = [mon] + [SPECIES[to_id(m)] for m in mon.get("megas", [])]
        if want_types and not any(want_types <= set(f["types"]) for f in forms):
            continue
        if move_name and move_name not in mon["moves"]:
            continue
        if ability_id and not any(ability_id in map(to_id, f["abilities"]) for f in forms):
            continue
        if min_speed is not None and mon["stats"]["spe"] < min_speed:
            continue
        if max_speed is not None and mon["stats"]["spe"] > max_speed:
            continue
        if has_mega is not None and bool(mon.get("megas")) != has_mega:
            continue
        s = mon["stats"]
        results.append({
            "name": mon["name"], "types": "/".join(mon["types"]),
            "stats": f"{s['hp']}/{s['atk']}/{s['def']}/{s['spa']}/{s['spd']}/{s['spe']}",
            "abilities": mon["abilities"], **({"megas": mon["megas"]} if mon.get("megas") else {}),
        })
    results.sort(key=lambda r: r["name"])
    return {"count": len(results), "stat_order": "HP/Atk/Def/SpA/SpD/Spe", "pokemon": results[:60],
            **({"note": "Showing the first 60; add filters to narrow down."} if len(results) > 60 else {})}


# ── Team validation ───────────────────────────────────────────────────────────

def validate_team(team: list[dict]) -> dict:
    """Check a team against the regulation and return computed stats + type coverage."""
    problems: list[str] = []
    notes: list[str] = []
    members: list[dict] = []
    seen_species: set[str] = set()
    seen_items: set[str] = set()
    mega_count = 0

    if not 1 <= len(team) <= RULES["team_size"]:
        problems.append(f"A team has 1-{RULES['team_size']} Pokemon; got {len(team)}.")

    for slot in team[: RULES["team_size"]]:
        label = str(slot.get("species", "?"))
        mon, suggestions = find_species(label)
        if not mon:
            hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
            problems.append(f"{label}: not legal in {FORMAT['name']}.{hint}")
            continue
        named_mega = mon if "mega_of" in mon else None
        mon = base_form(mon)
        name = mon["name"]

        family = name.split("-")[0] if name.split("-")[0] in ("Rotom", "Tauros") else name
        if family in seen_species:
            problems.append(f"{name}: duplicate species (Species Clause).")
        seen_species.add(family)

        # Item
        item_name = slot.get("item") or ""
        item_key, item_sugg = _resolve(item_name, ITEMS) if item_name else (None, [])
        mega_form = None
        if not item_name:
            notes.append(f"{name}: no held item.")
        elif not item_key:
            hint = f" Did you mean: {', '.join(item_sugg)}?" if item_sugg else ""
            problems.append(f"{name}: item '{item_name}' is not available in {FORMAT['name']}.{hint}")
        else:
            item = ITEMS[item_key]
            item_name = item["name"]
            if item_key in seen_items:
                problems.append(f"{name}: {item_name} is already held by a teammate (Item Clause).")
            seen_items.add(item_key)
            if "mega_stone_for" in item:
                match = [m for m in mon.get("megas", []) if SPECIES[to_id(m)]["mega_stone"] == item_name]
                if match:
                    mega_form = SPECIES[to_id(match[0])]
                    mega_count += 1
                else:
                    problems.append(f"{name}: cannot use {item_name} (it is for {', '.join(item['mega_stone_for'])}).")
        if named_mega and (not mega_form or mega_form["name"] != named_mega["name"]):
            problems.append(f"{named_mega['name']}: needs to hold {named_mega['mega_stone']} on {name}.")

        # Ability
        ability = slot.get("ability") or ""
        if to_id(ability) not in map(to_id, mon["abilities"]):
            problems.append(f"{name}: ability '{ability}' is not available. Options: {', '.join(mon['abilities'])}.")

        # Moves
        moves = [m for m in (slot.get("moves") or []) if m]
        if not 1 <= len(moves) <= 4:
            problems.append(f"{name}: needs 1-4 moves, got {len(moves)}.")
        legal_ids = {to_id(m): m for m in mon["moves"]}
        clean_moves = []
        for mv in moves[:4]:
            if to_id(mv) not in legal_ids:
                close = difflib.get_close_matches(to_id(mv), legal_ids.keys(), n=3, cutoff=0.7)
                hint = f" Similar legal moves: {', '.join(legal_ids[c] for c in close)}." if close else ""
                problems.append(f"{name}: cannot learn '{mv}' in this format.{hint}")
            elif legal_ids[to_id(mv)] in clean_moves:
                problems.append(f"{name}: move '{mv}' is listed twice.")
            else:
                clean_moves.append(legal_ids[to_id(mv)])

        # Nature + Stat Points
        nature = str(slot.get("nature") or "Hardy").capitalize()
        if nature not in NATURES:
            problems.append(f"{name}: unknown nature '{nature}'.")
            nature = "Hardy"
        raw_points = slot.get("stat_points") or {}
        points = {}
        for s in STATS:
            v = raw_points.get(s, 0)
            points[s] = v if isinstance(v, int) and not isinstance(v, bool) else 0
            if points[s] != v or not 0 <= v <= RULES["stat_points_per_stat"]:
                problems.append(f"{name}: {s} Stat Points must be a whole number from 0 to "
                                f"{RULES['stat_points_per_stat']} (got {v}).")
                points[s] = max(0, min(RULES["stat_points_per_stat"], points[s]))
        total = sum(points.values())
        if total > RULES["stat_points_total"]:
            problems.append(f"{name}: {total} Stat Points used; the limit is {RULES['stat_points_total']}.")
        elif total < RULES["stat_points_total"]:
            notes.append(f"{name}: only {total}/{RULES['stat_points_total']} Stat Points used.")

        member = {
            "species": name, "types": mon["types"], "item": item_name, "ability": ability,
            "nature": nature, "moves": clean_moves, "stat_points": points,
            "stats": final_stats(mon["stats"], points, nature),
        }
        if mega_form:
            member["mega"] = {"name": mega_form["name"], "types": mega_form["types"],
                              "ability": mega_form["abilities"][0],
                              "stats": final_stats(mega_form["stats"], points, nature)}
        members.append(member)

    if mega_count > 1:
        notes.append(f"{mega_count} Mega Stones on the team: only one Pokemon can Mega Evolve per battle, "
                     "so plan which one you bring for each matchup.")

    # Defensive type overview (base forms; abilities like Levitate are not considered)
    coverage = {}
    for atk in TYPES:
        weak = [m["species"] for m in members if effectiveness(atk, m["types"]) > 1]
        resist = [m["species"] for m in members if effectiveness(atk, m["types"]) < 1]
        if len(weak) >= 3 or (len(weak) >= 2 and not resist):
            coverage[atk] = {"weak": weak, "resist_or_immune": resist}

    return {
        "valid": not problems,
        "problems": problems,
        "notes": notes,
        "shared_weaknesses": coverage or "No type hits 3+ members, and every doubled weakness has a resist.",
        "team": members,
    }
