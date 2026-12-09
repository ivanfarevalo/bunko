"""The name-search index. Run with: python3 -m unittest discover -s tests"""

import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from bunko import index as index_module
from bunko import survey as survey_module
from bunko.index import SearchIndex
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
        found = SearchIndex(
            self.roots, path=str(self.base.parent / f"{self.base.name}.db"), **options
        )
        self.addCleanup(found.close)
        with mock.patch.object(survey_module, "CROWDED", 10):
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

    def test_a_collection_of_similar_folders_lists_them_but_not_their_insides(self):
        sweep = self.base / "sweep"
        for number in range(8):  # 8 runs of the same shape, under a threshold of 5
            run = sweep / f"2026{number:04d}-tune-{number:06x}ab"
            (run / "out").mkdir(parents=True)
            (run / "config.json").write_text("{}")
            (run / f"run_{number}.log").write_text("")
        with mock.patch.object(survey_module, "COLLECTION", 5):
            found = self.built()
        self.assertEqual(len(found.search("-tune-")), 8)
        self.assertEqual(found.search("config.json"), [])
        with found._connect() as db:
            kind, shape = db.execute(
                "SELECT kind, shape FROM folders WHERE path = 'work/sweep/'"
            ).fetchone()
        self.assertEqual((kind, shape), ("collection", "config.json, out/, run_#.log"))

    def test_folders_that_differ_are_walked(self):
        for name in ("alpha", "beta", "gamma", "delta", "epsilon", "zeta"):
            (self.base / "projects" / name).mkdir(parents=True)
            (self.base / "projects" / name / f"{name}-notes.md").write_text("x")
        with mock.patch.object(survey_module, "COLLECTION", 5):
            found = self.built()
        self.assertEqual(found.search("gamma-notes"), ["work/projects/gamma/gamma-notes.md"])

    def test_shallow_paths_come_first_so_the_budget_drops_the_deepest(self):
        (self.base / "a" / "b" / "c").mkdir(parents=True)
        (self.base / "a" / "b" / "c" / "deep.md").write_text("x")
        (self.base / "top.md").write_text("x")
        with mock.patch.object(index_module, "MAX_PATHS", 12):
            found = self.built()
        self.assertTrue(found.truncated)
        self.assertEqual(found.search("top.md"), ["work/top.md"])
        self.assertEqual(found.search("deep.md"), [])

    def test_the_index_is_a_file_swapped_on_rebuild_and_deleted_on_close(self):
        found = self.built()
        self.assertTrue(os.path.getsize(found.path) > 0)
        self.assertEqual(found.status()["indexed"], found.count)
        (self.base / "notes" / "later.md").write_text("x")
        with mock.patch.object(survey_module, "CROWDED", 10):
            found._build()
        self.assertEqual(found.search("later"), ["work/notes/later.md"])
        self.assertFalse(os.path.exists(found.path + ".new"))
        found.close()
        self.assertFalse(os.path.exists(found.path))

    def test_odd_characters_are_matched_literally(self):
        (self.base / "notes" / "100%_done.md").write_text("x")
        found = self.built()
        self.assertEqual(found.search("100%_"), ["work/notes/100%_done.md"])
        self.assertEqual(found.search("1%0"), [])

    def test_the_backstop_caps_the_index(self):
        with mock.patch.object(index_module, "MAX_PATHS", 5):
            found = self.built()
        self.assertTrue(found.truncated)
        self.assertEqual(found.count, 5)

    def test_without_an_index_a_search_reads_the_disk(self):
        found = SearchIndex(self.roots, enabled=False)
        self.assertFalse(found.enabled)
        self.assertEqual(found.search("gate plan"), ["work/notes/Gate Plan.md"])
        self.assertEqual(found.status()["index"], False)
        self.assertIn("work/notes/Gate Plan.md", list(found.files()))

    def test_launch_options(self):
        from bunko.cli import parse_args

        self.assertFalse(parse_args(["."]).no_index)
        self.assertTrue(parse_args([".", "--no-index"]).no_index)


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
