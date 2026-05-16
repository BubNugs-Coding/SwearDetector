import argparse
from pathlib import Path

from swear_detector.beep import play_beep
from swear_detector.config import load_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Listen for profanity and play a loud beep (macOS, local Whisper)."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to config.json",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in the terminal instead of the graphical UI",
    )
    parser.add_argument(
        "--test-beep",
        action="store_true",
        help="Play the punishment beep and exit",
    )
    args = parser.parse_args()

    settings = load_settings(args.config)

    if args.test_beep:
        print("Playing test beep...")
        play_beep(settings.beep_volume)
        return

    if args.cli:
        from swear_detector.detector import SwearDetector

        print("Listening... (Ctrl+C to stop)")
        SwearDetector(settings).run()
        return

    from swear_detector.gui import run_gui

    run_gui(args.config)


if __name__ == "__main__":
    main()
