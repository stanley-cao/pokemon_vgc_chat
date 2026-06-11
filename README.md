# Pokemon VGC AI Team Builder Coach

A command-line AI chatbot for competitive Pokemon team building.
Runs 100% locally on your Mac via **Ollama** — no API keys, no accounts, no cost, no internet required.

---

## Requirements

- macOS (any recent version)
- Python 3.10+
- Ollama installed and running

---

## First-time setup

### 1. Install Ollama
Download from **ollama.com** → open the .dmg → drag to Applications → launch it.
You'll see a llama icon in your Mac menu bar when it's running.

### 2. Download the AI model (one time, ~2GB)
```bash
ollama pull llama3.2
```

### 3. Open Terminal and go to the project
```bash
cd ~/Downloads/pokemon_vgc_coach
```

### 4. Create a virtual environment
```bash
python3 -m venv venv
source venv/bin/activate
```
Your prompt will show **(venv)** when active.

### 5. Install dependencies
```bash
pip install -r requirements.txt
```

### 6. Run it!
```bash
python3 main.py
```

---

## Every time you want to use it

Make sure Ollama is running (check your menu bar for the llama icon), then:

```bash
cd ~/Downloads/pokemon_vgc_coach
source venv/bin/activate
python3 main.py
```

---

## Launch options

```bash
python3 main.py                   # VGC Doubles (default)
python3 main.py --format ladder   # Singles ranked ladder
python3 main.py --format reg-g    # Regulation G VGC
python3 main.py --no-color        # Plain text, no colors
python3 main.py --export save.txt # Auto-save session on exit
```

---

## In-app commands

| Command            | What it does                     |
|--------------------|----------------------------------|
| `/help`            | Show all commands                |
| `/format vgc`      | Switch to VGC Doubles            |
| `/format ladder`   | Switch to Ranked Ladder          |
| `/format reg-g`    | Switch to Regulation G           |
| `/team`            | Ask for a full team suggestion   |
| `/clear`           | Clear conversation history       |
| `/history`         | Show conversation so far         |
| `/export`          | Save session to a .txt file      |
| `/exit` or Ctrl+C  | Quit                             |

---

## Changing the AI model

Open `coach.py` and change the MODEL line near the top:

```python
MODEL = "llama3.2"   # default
# other options (must run `ollama pull <name>` first):
# MODEL = "mistral"
# MODEL = "llama3.1"
# MODEL = "gemma2"
```

---

## Project structure

```
pokemon_vgc_coach/
├── main.py                  # Entry point & CLI flags
├── coach.py                 # Ollama chat logic, session management
├── requirements.txt         # Just: ollama + python-dotenv
├── README.md
├── data/
│   └── system_prompt.py     # VGC knowledge prompt, switches per format
└── utils/
    ├── display.py            # Terminal colors, banners, prompts
    └── commands.py           # Slash command handler
```
