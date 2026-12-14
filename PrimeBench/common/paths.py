from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PRIMEBENCH_DIR = ROOT / "PrimeBench"
PRIME_DIR = ROOT / "prime"
SPINES_DIR = PRIME_DIR / "spines"
KEYS_DIR = ROOT / "keys"
ASTER_DIR = PRIMEBENCH_DIR / "aster"
TESTING_DIR = PRIMEBENCH_DIR / "testing"
RESULTS_DIR = TESTING_DIR / "results"
PROGRESS_DIR = TESTING_DIR / "progress"