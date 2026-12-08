"""The name-search index. Run with: python3 -m unittest discover -s tests"""

import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from bunko import index as index_module
from bunko.index import SearchIndex, parse_size
from bunko.paths import Workspaces


class NameIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(os.path.realpath(self.tmp.name))
        self.base = base
        (base / "notes").mkdir()
        (base / "notes" / "Gate Plan.md").write_text("plan")
        (base / "notes" / "ünïcode.md").write_text("u")
        (base / "runs").mkdir()
        for number in range(30):  # a crowded folder: 30 runs of outputs, with the limit at 10 below
            run = base / "runs" / f"run-{number:03d}"
            run.mkdir()
            (run / "evaluation.json").write_text("{}")
        (base / "frames").mkdir()
        for number in range(30):
            (base / "frames" / f"{number:05d}.jpg").write_bytes(b"")
        self.roots = Workspaces([("work", str(base))])

    def tearDown(self):
        self.tmp.cleanup()

    def built(self, **options):
        found = SearchIndex(self.roots, **options)
        with mock.patch.object(index_module, "CROWDED", 10):
            found._build()
        return found

    def test_names_match_every_word_case_blind_best_names_first(self):
        found = self.built()
        self.assertEqual(found.search("gate plan")[0], "work/notes/Gate Plan.md")
        self.assertEqual(found.search("ÜNÏCODE"), ["work/notes/ünïcode.md"])
        self.assertEqual(found.search("plan", within="other"), [])
        self.assertEqual(found.search("notes")[0], "work/notes/")

    def test_a_crowded_folder_lists_its_subfolders_but_not_their_files_or_its_own(self):
        found = self.built()
        self.assertIn("work/runs/run-007/", found.search("run-007"))
        self.assertEqual(found.search("evaluation.json"), [])
        self.assertEqual(found.search("00012.jpg"), [])
        self.assertEqual(found.search("frames"), ["work/frames/"])
        self.assertFalse(found.truncated)

    def test_the_memory_budget_caps_the_index(self):
        with mock.patch.object(index_module, "BLOCK_CHARS", 64):
            found = self.built(memory=1)
        self.assertTrue(found.truncated)
        self.assertLess(found.count, 10)
        self.assertEqual(found.status()["index"], True)

    def test_without_an_index_a_search_reads_the_disk(self):
        found = SearchIndex(self.roots, memory=0)
        self.assertFalse(found.enabled)
        self.assertEqual(found.search("gate plan"), ["work/notes/Gate Plan.md"])
        self.assertEqual(found.status()["index"], False)
        self.assertIn("work/notes/Gate Plan.md", list(found.files()))

    def test_sizes(self):
        self.assertEqual(parse_size("256M"), 256 * 2**20)
        self.assertEqual(parse_size("1g"), 2**30)
        self.assertEqual(parse_size("512MB"), 512 * 2**20)
        self.assertEqual(parse_size("64"), 64 * 2**20)
        self.assertEqual(parse_size("0"), 0)
        with self.assertRaises(ValueError):
            parse_size("lots")

    def test_launch_options(self):
        from bunko.cli import index_memory, parse_args

        self.assertEqual(index_memory(parse_args(["."])), index_module.DEFAULT_MEMORY)
        self.assertEqual(index_memory(parse_args([".", "--index-memory", "1G"])), 2**30)
        self.assertEqual(index_memory(parse_args([".", "--no-index"])), 0)
        self.assertEqual(index_memory(parse_args([".", "--index-memory", "0"])), 0)


class EachFileOnce(unittest.TestCase):
    def test_library_folders_inside_a_served_folder_are_searched_through_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(os.path.realpath(tmp))
            (base / "work" / "repo").mkdir(parents=True)
            (base / "data").mkdir()
            (base / "work" / "data").symlink_to(base / "data")
            (base / "library").mkdir()
            from bunko.paths import Root

            catalog = mock.Mock(
                roots={
                    "_projects/repo/worktrees/main": Root(str(base / "work" / "repo")),
                    "_workspaces/team/folders/data": Root(str(base / "work" / "data")),
                    "_projects/repo/documents": Root(str(base / "library")),
                },
                searchable={
                    "_projects/repo/worktrees/main",
                    "_workspaces/team/folders/data",
                    "_projects/repo/documents",
                },
            )
            roots = Workspaces([("work", str(base / "work"))], catalog=catalog)
            self.assertEqual(
                [name for name, _root in roots.searchable()], ["work", "_projects/repo/documents"]
            )


if __name__ == "__main__":
    unittest.main()
