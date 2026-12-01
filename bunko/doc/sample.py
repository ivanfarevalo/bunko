"""A sample document that shows every building block of the built-in themes, in any style.

`bunko doc sample` writes it, so people can see what documents look like, and style authors can preview a style.
"""

from __future__ import annotations

import os
import struct
import zlib


def png(width: int, height: int) -> bytes:
    """A small gradient PNG, so the image figure has something to show."""
    rows = b"".join(
        b"\x00"
        + bytes(
            v for x in range(width) for v in (40 + 180 * x // width, 110, 200 - 150 * y // height)
        )
        for y in range(height)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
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

IMAGE = "data/sample/frame.png"  # relative to the document


def spec() -> dict:
    """The sample, as a render spec. Its numbers are made up; each section says how to ask for that block."""
    rows = "".join(
        f'<tr><td>{name}</td><td class="num">{precision}</td><td class="num">{recall}</td>'
        f'<td class="num">{clips:,}</td></tr>'
        for name, precision, recall, clips in [
            ("indoor", 0.912, 0.874, 4210),
            ("outdoor", 0.887, 0.851, 12050),
            ("night", 0.801, 0.912, 980),
        ]
    )
    return {
        "title": "What a document can look like",
        "kicker": "bunko · sample",
        "summary": "A sample results page with made-up numbers, showing each building block. "
        "Ask for any of them in words; the agent picks the block.",
        "meta": {"kind": "results", "workspace": "sample", "status": "draft"},
        "provenance": {
            "Made by": "bunko doc sample",
            "Numbers": "made up, for show",
        },
        "sections": [
            {
                "title": "Callouts",
                "body": '<div class="takeaway"><b>Remember</b>Lead with the answer: precision is up 3 points; '
                "recall held.</div>"
                '<div class="note"><b>Note</b>Context the reader needs: night clips are a tenth of the data.</div>'
                '<div class="warn"><b>Careful</b>A caveat: outdoor labels were relabelled mid-run.</div>'
                '<div class="good"><b>Good news</b>No regressions on indoor.</div>'
                '<div class="bad"><b>Problem</b>Two cameras dropped out.</div>'
                '<p class="muted">Ask: "call out the caveats", "lead with the answer".</p>',
            },
            {
                "title": "Tables and charts",
                "body": '<div class="scroll"><table class="data"><thead><tr><th>Split</th><th>Precision</th>'
                f"<th>Recall</th><th>Clips</th></tr></thead><tbody>{rows}</tbody></table></div>"
                '<p class="muted">Click a column heading to sort.</p>'
                f"<figure>{CHART}<figcaption>Recall by week: the new model pulls ahead from W46. Every "
                "figure gets a one-line takeaway.</figcaption></figure>"
                '<p class="muted">Ask: "a table of the scores by split", "plot recall by week".</p>',
            },
            {
                "title": "Figures that expand",
                "body": f'<figure><img src="{IMAGE}" alt="A sample frame"><figcaption>Hover a figure: '
                "expand it into a large overlay (drag its sides for the width), or open it in its own tab. "
                "Images, video, charts, and embedded players all get this.</figcaption></figure>",
            },
            {
                "title": "Code and how to rerun",
                "body": "<pre><code>python3 src/eval.py --split night \\\n  --threshold 0.45</code></pre>"
                '<div class="analogy"><b>Analogy</b>Explainers can teach with comparisons: like sorting mail '
                "by hand, then by machine.</div>"
                '<p class="muted">The "How this was made" panel at the end records sources and commands. '
                "The switch by the date toggles light and dark; Print saves a clean PDF.</p>",
            },
        ],
    }


def write_image(document: str) -> None:
    path = os.path.join(os.path.dirname(os.path.abspath(document)), IMAGE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as out:
        out.write(png(320, 180))
