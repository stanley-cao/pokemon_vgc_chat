"""
Pokemon VGC Team Builder AI Coach
----------------------------------
A CLI-based AI chatbot for competitive Pokemon team building.
Supports VGC Doubles, Ranked Ladder, Regulation G, and Pokemon Champions Reg M-A.

Usage:
    python main.py
    python main.py --format vgc
    python main.py --format ladder
    python main.py --format reg-g
    python main.py --format reg-ma
    python main.py --export my_team.txt
"""

import argparse
from coach import PokemonCoach
from utils.display import print_banner, print_help, clear_screen


def parse_args():
    parser = argparse.ArgumentParser(
        description="Pokemon VGC AI Team Builder Coach",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                        # Start with default VGC format
  python main.py --format ladder        # Start in singles ladder mode
  python main.py --format reg-g         # Start in Regulation G mode
  python main.py --format reg-ma        # Start in Pokemon Champions Reg M-A mode
  python main.py --no-color             # Disable colored output
        """
    )
    parser.add_argument(
        "--format", "-f",
        choices=["vgc", "ladder", "reg-g", "reg-ma"],
        default="vgc",
        help="Competitive format to use (default: vgc)"
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored terminal output"
    )
    parser.add_argument(
        "--export", "-e",
        metavar="FILE",
        help="File path to export conversation history on exit"
    )
    return parser.parse_args()


def main():
    args = parse_args()

    clear_screen()
    print_banner(color=not args.no_color)

    coach = PokemonCoach(
        battle_format=args.format,
        use_color=not args.no_color,
        export_file=args.export
    )

    print_help(use_color=not args.no_color)
    coach.run()


if __name__ == "__main__":
    main()
