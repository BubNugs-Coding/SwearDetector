# SwearDetector

macOS app that listens to your microphone, transcribes speech locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and plays a loud beep when it hears a word on your blocklist.

Free, offline, no API keys. Audio stays on your machine.

**Repository:** [github.com/BubNugs-Coding/SwearDetector](https://github.com/BubNugs-Coding/SwearDetector)

**Showcase site (GitHub Pages):** enable **Settings → Pages → Deploy from branch → `/docs`** on `main`, then open [bubnugs-coding.github.io/SwearDetector](https://bubnugs-coding.github.io/SwearDetector/).

## Setup

```bash
cd /Users/averybird/Documents/Code/SwearDetector
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Grant **Microphone** access when macOS prompts you (System Settings → Privacy & Security → Microphone).

## Run

Opens a graphical window (dark UI with status, activity log, and controls):

```bash
source .venv/bin/activate
pip install -r requirements.txt
python -m swear_detector
```

Uses [Flet](https://flet.dev) (not macOS Tk). If you previously saw a blank gray window, reinstall deps and run again.

Terminal mode (original text output):

```bash
python -m swear_detector --cli
```

Test the beep without listening:

```bash
python -m swear_detector --test-beep
```

## Config

Edit `config.json`:

- **wordlist_file** — path to blocklist (default: `data/en_ldnoobw.txt`, ~400 terms from [LDNOOBW](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words); see `data/ATTRIBUTION.md`)
- **custom_blacklist_file** — your personal additions (default: `data/custom_blacklist.txt`); also editable in the app under **YOUR BLACKLIST**
- **extra_words** — optional extra terms in JSON (prefer the app or `custom_blacklist.txt`)
- **cooldown_seconds** — minimum time between beeps
- **model_size** — Whisper model (`small.en` default; try `base.en` if too slow, `medium.en` if you want more accuracy)
- **energy_threshold** — lower = more sensitive mic triggering (may pick up background noise)
- **stats_file** — where daily flag history is saved (default: `data/stats.json`, gitignored)
- **stats_chart_days** — how many days appear in the bar chart (default: 14)

## Stop

Press `Ctrl+C` in the terminal.
