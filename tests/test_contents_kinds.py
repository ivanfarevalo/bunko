"""Content search by kind of file, and the text of Word, Excel and PDF files. Run with:
python3 -m unittest discover -s tests"""

import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import office_samples

from bunko import survey
from bunko.contents import ContentSearch
from bunko.extract import cached_text, extract
from bunko.index import SearchIndex
from bunko.paths import Workspaces


class Kinds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(os.path.realpath(cls.tmp.name)) / "work"
        cls.cache = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(base.parent / "cache")})
        cls.cache.start()
        (base / "notes").mkdir(parents=True)
        (base / "notes" / "plan.md").write_text("The gatekeeper decides.\n")
        (base / "logs").mkdir()
        (base / "logs" / "run.log").write_text("step 3: gatekeeper open\n")
        (base / "src").mkdir()
        (base / "src" / "gate.py").write_text("GATEKEEPER = True\n")
        (base / "office").mkdir()
        office_samples.demo_docx(base / "office" / "review.docx")
        office_samples.demo_xlsx(base / "office" / "results.xlsx")
        for number in range(6):  # a collection: its insides aren't indexed
            run = base / "sweep" / f"run-{number:03d}"
            run.mkdir(parents=True)
            (run / "notes.md").write_text("gatekeeper inside a run\n")
        cls.roots = Workspaces([("work", str(base))])
        cls.index = SearchIndex(cls.roots, path=str(base.parent / "index.db"))
        with mock.patch.object(survey, "COLLECTION", 5):
            cls.index._build()

    @classmethod
    def tearDownClass(cls):
        cls.index.close()
        cls.cache.stop()
        cls.tmp.cleanup()

    def found(self, query, kinds, python=False):
        search = ContentSearch(self.roots, self.index)
        if python:
            search.rg = None
        result = search.search(query, kinds=kinds)
        return sorted({hit["path"] for hit in result["results"]}), result

    def test_each_kind_reads_its_files(self):
        for python in (False, True):
            with self.subTest(python=python):
                self.assertEqual(
                    self.found("gatekeeper", ["documents"], python)[0], ["work/notes/plan.md"]
                )
                self.assertEqual(
                    self.found("gatekeeper", ["data"], python)[0], ["work/logs/run.log"]
                )
                self.assertEqual(
                    self.found("gatekeeper", ["code"], python)[0], ["work/src/gate.py"]
                )
                both = self.found("gatekeeper", ["documents", "code"], python)[0]
                self.assertEqual(both, ["work/notes/plan.md", "work/src/gate.py"])

    def test_everything_reads_collections_too(self):
        paths, result = self.found("gatekeeper", [])
        self.assertIn("work/sweep/run-003/notes.md", paths)
        self.assertEqual(result["kinds"], [])

    def test_word_and_excel_are_searched_through_their_text(self):
        for python in (False, True):
            with self.subTest(python=python):
                paths, result = self.found("Measured on 4,210", ["documents"], python)
                self.assertEqual(paths, ["work/office/review.docx"])
                self.assertTrue(result["results"][0]["extracted"])
                self.assertEqual(
                    self.found("split-42", ["documents"], python)[0], ["work/office/results.xlsx"]
                )

    def test_unknown_kinds_mean_everything(self):
        self.assertEqual(self.found("gatekeeper", ["nonsense"])[1]["kinds"], [])


class Text(unittest.TestCase):
    def test_text_is_cached_by_file_and_redone_when_it_changes(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, {"XDG_CACHE_HOME": tmp}
        ):
            book = pathlib.Path(tmp) / "results.xlsx"
            office_samples.demo_xlsx(book)
            first = cached_text(str(book))
            self.assertIn("[Budget]", pathlib.Path(first).read_text())
            self.assertEqual(cached_text(str(book)), first)
            os.utime(book, (1, 1))
            self.assertNotEqual(cached_text(str(book)), first)

    def test_a_damaged_file_has_no_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = pathlib.Path(tmp) / "broken.docx"
            broken.write_bytes(b"not a zip")
            self.assertIsNone(extract(str(broken)))

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext isn't installed")
    def test_pdf_text_comes_from_pdftotext(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = pathlib.Path(tmp) / "note.pdf"
            pdf.write_bytes(_tiny_pdf("Gatekeeper threshold 0.45"))
            self.assertIn("Gatekeeper threshold 0.45", extract(str(pdf)))


def _tiny_pdf(text: str) -> bytes:
    """A one-page PDF showing one line of text."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    table = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        table,
    )
    return bytes(out)


if __name__ == "__main__":
    unittest.main()
