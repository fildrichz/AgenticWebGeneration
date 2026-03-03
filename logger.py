from datetime import datetime


class Logger:
    def __init__(self, filepath: str = "communications.log"):
        self.filepath = filepath
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"Communication Log — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n\n")

    def _write(self, text: str) -> None:
        with open(self.filepath, "a", encoding="utf-8") as f:
            f.write(text + "\n")

    def section(self, title: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._write(f"\n{'='*60}\n[{ts}] {title}\n{'='*60}")

    def message(self, sender: str, recipient: str, content: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._write(f"[{ts}] {sender} → {recipient}")
        self._write(content)
        self._write("-" * 60)

    def user_input(self, content: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._write(f"[{ts}] CLIENT → BOSS")
        self._write(content)
        self._write("-" * 60)


# Module-level singleton — imported everywhere
logger = Logger()
