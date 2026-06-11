"""
PokemonCoach — Core chatbot logic.
Uses Ollama (local AI) + PokeAPI (real stats) + MetaVGC (Reg M-A legal list).
"""

import sys
from datetime import datetime

import ollama

from utils.display import (
    print_ai_message, print_user_prompt,
    print_info, print_error, print_success, print_format_banner
)
from utils.commands import handle_command, is_command
from data.system_prompt import build_system_prompt
from data.pokemon_data import (
    fetch_regulation_ma,
    fetch_pokemon_data,
    extract_pokemon_names,
    format_regulation_context,
    format_pokemon_context,
)

MODEL = "llama3.2"   # change to "llama3.1:8b" or "mistral" if you pulled a larger model


class PokemonCoach:
    FORMATS = {
        "vgc":    "VGC Doubles (Series 1)",
        "ladder": "Ranked Ladder (Singles)",
        "reg-g":  "Regulation G VGC",
        "reg-ma": "Pokemon Champions Regulation M-A",
    }

    def __init__(self, battle_format: str = "vgc", use_color: bool = True, export_file: str = None):
        self.use_color = use_color
        self.export_file = export_file
        self.battle_format = battle_format
        self.session_start = datetime.now()
        self.message_count = 0
        self._history = []  # {"role": ..., "content": ...}

        self._check_ollama()

        # Load Regulation M-A data (scrapes MetaVGC once, then uses cache)
        print_info("Loading Regulation M-A legal pool...", use_color)
        self.regulation = fetch_regulation_ma()
        if self.regulation["pokemon"]:
            print_info(
                f"Loaded {len(self.regulation['pokemon'])} legal Pokemon, "
                f"{len(self.regulation['items'])} items for Reg M-A.",
                use_color
            )
        else:
            print_info(
                "Could not load Reg M-A list (offline?). "
                "AI will still work but won't enforce legality.",
                use_color
            )

        print_format_banner(self.FORMATS[self.battle_format], use_color)

    # ------------------------------------------------------------------
    # Startup check
    # ------------------------------------------------------------------

    def _check_ollama(self):
        try:
            models = ollama.list()
            available = [m.model for m in models.models]
            if not any(MODEL in m for m in available):
                print_error(
                    f"Model '{MODEL}' not found.\n"
                    f"  Run this to download it:\n\n"
                    f"      ollama pull {MODEL}\n\n"
                    f"  Models currently on your machine: {available or 'none'}",
                    self.use_color
                )
                sys.exit(1)
        except Exception:
            print_error(
                "Cannot connect to Ollama.\n"
                "  Make sure Ollama is running (check your Mac menu bar for the llama icon).",
                self.use_color
            )
            sys.exit(1)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self):
        while True:
            try:
                user_input = print_user_prompt(self.use_color)
            except (KeyboardInterrupt, EOFError):
                self._exit_gracefully()
                break

            user_input = user_input.strip()
            if not user_input:
                continue

            if is_command(user_input):
                result = handle_command(user_input, coach=self, use_color=self.use_color)
                if result == "EXIT":
                    self._exit_gracefully()
                    break
                continue

            self._chat(user_input)

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------

    def _chat(self, user_text: str):
        """
        1. Detect any Pokemon names in the message
        2. Fetch their real data from PokeAPI
        3. Inject real data + Reg M-A legality into the prompt
        4. Stream response from Ollama
        """
        format_label = self.FORMATS.get(self.battle_format, self.battle_format)

        # ── Step 1: detect mentioned Pokemon ──────────────────────────
        mentioned = []
        if self.regulation["pokemon"]:
            mentioned = extract_pokemon_names(user_text, self.regulation["pokemon"])

        # ── Step 2: fetch PokeAPI data for mentioned Pokemon ──────────
        pokemon_data_list = []
        if mentioned:
            print_info(
                f"Fetching real data for: {', '.join(mentioned)}...",
                self.use_color
            )
            for name in mentioned:
                data = fetch_pokemon_data(name)
                if data:
                    pokemon_data_list.append(data)

        # ── Step 3: build enriched user message ───────────────────────
        context_blocks = []

        if self.regulation["pokemon"] and self.battle_format == "reg-ma":
            context_blocks.append(format_regulation_context(self.regulation))

        if pokemon_data_list:
            context_blocks.append(format_pokemon_context(pokemon_data_list))

        if context_blocks:
            enriched = "\n\n".join(context_blocks) + f"\n\n[Active format: {format_label}]\n\n{user_text}"
        else:
            enriched = f"[Active format: {format_label}]\n\n{user_text}"

        # ── Step 4: call Ollama ───────────────────────────────────────
        messages = [
            {"role": "system", "content": build_system_prompt(self.battle_format)},
            *self._history,
            {"role": "user", "content": enriched},
        ]

        print()
        full_response = ""

        try:
            print_ai_message("", end="", use_color=self.use_color)

            stream = ollama.chat(model=MODEL, messages=messages, stream=True)
            for chunk in stream:
                text = chunk.message.content or ""
                print(text, end="", flush=True)
                full_response += text

            print("\n")

            # Save clean user text (not the enriched version) to history
            self._history.append({"role": "user",      "content": user_text})
            self._history.append({"role": "assistant",  "content": full_response})
            self.message_count += 1

        except ollama.ResponseError as e:
            print("\n")
            print_error(f"Ollama error: {e.error}", self.use_color)
        except Exception as e:
            print("\n")
            err = str(e)
            if "connect" in err.lower():
                print_error("Lost connection to Ollama. Is the app still running?", self.use_color)
            else:
                print_error(f"Unexpected error: {e}", self.use_color)
        except KeyboardInterrupt:
            print("\n")
            print_info("Response interrupted.", self.use_color)

    # ------------------------------------------------------------------
    # Format switching
    # ------------------------------------------------------------------

    def switch_format(self, new_format: str):
        if new_format not in self.FORMATS:
            print_error(
                f"Unknown format '{new_format}'. "
                f"Choose from: {', '.join(self.FORMATS)}",
                self.use_color
            )
            return
        self.battle_format = new_format
        print_format_banner(self.FORMATS[new_format], self.use_color)
        print_info("Format switched! History preserved.", self.use_color)

    # ------------------------------------------------------------------
    # Regulation refresh
    # ------------------------------------------------------------------

    def refresh_regulation(self):
        """Force re-scrape MetaVGC for the latest Reg M-A list."""
        print_info("Re-scraping MetaVGC for the latest Regulation M-A data...", self.use_color)
        self.regulation = fetch_regulation_ma(force_refresh=True)
        print_success(
            f"Updated: {len(self.regulation['pokemon'])} legal Pokemon, "
            f"{len(self.regulation['items'])} items.",
            self.use_color
        )

    # ------------------------------------------------------------------
    # History / export / exit  (unchanged from before)
    # ------------------------------------------------------------------

    def clear_history(self):
        self._history.clear()
        self.message_count = 0
        print_success("Conversation history cleared.", self.use_color)

    def show_history(self):
        if not self._history:
            print_info("No conversation history yet.", self.use_color)
            return
        print()
        for i, entry in enumerate(self._history):
            role = "YOU" if entry["role"] == "user" else "AI"
            lines = entry["content"].strip().split("\n")
            print(f"  [{i+1}] {role}")
            for line in lines[:3]:
                print(f"       {line}")
            if len(lines) > 3:
                print(f"       ... ({len(lines) - 3} more lines)")
            print()

    def export_session(self, filepath: str = None):
        path = filepath or self.export_file or \
               f"vgc_session_{self.session_start.strftime('%Y%m%d_%H%M%S')}.txt"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("Pokemon VGC AI Coach — Session Export\n")
                f.write("=" * 50 + "\n")
                f.write(f"Date:     {self.session_start.strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Format:   {self.FORMATS.get(self.battle_format)}\n")
                f.write(f"Messages: {self.message_count}\n")
                f.write("=" * 50 + "\n\n")
                for entry in self._history:
                    role = "YOU" if entry["role"] == "user" else "AI COACH"
                    f.write(f"[{role}]\n{entry['content']}\n\n{'-' * 40}\n\n")
            print_success(f"Exported to: {path}", self.use_color)
        except OSError as e:
            print_error(f"Could not write file: {e}", self.use_color)

    def _exit_gracefully(self):
        if self.export_file and self._history:
            self.export_session(self.export_file)
        print_info(
            f"\nSession ended. {self.message_count} exchanges. Good luck, Trainer!\n",
            self.use_color
        )
