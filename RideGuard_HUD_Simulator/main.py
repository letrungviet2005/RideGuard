#!/usr/bin/env python3
"""Root entry point so users can run `python main.py` from RideGuard_HUD_Simulator/.

If the active Python interpreter does not have `pyserial` installed, automatically
delegates to a local virtual environment (`.venv` or `../firmware/.venv`) if present.
"""
import importlib.util
import os
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DESKTOP_DIR = os.path.join(ROOT_DIR, "desktop")


def _find_venv_python_with_pyserial() -> str | None:
    candidates = [
        os.path.join(ROOT_DIR, ".venv", "Scripts", "python.exe"),
        os.path.join(ROOT_DIR, ".venv", "bin", "python"),
        os.path.join(os.path.dirname(ROOT_DIR), "firmware", ".venv", "Scripts", "python.exe"),
    ]
    current = os.path.normcase(os.path.abspath(sys.executable))
    for py in candidates:
        if os.path.isfile(py) and os.path.normcase(os.path.abspath(py)) != current:
            return py
    return None


if __name__ == "__main__":
    if importlib.util.find_spec("serial") is None and os.environ.get("RG_HUD_SIM_NO_REEXEC") != "1":
        venv_py = _find_venv_python_with_pyserial()
        if venv_py:
            env = os.environ.copy()
            env["RG_HUD_SIM_NO_REEXEC"] = "1"
            raise SystemExit(subprocess.call([venv_py, os.path.join(DESKTOP_DIR, "main.py"), *sys.argv[1:]], env=env))

    if DESKTOP_DIR not in sys.path:
        sys.path.insert(0, DESKTOP_DIR)
    from main import main  # noqa: E402

    main()
