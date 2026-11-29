"""A report that uses every building block of the house theme, for browser tests and screenshots.

python3 tests/report_showcase.py OUT.html [THEME]
"""

import json
import pathlib
import struct
import subprocess
import sys
import zlib


def png(width, height):
    """A small gradient PNG, so image figures have something to show."""
    rows = b"".join(
        b"\x00"
        + bytes(
            v for x in range(width) for v in (40 + 180 * x // width, 110, 200 - 150 * y // height)
        )
        for y in range(height)
    )

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


CHART = """<svg class="chart" viewBox="0 0 480 200" role="img" aria-label="Recall by week">
<line class="grid" x1="40" y1="170" x2="460" y2="170"/><line class="grid" x1="40" y1="90" x2="460" y2="90"/>
<polyline class="s-m" points="40,150 140,120 240,110 340,80 460,60"/>
<polyline class="s-v" points="40,160 140,150 240,130 340,125 460,100"/>
<text class="axis" x="40" y="190">W44</text><text class="axis" x="460" y="190">W48</text></svg>"""


def spec():
    table_rows = "".join(
        f'<tr><td>{name}</td><td class="num">{precision}</td><td class="num">{recall}</td><td class="num">{clips:,}</td></tr>'
        for name, precision, recall, clips in [
            ("indoor", 0.912, 0.874, 4210),
            ("outdoor", 0.887, 0.851, 12050),
            ("night", 0.801, 0.912, 980),
        ]
    )
    return {
        "title": "Showcase: every building block",
        "kicker": "bunko · results",
        "summary": "Precision rose on every split; night recall is the open question.",
        "meta": {
            "kind": "results",
            "workspace": "showcase",
            "status": "draft",
            "created": "2026-11-20",
            "updated": "2026-11-28",
        },
        "provenance": {
            "Inputs": ["results/scores.csv"],
            "Rebuild with": "python3 report/build/showcase.py",
        },
        "sections": [
            {
                "title": "Answer",
                "body": '<div class="takeaway"><b>Remember</b>Precision is up 3 points; recall held.</div>'
                '<div class="note"><b>Note</b>Night clips are a tenth of the data.</div>'
                '<div class="warn"><b>Careful</b>Outdoor labels were relabelled mid-run.</div>'
                '<div class="good"><b>Good news</b>No regressions on indoor.</div>'
                '<div class="bad"><b>Problem</b>Two cameras dropped out.</div>',
            },
            {
                "title": "Results",
                "body": '<div class="scroll"><table class="data"><thead><tr><th>Split</th><th>Precision</th>'
                f"<th>Recall</th><th>Clips</th></tr></thead><tbody>{table_rows}</tbody></table></div>"
                f"<figure>{CHART}<figcaption>Recall by week: the new model (blue) pulls ahead from W46.</figcaption></figure>"
                '<figure><img src="data/showcase/gradient.png" alt="A sample frame"><figcaption>A sample frame.</figcaption></figure>',
            },
            {
                "title": "How to reproduce",
                "body": "<pre><code>python3 src/eval.py --split night\n  --threshold 0.45</code></pre>"
                '<div class="analogy"><b>Analogy</b>Like sorting mail by hand, then by machine.</div>',
            },
        ],
    }


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]).resolve()
    theme = sys.argv[2] if len(sys.argv) > 2 else "house"
    (out.parent / "data" / "showcase").mkdir(parents=True, exist_ok=True)
    (out.parent / "data" / "showcase" / "gradient.png").write_bytes(png(320, 180))
    subprocess.run(
        [sys.executable, "-m", "bunko", "report", "render", "-o", str(out), "--theme", theme],
        input=json.dumps(spec()),
        text=True,
        check=True,
        cwd=pathlib.Path(__file__).resolve().parent.parent,
        stdout=subprocess.DEVNULL,
    )
    print(out)
