"""Repo-relative CLI; no dependency on the shell's current directory."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/rideguard-simulator'))
from rideguard_sim.ml.cli import main

if __name__ == '__main__':
    main(ROOT)
