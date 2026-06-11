"""
Terminal display utilities — colors, banners, prompts.
Gracefully degrades when color is disabled.
"""

import os
import shutil


class Colors:
    RED      = "\033[91m"
    YELLOW   = "\033[93m"
    GREEN    = "\033[92m"
    BLUE     = "\033[94m"
    CYAN     = "\033[96m"
    MAGENTA  = "\033[95m"
    WHITE    = "\033[97m"
    BOLD     = "\033[1m"
    DIM      = "\033[2m"
    RESET    = "\033[0m"

    @staticmethod
    def disable():
        for attr in ["RED","YELLOW","GREEN","BLUE","CYAN","MAGENTA","WHITE","BOLD","DIM","RESET"]:
            setattr(Colors, attr, "")


BANNER = r"""
  ██████╗  ██████╗ ██╗  ██╗███████╗███╗   ███╗ ██████╗ ███╗   ██╗
  ██╔══██╗██╔═══██╗██║ ██╔╝██╔════╝████╗ ████║██╔═══██╗████╗  ██║
  ██████╔╝██║   ██║█████╔╝ █████╗  ██╔████╔██║██║   ██║██╔██╗ ██║
  ██╔═══╝ ██║   ██║██╔═██╗ ██╔══╝  ██║╚██╔╝██║██║   ██║██║╚██╗██║
  ██║     ╚██████╔╝██║  ██╗███████╗██║ ╚═╝ ██║╚██████╔╝██║ ╚████║
  ╚═╝      ╚═════╝ ╚═╝  ╚═╝╚══════╝╚═╝     ╚═╝ ╚═════╝ ╚═╝  ╚═══╝
         VGC AI Team Builder Coach — Powered by Claude
"""

MINI_BANNER = """
  ╔══════════════════════════════════════════╗
  ║   POKEMON VGC AI TEAM BUILDER COACH     ║
  ║        Powered by Claude                ║
  ╚══════════════════════════════════════════╝
"""


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def print_banner(color: bool = True):
    terminal_width = shutil.get_terminal_size((80, 20)).columns
    use_mini = terminal_width < 80

    if color:
        c = Colors.RED + Colors.BOLD
        reset = Colors.RESET
    else:
        c = reset = ""

    banner = MINI_BANNER if use_mini else BANNER
    print(c + banner + reset)


def print_format_banner(format_name: str, use_color: bool = True):
    if use_color:
        print(f"\n  {Colors.CYAN}▶ Format:{Colors.RESET} {Colors.BOLD}{format_name}{Colors.RESET}\n")
    else:
        print(f"\n  Format: {format_name}\n")


def print_help(use_color: bool = True):
    c = Colors if use_color else Colors  # always use — colors are empty strings if disabled
    lines = [
        f"\n  {c.DIM}{'─' * 50}{c.RESET}",
        f"  {c.BOLD}Commands:{c.RESET}",
        f"  {c.YELLOW}/help{c.RESET}              Show this help",
        f"  {c.YELLOW}/format <name>{c.RESET}     Switch format  (vgc | ladder | reg-g | reg-ma)",
        f"  {c.YELLOW}/clear{c.RESET}             Clear conversation history",
        f"  {c.YELLOW}/history{c.RESET}           Show conversation summary",
        f"  {c.YELLOW}/export [file]{c.RESET}     Export session to a .txt file",
        f"  {c.YELLOW}/team{c.RESET}              Ask for a full team suggestion",
        f"  {c.YELLOW}/refresh{c.RESET}        Re-fetch Regulation M-A legal list",
        f"  {c.YELLOW}/exit{c.RESET}  or  Ctrl+C  Quit",
        f"  {c.DIM}{'─' * 50}{c.RESET}",
        f"  {c.DIM}Ask anything: EV spreads, movesets, team builds, counters...{c.RESET}\n",
    ]
    print("\n".join(lines))


def print_user_prompt(use_color: bool = True) -> str:
    if use_color:
        prompt = f"\n  {Colors.GREEN}{Colors.BOLD}You{Colors.RESET}{Colors.GREEN} ▶{Colors.RESET}  "
    else:
        prompt = "\n  You > "
    return input(prompt)


def print_ai_message(text: str, end: str = "\n", use_color: bool = True):
    if use_color:
        prefix = f"\n  {Colors.RED}{Colors.BOLD}Coach{Colors.RESET}{Colors.RED} ▶{Colors.RESET}  "
    else:
        prefix = "\n  Coach > "
    print(prefix, end="", flush=True)
    if text:
        print(text, end=end)


def print_info(msg: str, use_color: bool = True):
    if use_color:
        print(f"\n  {Colors.CYAN}ℹ{Colors.RESET}  {msg}")
    else:
        print(f"\n  [INFO] {msg}")


def print_error(msg: str, use_color: bool = True):
    if use_color:
        print(f"\n  {Colors.RED}✗{Colors.RESET}  {msg}")
    else:
        print(f"\n  [ERROR] {msg}")


def print_success(msg: str, use_color: bool = True):
    if use_color:
        print(f"\n  {Colors.GREEN}✓{Colors.RESET}  {msg}")
    else:
        print(f"\n  [OK] {msg}")
