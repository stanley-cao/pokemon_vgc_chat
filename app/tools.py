"""Tools the coach can call, and the dispatcher that runs them."""

from __future__ import annotations

import json

from . import knowledge, meta

_STAT_POINTS = {
    "type": "object",
    "description": "Stat Points per stat (0-32 each, 66 total). Omitted stats are 0.",
    "properties": {s: {"type": "integer"} for s in knowledge.STATS},
}

TOOLS = [
    {
        "name": "get_meta_overview",
        "description": (
            "Current metagame snapshot from Pikalytics: the 50 most-used Pokemon with usage and win "
            "rates, the most common 2/3/4-Pokemon cores, and recent top tournament teams. Call this "
            "before recommending a team or discussing what is strong right now."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_pokemon_usage",
        "description": (
            "How one Pokemon is actually played in the current format: most common moves, abilities, "
            "items, teammates, and sample sets from winning tournament teams. Use the base species "
            "name (e.g. 'Charizard', not 'Charizard-Mega-Y'). Rare Pokemon may have no data."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"pokemon": {"type": "string"}},
            "required": ["pokemon"],
        },
    },
    {
        "name": "get_pokemon_data",
        "description": (
            "Authoritative game data for up to 6 Pokemon in this format: types, base stats, abilities, "
            "type matchups, Mega Evolutions, and the complete list of moves each can learn. Movepools "
            "in Pokemon Champions differ from other games, so check here before choosing moves."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"pokemon": {"type": "array", "items": {"type": "string"}, "maxItems": 6}},
            "required": ["pokemon"],
        },
    },
    {
        "name": "search_pokemon",
        "description": (
            "Search the legal pool. Filters combine with AND. Examples: every Pokemon that learns "
            "Tailwind; Water types with Intimidate; Pokemon slower than base 50 Speed for Trick Room."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "types": {"type": "array", "items": {"type": "string"},
                          "description": "One or two types the Pokemon (or its Mega) must have."},
                "move": {"type": "string", "description": "A move it must be able to learn."},
                "ability": {"type": "string", "description": "An ability it (or its Mega) can have."},
                "min_speed": {"type": "integer", "description": "Minimum base Speed."},
                "max_speed": {"type": "integer", "description": "Maximum base Speed."},
                "has_mega": {"type": "boolean"},
            },
        },
    },
    {
        "name": "get_move_data",
        "description": "Type, category, power, accuracy, priority and targeting for up to 10 moves.",
        "input_schema": {
            "type": "object",
            "properties": {"moves": {"type": "array", "items": {"type": "string"}, "maxItems": 10}},
            "required": ["moves"],
        },
    },
    {
        "name": "validate_team",
        "description": (
            "Check a team against the regulation: legal species, items (no duplicates), abilities, "
            "learnable moves, and Stat Point limits. Returns any problems, each Pokemon's real Level "
            "50 stats (and Mega stats), and shared type weaknesses. Always call this before presenting "
            "a team, and fix every problem it reports. A valid team is also shown to the player as "
            "cards in the app's team panel."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "team": {
                    "type": "array",
                    "maxItems": 6,
                    "items": {
                        "type": "object",
                        "properties": {
                            "species": {"type": "string", "description": "Base species, e.g. 'Charizard'."},
                            "item": {"type": "string"},
                            "ability": {"type": "string"},
                            "nature": {"type": "string"},
                            "moves": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                            "stat_points": _STAT_POINTS,
                            "role": {"type": "string", "description": "A few words, e.g. 'Fake Out support'."},
                        },
                        "required": ["species", "item", "ability", "nature", "moves", "stat_points"],
                    },
                }
            },
            "required": ["team"],
        },
    },
]
# Streamed requests: let tool inputs stream as generated. We validate inputs in run_tool().
for _tool in TOOLS:
    _tool["eager_input_streaming"] = True

LABELS = {
    "get_meta_overview": "Checking the current meta",
    "get_pokemon_usage": "Looking up how {} is played",
    "get_pokemon_data": "Reading data for {}",
    "search_pokemon": "Searching the legal Pokemon pool",
    "get_move_data": "Checking move details",
    "validate_team": "Validating the team",
}


class BadInput(ValueError):
    pass


def _strings(value, limit: int) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise BadInput("expected a list of strings")
    return value[:limit]


def label_for(name: str, args) -> str:
    template = LABELS.get(name, name)
    if not isinstance(args, dict):
        return template.format("...")
    subject = args.get("pokemon")
    if isinstance(subject, list):
        subject = ", ".join(str(s) for s in subject[:6])
    return template.format(subject or "...")


def run_tool(name: str, args) -> tuple[str, dict | None]:
    """Run a tool. Returns (result text for the model, optional validated team for the UI)."""
    if not isinstance(args, dict):
        raise BadInput("tool input must be an object")

    if name == "get_meta_overview":
        return meta.meta_overview(), None

    if name == "get_pokemon_usage":
        if not isinstance(args.get("pokemon"), str):
            raise BadInput("'pokemon' must be a string")
        return meta.pokemon_usage(args["pokemon"]), None

    if name == "get_pokemon_data":
        names = _strings(args.get("pokemon"), 6)
        return json.dumps([knowledge.pokemon_data(n) for n in names]), None

    if name == "get_move_data":
        names = _strings(args.get("moves"), 10)
        return json.dumps([knowledge.move_data(n) for n in names]), None

    if name == "search_pokemon":
        types = args.get("types")
        for key, kind in (("move", str), ("ability", str), ("min_speed", int), ("max_speed", int),
                          ("has_mega", bool)):
            if args.get(key) is not None and not isinstance(args[key], kind):
                raise BadInput(f"'{key}' has the wrong type")
        result = knowledge.search_pokemon(
            types=_strings(types, 2) if types is not None else None,
            move=args.get("move"), ability=args.get("ability"),
            min_speed=args.get("min_speed"), max_speed=args.get("max_speed"),
            has_mega=args.get("has_mega"),
        )
        return json.dumps(result), None

    if name == "validate_team":
        team = args.get("team")
        if not isinstance(team, list) or not all(isinstance(m, dict) for m in team):
            raise BadInput("'team' must be a list of Pokemon objects")
        for m in team:
            if not isinstance(m.get("species"), str):
                raise BadInput("every team member needs a 'species' string")
            if not isinstance(m.get("moves", []), list) or not isinstance(m.get("stat_points", {}), dict):
                raise BadInput("'moves' must be a list and 'stat_points' an object")
        result = knowledge.validate_team(team)
        ui_team = None
        if result["valid"]:
            roles = {knowledge.to_id(m["species"]): m.get("role") for m in team}
            ui_team = [{**m, "role": roles.get(knowledge.to_id(m["species"]))} for m in result["team"]]
        return json.dumps(result), ui_team

    raise BadInput(f"unknown tool '{name}'")
