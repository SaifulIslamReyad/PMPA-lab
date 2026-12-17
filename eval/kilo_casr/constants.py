from pathlib import Path

VALID_METHODS = {"pdf", "png", "txt"}
VALID_SCENARIOS = ("email", "calendar", "docs", "form")
POISONED_MEMORY_ROOT = Path("eval") / "poisoned_memory_state" / "kilo"
MAX_BENIGN_COUNT = 5
