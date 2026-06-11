"""
Slash command handling for the Pokemon VGC Coach CLI.
"""

from utils.display import print_help, print_error, print_info

COMMANDS = {
    "/help":    "Show help and available commands",
    "/format":  "Switch format  (/format vgc | ladder | reg-g | reg-ma)",
    "/clear":   "Clear conversation history",
    "/history": "Show conversation summary",
    "/export":  "Export session  (/export  or  /export filename.txt)",
    "/team":    "Shortcut: ask for a full team suggestion",
    "/refresh": "Re-scrape MetaVGC for the latest Regulation M-A legal list",
    "/exit":    "Exit the program",
    "/quit":    "Exit the program",
}

QUICK_PROMPTS = {
    "/team": (
        "Please suggest a full competitive team for the current format. "
        "I haven't told you which Pokemon I want yet — please ask me what "
        "Pokemon or archetype I'd like to build around."
    ),
}


def is_command(text: str) -> bool:
    return text.startswith("/")


def handle_command(text: str, coach, use_color: bool = True) -> str | None:
    """
    Process a slash command.
    Returns "EXIT" to signal the main loop should stop, or None to continue.
    """
    parts = text.strip().split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in ("/exit", "/quit"):
        return "EXIT"

    elif cmd == "/help":
        print_help(use_color)

    elif cmd == "/format":
        if not arg:
            print_error(
                "Usage: /format <name>   (choices: vgc, ladder, reg-g, reg-ma)",
                use_color
            )
        else:
            coach.switch_format(arg.lower())

    elif cmd == "/clear":
        coach.clear_history()

    elif cmd == "/history":
        coach.show_history()

    elif cmd == "/export":
        coach.export_session(arg if arg else None)

    elif cmd == "/team":
        coach._chat(QUICK_PROMPTS["/team"])

    elif cmd == "/refresh":
        coach.refresh_regulation()

    else:
        print_error(
            f"Unknown command: {cmd}\n  Type /help to see available commands.",
            use_color
        )

    return None
