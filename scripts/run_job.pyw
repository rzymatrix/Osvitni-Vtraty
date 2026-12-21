"""Run one flask command without a window and append its output to instance/logs/<command>.log.

    .venv\\Scripts\\pythonw.exe scripts\\run_job.pyw collect-alerts

For Windows Task Scheduler. In a console window, one stray click selects text and freezes the
program until Esc is pressed; without a window that cannot happen. Exits with the command's own
code, so "Last Run Result" in Task Scheduler still shows failures.
"""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "instance" / "logs"
MAX_LOG_BYTES = 1_000_000


def main(args: list[str]) -> int:
    if not args:
        return 2
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / f"{args[0]}.log"
    if log.exists() and log.stat().st_size > MAX_LOG_BYTES:
        log.replace(log.with_suffix(".old.log"))  # keep one older file
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    with log.open("a", encoding="utf-8") as out:
        out.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} {' '.join(args)}\n")
        out.flush()
        code = subprocess.run(
            [str(Path(sys.executable).with_name("python.exe")), "-m", "flask"]
            + ["--app", "osvitni", *args],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).returncode
        out.write(f"=== {datetime.now():%Y-%m-%d %H:%M:%S} finished, exit code {code}\n")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
