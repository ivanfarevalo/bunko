"""The sample document, written for browser tests and screenshots: python3 tests/doc_showcase.py OUT.html [THEME]"""

import pathlib
import subprocess
import sys

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]).resolve()
    theme = sys.argv[2] if len(sys.argv) > 2 else "house"
    subprocess.run(
        [sys.executable, "-m", "bunko", "doc", "sample", "-o", str(out), "--theme", theme],
        check=True,
        cwd=pathlib.Path(__file__).resolve().parent.parent,
        stdout=subprocess.DEVNULL,
    )
    print(out)
