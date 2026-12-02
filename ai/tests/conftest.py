from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/rideguard-simulator'))
sys.path.insert(0,str(ROOT/'ai/src'))
