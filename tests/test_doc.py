"""bunko doc: settings, themes, workspaces, rendering, checks, and the skill.

Run with: python3 -m unittest discover -s tests
"""

import io
import json
import os
import pathlib
import py_compile
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from bunko import skills
from bunko.doc import check, config, themes, workspace
from bunko.doc.cli import main as doc_main


class Case(unittest.TestCase):
    """A temporary home: config, runtime folder, and a working folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(os.path.realpath(self.tmp.name))
        env = {
            "XDG_CONFIG_HOME": str(self.dir / "config"),
            "XDG_RUNTIME_DIR": str(self.dir / "run"),
            "HOME": str(self.dir / "home"),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.dir / "home").mkdir()
        self.work = self.dir / "work"
        self.work.mkdir()
        cwd = os.getcwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, cwd)
        self.root = self.dir / "reports"

    def tearDown(self):
        self.tmp.cleanup()

    def run_doc(self, *argv, ok=True):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with redirect_stdout(out), redirect_stderr(err):
            try:
                doc_main(list(argv))
            except SystemExit as exit:
                code = exit.code if isinstance(exit.code, int) else 1
                if not isinstance(exit.code, int):
                    err.write(str(exit.code))
        if ok:
            self.assertEqual(code, 0, err.getvalue())
        text = out.getvalue()
        return (json.loads(text) if text.strip() else None), code, err.getvalue()

    def init(self, *extra):
        """Set up the way an older setup reads: an experiments folder, with the simple layout unless given."""
        if "--experiment-layout" not in extra:
            extra = ("--experiment-layout", "simple", *extra)
        return self.run_doc("init", "--experiments", str(self.root), *extra)[0]


class Settings(Case):
    def test_defaults_before_setup(self):
        settings = config.Settings()
        self.assertFalse(settings.configured)
        self.assertIsNone(settings.experiments)  # until set up
        self.assertEqual(
            (settings.data["layout"], settings.data["experiment_layout"]), ("bunko", "experiment")
        )
        self.assertEqual(
            sorted(settings.data["kinds"]),
            ["explainer", "proposal", "results", "review", "status", "write-up"],
        )
        self.assertEqual(
            sorted(settings.data["layouts"]), ["bunko", "experiment", "project", "simple"]
        )

    def test_init_writes_every_setting(self):
        out = self.init()
        saved = json.loads(pathlib.Path(out["saved"]).read_text())
        self.assertEqual(
            saved,
            {
                "experiments": str(self.root),
                "experiment_layout": "simple",
                "style": "house",
                "theme": "house",
                "fonts": "web",
            },
        )
        self.assertNotIn("guidelines", saved)  # built in, so improvements reach existing users
        self.assertEqual(os.stat(out["saved"]).st_mode & 0o777, 0o600)
        self.assertTrue(config.Settings().configured)

    def test_choosing_the_defaults_counts_as_set_up(self):
        self.assertFalse(config.Settings().configured)
        _, _, err = self.run_doc("init", ok=False)  # the look is a question, never assumed
        self.assertIn("--defaults", err)
        self.assertFalse(config.Settings().configured)
        self.run_doc("init", "--defaults")
        self.assertTrue(config.Settings().configured)

    def test_project_overrides_user_and_can_remove_a_kind(self):
        self.init()
        project = self.work / ".bunko"
        project.mkdir()
        (project / "doc.json").write_text(
            json.dumps({"experiments": "out", "kinds": {"explainer": None}})
        )
        (self.work / "deep").mkdir()
        settings = config.Settings(str(self.work / "deep"))
        self.assertEqual(
            settings.experiments, str(self.work / "out")
        )  # relative to the folder that set it, not the cwd
        self.assertNotIn("explainer", settings.data["kinds"])
        self.assertIn("results", settings.data["kinds"])

    def test_project_settings_live_in_the_library(self):
        import subprocess

        subprocess.run(["git", "init", "-q", str(self.work)], check=True)
        os.chdir(self.work)
        out, _, _ = self.run_doc("config", "set", "layout", "experiment", "--project")
        self.assertEqual(
            out["saved"], str(self.dir / "home" / "Bunko" / "projects" / "work" / "bunko.json")
        )
        mask = os.umask(0)
        os.umask(mask)
        self.assertEqual(os.stat(out["saved"]).st_mode & 0o777, 0o666 & ~mask)  # an ordinary file
        self.assertFalse((self.work / ".bunko").exists())

    def test_bad_values_are_refused(self):
        _, code, err = self.run_doc("config", "set", "layout", "nope", ok=False)
        self.assertEqual(code, 1)
        self.assertIn("No layout named 'nope'", err)
        _, code, err = self.run_doc("config", "set", "theme", "nope", ok=False)
        self.assertIn("No theme named 'nope'", err)


class OldSettingsFile(Case):
    def test_report_json_is_read_then_moved_to_doc_json_on_the_next_change(self):
        old = self.dir / "config" / "bunko" / "report.json"
        old.parent.mkdir(parents=True)
        old.write_text(json.dumps({"root": str(self.root), "layout": "experiment"}))
        self.assertEqual(config.Settings().data["experiment_layout"], "experiment")
        saved, _, _ = self.run_doc("config", "set", "theme", "brief")
        new = self.dir / "config" / "bunko" / "doc.json"
        self.assertEqual(saved["saved"], str(new))
        self.assertFalse(old.exists())
        self.assertEqual(
            json.loads(new.read_text()),
            {"experiments": str(self.root), "experiment_layout": "experiment", "theme": "brief"},
        )  # root and layout, in today's names
        self.assertEqual(os.stat(new).st_mode & 0o777, 0o600)

    def test_the_old_command_name_still_works(self):
        from bunko import cli

        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["report", "config", "show"])
        self.assertIn('"settings"', out.getvalue())


class Scopes(Case):
    """Folder scopes: every .bunko/doc.json above a document applies, and the closest one wins."""

    def setUp(self):
        super().setUp()
        self.company = self.dir / "company"
        self.experiments = self.company / "experiments"
        self.experiments.mkdir(parents=True)
        self.init()
        self.run_doc("config", "set", "root", str(self.experiments))

    def test_the_closest_scope_wins_whole(self):
        self.run_doc("config", "set", "guidelines", "Company rules", "--scope", str(self.company))
        self.run_doc(
            "kind",
            "add",
            "clips",
            "--description",
            "Clip walkthrough",
            "--scope",
            str(self.company),
        )
        one = self.experiments / "one"
        one.mkdir()
        self.run_doc("config", "set", "guidelines", "Only for one", "--scope", str(one))
        here = config.Settings(str(one / "report"))
        self.assertEqual(here.data["guidelines"], "Only for one")  # replaces, never adds up
        self.assertIn("clips", here.data["kinds"])  # kinds from further out still apply
        self.assertEqual(here.sources["guidelines"], str(one / ".bunko" / "doc.json"))
        self.assertEqual(here.sources["kinds.clips"], str(self.company / ".bunko" / "doc.json"))
        self.assertEqual(here.sources["experiments"], config.user_path())
        self.assertEqual(here.sources["kinds.results"], "built-in")
        other = config.Settings(str(self.experiments / "two"))
        self.assertEqual(other.data["guidelines"], "Company rules")

    def test_a_scope_above_the_root_applies_wherever_the_agent_started(self):
        self.run_doc("config", "set", "theme", "brief", "--scope", str(self.company))
        result, _, _ = self.run_doc(
            "new", "explainer", "Gates", "--experiment", "gates"
        )  # cwd is elsewhere
        self.assertEqual(result["theme"], "brief")
        self.assertIn('content="brief"', pathlib.Path(result["document"]).read_text())

    def test_scope_choices(self):
        saved, _, _ = self.run_doc("config", "set", "layout", "project", "--scope", "user")
        self.assertEqual(saved["saved"], config.user_path())
        _, _, err = self.run_doc(
            "config", "set", "layout", "project", "--scope", "/no/such", ok=False
        )
        self.assertIn("No folder", err)
        _, code, _ = self.run_doc(
            "config", "set", "layout", "project", "--scope", "user", "--project", ok=False
        )
        self.assertEqual(code, 2)  # one or the other

    def test_themes_live_in_a_scope_and_are_checked_there(self):
        made, _, _ = self.run_doc(
            "theme", "new", "company", "--from", "brief", "--scope", str(self.company)
        )
        self.assertEqual(made["created"], str(self.company / ".bunko" / "themes" / "company"))
        self.run_doc(
            "theme", "use", "company", "--scope", str(self.company)
        )  # from a cwd that can't see it
        _, _, err = self.run_doc("theme", "use", "company", ok=False)
        self.assertIn("No theme named 'company'", err)  # not at the user scope
        result, _, _ = self.run_doc("new", "explainer", "Gates", "--experiment", "gates")
        self.assertEqual(result["theme"], "company")

    def test_show_says_where_each_setting_comes_from(self):
        self.run_doc("config", "set", "theme", "brief", "--scope", str(self.company))
        shown, _, _ = self.run_doc("config", "show", "--at", str(self.experiments))
        self.assertEqual(
            shown["scopes"], [config.user_path(), str(self.company / ".bunko" / "doc.json")]
        )
        self.assertEqual(shown["from"]["theme"], str(self.company / ".bunko" / "doc.json"))
        self.assertEqual(shown["from"]["experiments"], config.user_path())

    def test_the_real_path_behind_a_symlinked_root_gets_the_same_settings(self):
        drive = self.dir / "drive"
        (drive / "exp1").mkdir(parents=True)
        self.experiments.rmdir()
        self.experiments.symlink_to(drive)
        self.run_doc("config", "set", "theme", "brief", "--scope", str(self.company))
        for path in (self.experiments / "exp1", drive / "exp1", drive / "exp1" / "not yet made"):
            self.assertEqual(config.Settings(str(path)).data["theme"], "brief", path)
        self.assertEqual(
            config.Settings(str(self.dir)).data["theme"], "house"
        )  # outside: unchanged

    def test_a_builder_run_by_its_real_path_keeps_the_folder_settings(self):
        drive = self.dir / "drive"
        drive.mkdir()
        self.experiments.rmdir()
        self.experiments.symlink_to(drive)
        self.run_doc("config", "set", "theme", "brief", "--scope", str(self.company))
        result, _, _ = self.run_doc("new", "results", "Speed", "--experiment", "gates")
        real_builder = os.path.realpath(result["builder"])
        self.assertTrue(real_builder.startswith(str(drive)))
        shim = self.dir / "bin" / "bunko"  # the builder calls bunko from PATH
        shim.parent.mkdir()
        repo = pathlib.Path(__file__).resolve().parent.parent
        shim.write_text(f'#!/bin/sh\nPYTHONPATH="{repo}" exec "{sys.executable}" -m bunko "$@"\n')
        shim.chmod(0o755)
        env = dict(os.environ, PATH=f"{shim.parent}{os.pathsep}{os.environ['PATH']}")
        import subprocess

        subprocess.run([sys.executable, real_builder], env=env, check=True, capture_output=True)
        page = pathlib.Path(result["document"]).read_text()
        self.assertIn('content="brief"', page)
        self.assertIn("python3 build/speed.py", page)  # relative, whichever path ran it

    def test_a_workspace_reached_through_a_symlinked_root_keeps_its_scopes(self):
        drive = self.dir / "drive"
        (drive / "exp1").mkdir(parents=True)
        self.experiments.rmdir()
        self.experiments.symlink_to(drive)
        self.run_doc("config", "set", "theme", "brief", "--scope", str(self.company))
        os.chdir(drive / "exp1")  # the real path, as a shell might report it
        result, _, _ = self.run_doc("new", "explainer", "Gates")
        self.assertEqual(result["folder"], str(self.experiments / "exp1"))
        self.assertEqual(result["theme"], "brief")


class Kinds(Case):
    def test_add_edit_remove(self):
        self.init()
        added, _, _ = self.run_doc(
            "kind",
            "add",
            "weekly",
            "--description",
            "Weekly status",
            "--sections",
            "Done, Next",
            "--place",
            "notes",
        )
        self.assertEqual(added["kind"]["weekly"]["sections"], ["Done", "Next"])
        self.assertFalse(added["kind"]["weekly"]["builder"])
        edited, _, _ = self.run_doc(
            "kind",
            "edit",
            "weekly",
            "--builder",
            "--guidelines",
            "One page",
            "--audience",
            "my manager",
        )
        self.assertTrue(edited["kind"]["weekly"]["builder"])
        self.assertEqual(edited["kind"]["weekly"]["description"], "Weekly status")
        self.assertEqual(edited["kind"]["weekly"]["audience"], "my manager")
        edited, _, _ = self.run_doc("kind", "edit", "weekly", "--guidelines", "Two pages")
        self.assertTrue(edited["kind"]["weekly"]["builder"])  # untouched when the flag is absent
        _, _code, err = self.run_doc("kind", "add", "weekly", "--description", "x", ok=False)
        self.assertIn("exists", err)
        self.run_doc("kind", "remove", "results")
        self.assertNotIn("results", config.Settings().data["kinds"])

    def test_presets(self):
        self.init()
        presets, _, _ = self.run_doc("kind", "presets")
        self.assertEqual(sorted(presets), ["comparison", "postmortem", "runbook"])
        added, _, _ = self.run_doc(
            "kind", "add", "oncall", "--preset", "runbook", "--audience", "the on-call engineer"
        )
        self.assertEqual(added["kind"]["oncall"]["sections"][0], "When to use this")
        self.assertEqual(added["kind"]["oncall"]["audience"], "the on-call engineer")
        _, _code, err = self.run_doc("kind", "add", "x", "--preset", "nope", ok=False)
        self.assertIn("No preset named", err)

    def test_add_needs_a_description(self):
        _, _code, err = self.run_doc("kind", "add", "thing", ok=False)
        self.assertIn("--description", err)


class ProjectsAndExperiments(Case):
    """A repository is a project with its folder in the library; experiments and workspaces sit alongside."""

    def setUp(self):
        super().setUp()
        self.repo = self.dir / "app"
        (self.repo / "src" / "deep").mkdir(parents=True)
        self.library = self.dir / "home" / "Bunko"

    def git(self, *args, cwd=None):
        import subprocess

        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=cwd or self.repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, repo=None):
        repo = repo or self.repo
        self.git("init", "-q", cwd=repo)
        (repo / "README.md").write_text("# App")
        self.git("add", "README.md", cwd=repo)
        self.git("commit", "-qm", "start", cwd=repo)

    def test_a_repository_is_a_project_in_the_library(self):
        self.commit()
        os.chdir(self.repo / "src" / "deep")  # a session started deep inside
        made, _, _ = self.run_doc("new", "explainer", "How it works")
        project = self.library / "projects" / "app"
        home = project / "folders"  # what the sidebar shows; its settings stay above
        self.assertEqual(
            (made["in"], made["folder"], made["layout"]), ("project", str(home), "bunko")
        )
        self.assertEqual(made["document"], str(home / "docs" / "how-it-works.html"))
        self.assertEqual((made["new_project"], made["ask_workspace"]), (True, True))
        self.assertEqual(made["files_created"], [str(home / "README.md")])
        self.assertEqual(json.loads((project / "bunko.json").read_text())["repo"], str(self.repo))
        self.assertEqual(
            self.git("status", "--porcelain"), ""
        )  # nothing written into the repository
        again, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual(
            (again["folder"], again["new_project"], again["files_created"]), (str(home), False, [])
        )

    def test_every_worktree_is_the_same_project(self):
        self.commit()
        os.chdir(self.repo)
        first, _, _ = self.run_doc("new", "status", "Week")
        tree = self.dir / "agent-tree"
        self.git("worktree", "add", "-q", str(tree))
        os.chdir(tree)
        result, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual((result["document"], result["existed"]), (first["document"], True))
        self.assertEqual(self.git("status", "--porcelain", cwd=tree), "")

    def test_a_moved_repository_is_found_by_its_remote(self):
        import shutil

        self.commit()
        self.git("remote", "add", "origin", "https://example.com/team/app.git")
        os.chdir(self.repo)
        made, _, _ = self.run_doc("new", "status", "Week")
        moved = self.dir / "code" / "app"
        moved.parent.mkdir()
        shutil.move(str(self.repo), str(moved))
        place, _, _ = self.run_doc("where", str(moved))
        project = os.path.dirname(made["folder"])
        self.assertEqual((place["project"], place["new_project"]), (project, False))
        record = json.loads((pathlib.Path(project) / "bunko.json").read_text())
        self.assertEqual(record["repo"], str(moved))

    def test_two_repositories_with_one_name(self):
        other = self.dir / "elsewhere" / "app"
        other.mkdir(parents=True)
        self.commit()
        self.commit(other)
        os.chdir(self.repo)
        one = self.run_doc("new", "status", "Week")[0]["folder"]
        os.chdir(other)
        two = self.run_doc("new", "status", "Week")[0]["folder"]
        self.assertEqual(
            (os.path.basename(os.path.dirname(one)), os.path.basename(os.path.dirname(two))),
            ("app", "app-2"),
        )

    def test_a_folder_without_git_is_a_project_on_request(self):
        os.chdir(self.repo / "src")
        _, _, err = self.run_doc("new", "status", "Week", ok=False)
        self.assertIn("bunko doc project", err)
        recorded, _, _ = self.run_doc("project", str(self.repo), "--alone")
        self.assertEqual(
            (recorded["project"], recorded["workspace"]),
            (str(self.library / "projects" / "app"), None),
        )
        made, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual(
            (made["folder"], made["ask_workspace"]), (recorded["project"] + "/folders", False)
        )

    def test_the_library_is_never_inside_a_repository(self):
        self.commit()
        _, _, err = self.run_doc(
            "init", "--defaults", "--library", str(self.repo / "docs"), ok=False
        )
        self.assertIn(f"inside the git repository {self.repo}", err)
        self.git(
            "init", "-q", cwd=self.dir / "home"
        )  # ~ itself a repository: no library can go there
        shown, _, _ = self.run_doc("config", "show")
        self.assertIsNone(shown["library"])
        _, _, err = self.run_doc("new", "status", "Week", ok=False)
        self.assertIn("inside git repositories", err)

    def test_bunko_taken_by_a_repository_falls_back_to_bunkodocs(self):
        taken = self.dir / "home" / "Bunko"
        taken.mkdir()
        self.git("init", "-q", cwd=taken)
        shown, _, _ = self.run_doc("config", "show")
        self.assertEqual(shown["library"], str(self.dir / "home" / "BunkoDocs"))

    def test_workspaces_list_projects_and_folders(self):
        self.commit()
        data = self.dir / "drive" / "data"
        data.mkdir(parents=True)
        made, _, _ = self.run_doc("workspace", "add", "Acme", str(self.repo), str(data))
        self.assertEqual(made["workspace"], "acme")
        self.assertEqual([p["name"] for p in made["projects"]], ["app"])
        link = self.library / "workspaces" / "acme" / "folders" / "data"
        self.assertEqual(
            made["folders"], [{"name": "data", "path": str(link), "real": str(data)}]
        )  # linked into the workspace's folders/
        self.assertEqual(os.readlink(link), str(data))
        os.chdir(self.repo)
        place, _, _ = self.run_doc("where", ".")
        self.assertEqual((place["workspace"], place["ask_workspace"]), ("acme", False))
        self.run_doc(
            "config", "set", "guidelines", "Lead with the decision.", "--scope", "workspace"
        )
        doc, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual(
            doc["guidelines"][0], "Lead with the decision."
        )  # the workspace's settings apply
        across, _, _ = self.run_doc("new", "proposal", "Shared tracker", "--workspace", "acme")
        self.assertEqual(
            across["document"],
            str(self.library / "workspaces" / "acme" / "folders" / "docs" / "shared-tracker.html"),
        )
        os.chdir(data)  # a folder the workspace lists gets its settings too
        self.assertEqual(
            self.run_doc("config", "show")[0]["workspace"],
            str(self.library / "workspaces" / "acme"),
        )
        moved, _, _ = self.run_doc("workspace", "add", "other", str(self.repo))
        self.assertEqual(moved["changed"][0]["moved_from"], "acme")  # one workspace per project
        self.run_doc("workspace", "remove", "other", str(self.repo))
        os.chdir(self.repo)
        place, _, _ = self.run_doc("where", ".")
        self.assertEqual(
            (place["workspace"], place["ask_workspace"]), (None, False)
        )  # stands alone, asked
        listed, _, _ = self.run_doc("workspace", "list")
        self.assertEqual(sorted(w["workspace"] for w in listed["workspaces"]), ["acme", "other"])
        home = str(self.dir / "home")
        _, _, err = self.run_doc("workspace", "add", "acme", home, ok=False)
        self.assertIn("Ask the user", err)  # the home folder needs a yes
        added, _, _ = self.run_doc("workspace", "add", "acme", home, "--allow-home")
        self.assertIn(home, [folder["real"] for folder in added["folders"]])
        _, _, err = self.run_doc("workspace", "add", "acme", "/", "--allow-home", ok=False)
        self.assertIn("won't show it", err)

    def test_a_project_links_folders_and_makes_sections(self):
        self.commit()
        data = self.dir / "drive" / "clips"
        data.mkdir(parents=True)
        os.chdir(self.repo)
        made, _, _ = self.run_doc("project", "--link", str(data))
        project = pathlib.Path(made["project"])
        self.assertEqual(
            [(f["name"], f["real"]) for f in made["folders"]],
            [
                ("clips", str(data)),
                ("docs", str(project / "folders" / "docs")),
                ("notes", str(project / "folders" / "notes")),
            ],
        )
        shown, _, _ = self.run_doc(
            "project", str(project), "--section", "clips", "--icon", "database"
        )
        self.assertEqual(
            {f["name"]: f.get("section") for f in shown["folders"]}["clips"], "database"
        )
        shown, _, _ = self.run_doc("project", "--unlink", str(data))
        self.assertNotIn("clips", [f["name"] for f in shown["folders"]])
        self.assertTrue(data.is_dir())

    def test_a_project_from_before_folders_moves_on_request(self):
        self.commit()
        project = self.library / "projects" / "app"
        (project / "docs").mkdir(parents=True)
        (project / "docs" / "plan.html").write_text("<h1>Plan</h1>")
        (project / "experiments" / "20261201_speed").mkdir(parents=True)
        (project / "styles").mkdir()
        (project / "bunko.json").write_text(
            json.dumps({"repo": str(self.repo), "experiments": str(project / "experiments")})
        )
        os.chdir(self.repo)
        before, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual(before["folder"], str(project))  # an older project keeps its shape
        moved, _, _ = self.run_doc("project", "--to-folders")
        own = project / "folders"
        self.assertEqual(
            moved["moved"],
            [str(own / name) for name in ("README.md", "docs", "experiments", "notes")],
        )
        self.assertTrue((project / "styles").is_dir())  # settings stay at the top
        record = json.loads((project / "bunko.json").read_text())
        self.assertEqual(record["experiments"], str(own / "experiments"))
        after, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual((after["folder"], after["existed"]), (str(own), True))
        (project / "docs").mkdir()
        _, _, err = self.run_doc("project", "--to-folders", ok=False)
        self.assertIn("already has docs", err)

    def test_workspace_folders_link_and_become_sections(self):
        data = self.dir / "drive" / "data"
        data.mkdir(parents=True)
        self.run_doc("workspace", "new", "team")
        self.run_doc("workspace", "add", "team", str(data))
        again, _, _ = self.run_doc("workspace", "add", "team", str(data))
        self.assertEqual(len(again["folders"]), 1)  # linked once
        own = self.library / "workspaces" / "team" / "folders" / "reports"
        own.mkdir()  # a folder of its own, not a link
        shown, _, _ = self.run_doc("workspace", "section", "team", "data", "--icon", "flask")
        self.assertEqual(
            [(f["name"], f.get("section")) for f in shown["folders"]],
            [("data", "flask"), ("reports", None)],
        )
        _, _, err = self.run_doc("workspace", "section", "team", "nothing", ok=False)
        self.assertIn("Its folders: data, reports", err)
        shown, _, _ = self.run_doc("workspace", "section", "team", "data", "--off")
        self.assertNotIn("sections", json.loads((own.parent.parent / "bunko.json").read_text()))
        self.run_doc("workspace", "remove", "team", str(data))
        self.assertFalse(os.path.lexists(own.parent / "data"))
        self.assertTrue(data.is_dir())  # the folder itself stays
        _, _, err = self.run_doc("workspace", "remove", "team", str(own), ok=False)
        self.assertIn("only removed by the user", err)
        self.assertTrue(own.is_dir())

    def test_experiments_are_asked_for_once_and_made_when_first_needed(self):
        self.commit()
        self.run_doc("config", "set", "experiments", str(self.dir / "personal"), "--scope", "user")
        os.chdir(self.repo)
        place, _, _ = self.run_doc("where", ".")
        home = self.library / "projects" / "app" / "folders"
        self.assertEqual((place["experiments"], place["suggested_experiments"]), (None, None))
        self.run_doc("new", "status", "Week")
        place, _, _ = self.run_doc("where", ".")  # a user default doesn't reach projects
        self.assertEqual(
            (place["experiments"], place["suggested_experiments"]),
            (None, str(home / "experiments")),
        )
        self.assertFalse((home / "experiments").exists())
        _, _, err = self.run_doc("new", "results", "Speed", "--experiment", "rate study", ok=False)
        self.assertIn("Ask the user", err)
        self.run_doc("config", "set", "experiments", "experiments", "--project")
        started, _, _ = self.run_doc("new", "results", "Speed", "--experiment", "rate study")
        exp = pathlib.Path(started["folder"])
        self.assertEqual((started["in"], exp.parent), ("experiment", home / "experiments"))
        self.assertTrue(exp.name.endswith("_rate-study"))
        self.assertTrue((exp / "README.md").exists())
        os.chdir(exp / "report")  # an experiment is closer than its project
        inside, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual((inside["in"], inside["folder"]), ("experiment", str(exp)))

    def test_folder_settings_above_a_repository_still_apply(self):
        team = self.dir / "team"
        tool = team / "tool"
        tool.mkdir(parents=True)
        self.run_doc("config", "set", "experiments", "experiments", "--scope", str(team))
        self.commit(tool)
        os.chdir(tool)
        made, _, _ = self.run_doc("new", "status", "Week", "--experiment", "gate tuning")
        self.assertEqual(pathlib.Path(made["folder"]).parent, team / "experiments")
        doc, _, _ = self.run_doc("new", "status", "Week")
        self.assertEqual(doc["folder"], str(self.library / "projects" / "tool" / "folders"))
        _, _, err = self.run_doc("config", "set", "theme", "brief", "--scope", str(tool), ok=False)
        self.assertIn("writes nothing into repositories", err)

    def test_keep_copies_into_the_repository_and_refreshes(self):
        self.commit()
        os.chdir(self.repo)
        made, _, _ = self.run_doc("new", "explainer", "Gate")
        doc = pathlib.Path(made["document"])
        (pathlib.Path(made["data"])).mkdir(parents=True)
        (pathlib.Path(made["data"]) / "plot.png").write_bytes(b"png")
        kept, _, _ = self.run_doc("keep", str(doc), "--to", "docs/reports")
        copy = self.repo / "docs" / "reports" / "gate.html"
        self.assertEqual(kept["kept"][0], str(copy))
        self.assertTrue((self.repo / "docs" / "reports" / "data" / "gate" / "plot.png").exists())
        self.assertIn(f'name="bunko:kept-from" content="{doc}"', copy.read_text())
        doc.write_text(doc.read_text().replace("</h1>", " today</h1>", 1))
        again, _, _ = self.run_doc("keep", str(doc), "--to", "docs/reports")
        self.assertEqual((again["refreshed"], again["changed"]), (True, True))
        self.assertIn(" today</h1>", copy.read_text())
        (self.repo / "docs" / "reports" / "other.html").write_text("<p>mine</p>")
        twin = doc.with_name("other.html")
        twin.write_text("<html><head></head></html>")
        _, _, err = self.run_doc("keep", str(twin), "--to", "docs/reports", ok=False)
        self.assertIn("not a copy of", err)
        tree = self.dir / "agent-tree"
        self.git("worktree", "add", "-q", str(tree))
        os.chdir(tree)
        from_tree, _, _ = self.run_doc("keep", str(doc), "--to", "notes")
        self.assertEqual(
            from_tree["kept"][0], str(tree / "notes" / "gate.html")
        )  # committed with its work

    def test_a_link_to_a_missing_document_is_a_note_and_a_missing_image_an_error(self):
        made, _, _ = self.run_doc("new", "status", "Week", "--in", str(self.dir / "notes"))
        page = pathlib.Path(made["document"])
        page.write_text(
            page.read_text().replace(
                "</h1>",
                '</h1><a href="../other/plan.html">plan</a><img src="data/week/missing.png" alt="">',
                1,
            )
        )
        checked, code, _ = self.run_doc("check", str(page), ok=False)
        levels = {
            problem["message"].split(" ")[0]: problem["level"] for problem in checked["problems"]
        }
        self.assertEqual(
            (levels["Link"], levels["src='data/week/missing.png'"]), ("warning", "error")
        )
        self.assertEqual(code, 1)


class Layouts(Case):
    def test_add_and_use(self):
        self.init()
        self.run_doc(
            "layout", "add", "client", "--folder", "{slug}", "--subdirs", "out", "--place", "*=out"
        )
        self.run_doc("layout", "use", "client", "--experiments")
        result, _, _ = self.run_doc("new", "write-up", "Kickoff", "--experiment", "Acme")
        self.assertEqual(result["document"], str(self.root / "acme" / "out" / "kickoff.html"))

    def test_copy_a_layout_and_change_it(self):
        self.init()
        added, _, _ = self.run_doc(
            "layout",
            "add",
            "mine",
            "--from",
            "experiment",
            "--data",
            "report/assets/",
            "--guidelines",
            "Tidy",
        )
        mine = added["layout"]["mine"]
        self.assertEqual(
            (mine["folder"], mine["data"], mine["guidelines"]),
            ("{date}_{slug}", "report/assets", "Tidy"),
        )
        self.assertIn("README.md", mine["files"])
        self.assertEqual(
            config.Settings().layout("experiment")["data"], "report/data"
        )  # the original is untouched

    def test_in_use_layouts_stay(self):
        self.init()
        _, _code, err = self.run_doc("layout", "remove", "simple", ok=False)
        self.assertIn("in use", err)

    def test_bad_patterns(self):
        _, _code, err = self.run_doc("layout", "add", "x", "--folder", "{oops}", ok=False)
        self.assertIn("Bad folder pattern", err)
        _, _code, err = self.run_doc(
            "layout", "add", "x", "--folder", "{slug}", "--place", "notes", ok=False
        )
        self.assertIn("KIND=DIR", err)


class Workspaces(Case):
    def test_simple_layout(self):
        self.init()
        result, _, _ = self.run_doc(
            "new", "explainer", "How the Gate Works!", "--experiment", "Gate tuning"
        )
        self.assertTrue(result["created"])
        self.assertEqual(
            result["document"], str(self.root / "gate-tuning" / "how-the-gate-works.html")
        )
        self.assertIsNone(result["builder"])
        self.assertIsNone(result["link"])
        folder = self.root / "gate-tuning"
        self.assertEqual(result["files_created"], [str(folder / "README.md")])
        self.assertIn("# gate-tuning", (folder / "README.md").read_text())
        self.assertEqual(result["data"], str(folder / "data" / "how-the-gate-works"))
        self.assertEqual(len(result["guidelines"]), 3)  # general, layout, kind
        self.assertEqual(result["audience"], "a smart newcomer")

    def test_project_layout(self):
        self.init("--experiment-layout", "project")
        result, _, _ = self.run_doc("new", "proposal", "Move to Tailscale", "--experiment", "infra")
        notes, _, _ = self.run_doc("new", "write-up", "Kickoff", "--experiment", "infra")
        folder = self.root / "infra"
        self.assertEqual(result["document"], str(folder / "reports" / "move-to-tailscale.html"))
        self.assertEqual(notes["document"], str(folder / "notes" / "kickoff.html"))
        self.assertTrue((folder / "reports" / "build").is_dir())
        self.assertIn("**Purpose:**", (folder / "README.md").read_text())

    def test_experiment_layout_places_and_builder(self):
        self.init("--experiment-layout", "experiment")
        with mock.patch.object(
            workspace, "today", return_value=workspace.datetime.date(2026, 11, 28)
        ):
            result, _, _ = self.run_doc(
                "new", "results", "Speed vs accuracy", "--experiment", "gate tuning"
            )
            notes, _, _ = self.run_doc("new", "write-up", "Session", "--experiment", "gate tuning")
        folder = self.root / "20261128_gate-tuning"
        self.assertEqual(sorted(os.listdir(folder))[:4], ["README.md", "configs", "data", "notes"])
        self.assertEqual(result["document"], str(folder / "report" / "speed-vs-accuracy.html"))
        self.assertEqual(
            result["builder"], str(folder / "report" / "build" / "speed_vs_accuracy.py")
        )
        self.assertEqual(result["data"], str(folder / "report" / "data" / "speed-vs-accuracy"))
        py_compile.compile(result["builder"], doraise=True)
        builder = pathlib.Path(result["builder"]).read_text()
        self.assertNotIn(
            str(self.root), builder
        )  # paths relative to the script, so the workspace can move
        self.assertIn('"title": "Question and setup"', builder)
        self.assertEqual(notes["document"], str(folder / "notes" / "session.html"))
        self.assertEqual(notes["folder"], str(folder))  # the dated folder is found again by name

    def test_existing_reports_are_never_overwritten(self):
        self.init()
        first, _, _ = self.run_doc("new", "write-up", "Notes", "--experiment", "w")
        pathlib.Path(first["document"]).write_text("edited by hand")
        again, _, _ = self.run_doc("new", "write-up", "Notes", "--experiment", "w")
        self.assertTrue(again["existed"])
        self.assertEqual(pathlib.Path(first["document"]).read_text(), "edited by hand")

    def test_current_workspace_from_the_working_folder(self):
        self.init()
        first, _, _ = self.run_doc("new", "write-up", "Notes", "--experiment", "w")
        os.chdir(pathlib.Path(first["folder"]))
        result, _, _ = self.run_doc("new", "explainer", "More")
        self.assertEqual(result["folder"], first["folder"])
        os.chdir(self.work)
        _, _code, err = self.run_doc("new", "explainer", "More", ok=False)
        self.assertIn("Not in a project or an experiment", err)

    def test_unknown_kind(self):
        self.init()
        _, _code, err = self.run_doc("new", "memo", "x", "--experiment", "w", ok=False)
        self.assertIn("No document kind named 'memo'", err)

    def test_list_reads_meta_newest_first(self):
        self.init()
        a, _, _ = self.run_doc("new", "write-up", "Older", "--experiment", "w")
        b, _, _ = self.run_doc("new", "explainer", "Newer", "--experiment", "w")
        text = (
            pathlib.Path(b["document"])
            .read_text()
            .replace('"bunko:updated" content="', '"bunko:updated" content="9')
        )
        pathlib.Path(b["document"]).write_text(text)
        (pathlib.Path(a["folder"]) / "plain.html").write_text("<p>not a report</p>")
        listed, _, _ = self.run_doc("list", "w")
        self.assertEqual([item["title"] for item in listed["documents"]], ["Newer", "Older"])
        self.assertEqual(listed["documents"][1]["kind"], "write-up")


class Rendering(Case):
    def spec(self, **extra):
        return {
            "title": "A <b>bold</b> claim",
            "kicker": "w · results",
            "summary": "<em>Short</em>",
            "sections": [
                {"title": "One"},
                {"title": "One", "body": "<p>x</p>"},
                {"id": "own", "title": "Two"},
            ],
            "meta": {"kind": "results"},
            "provenance": {"Inputs": ["a.csv", "b.csv"], "Empty": ""},
            **extra,
        }

    def test_render(self):
        page = themes.Theme("house", config.Settings()).render(self.spec())
        self.assertIn("<title>A &lt;b&gt;bold&lt;/b&gt; claim</title>", page)
        self.assertIn("<p><em>Short</em></p>", page)  # summary and bodies are HTML
        for anchor in ('id="one"', 'id="one-2"', 'id="own"', 'href="#one-2"'):
            self.assertIn(anchor, page)
        self.assertIn('<meta name="bunko:kind" content="results">', page)
        self.assertIn("<dt>Inputs</dt><dd><code>a.csv</code><br><code>b.csv</code></dd>", page)
        self.assertNotIn("Empty", page)
        self.assertNotIn("{{", page)
        self.assertLess(
            page.index("<script>"), page.index("fonts.googleapis.com")
        )  # before the fonts link

    def test_sections_number_from_one(self):
        page = themes.Theme("house", config.Settings()).render(self.spec())
        self.assertIn('<div class="kicker">01</div><h2>One</h2>', page)
        self.assertIn('<span class="num">03</span>Two', page)
        self.assertNotIn("Part", page)

    def test_system_fonts(self):
        self.run_doc("config", "set", "fonts", "system")
        page = themes.Theme("house", config.Settings()).render(self.spec())
        self.assertNotIn("fonts.googleapis.com", page)
        _, _code, err = self.run_doc("config", "set", "fonts", "comic", ok=False)
        self.assertIn("fonts is one of", err)

    def test_brief_extends_house(self):
        settings = config.Settings()
        house = themes.Theme("house", settings).file("style.css")
        brief = themes.Theme("brief", settings)
        self.assertTrue(brief.file("style.css").startswith(house))
        self.assertIn("main.brief", brief.file("style.css"))
        page = brief.render(self.spec())
        self.assertNotIn('class="toc"', page)
        self.assertIn('<details class="provenance">', page)
        copied, _, _ = self.run_doc("theme", "new", "short", "--from", "brief", "--copy")
        self.assertIn("theme.json", copied["files"])
        self.assertNotIn(
            "provenance.html", copied["files"]
        )  # still comes from house, through brief

    def test_status_reports_use_brief_and_check_clean(self):
        self.run_doc("init", "--root", str(self.dir / "reports"))
        result, _, _ = self.run_doc("new", "status", "Week 48", "--experiment", "team")
        self.assertEqual(result["theme"], "brief")
        checked, _, _ = self.run_doc("check", result["document"])
        self.assertEqual(checked["errors"], 0)

    def test_restyle_updates_the_theme_and_keeps_the_content(self):
        self.run_doc("init", "--root", str(self.dir / "reports"))
        result, _, _ = self.run_doc("new", "status", "Week 48", "--experiment", "team")
        path = pathlib.Path(result["document"])
        current = path.read_text()
        self.assertIn('<meta name="bunko:theme" content="brief">', current)
        mine = "<style>.mine{color:red}</style>"
        stale = (
            current.replace("main.brief", "main.old-brief")
            .replace("To write.", "Shipped the gate.")
            .replace("</main>", mine + "</main>")
        )
        path.write_text(stale)
        dry, _, _ = self.run_doc("restyle", "--dry-run", str(path))
        self.assertEqual((dry["documents"][0]["changed"], path.read_text()), (True, stale))
        done, _, _ = self.run_doc("restyle", str(path))
        self.assertEqual(done["documents"][0]["theme"], "brief")
        page = path.read_text()
        self.assertNotIn("main.old-brief", page)
        self.assertIn("Shipped the gate.", page)
        self.assertIn(mine, page)  # a report's own styles are its own
        again, _, _ = self.run_doc("restyle", str(path))
        self.assertFalse(again["documents"][0]["changed"])

    def test_restyle_upgrades_a_report_made_before_the_theme_block_was_marked(self):
        self.run_doc("init", "--root", str(self.dir / "reports"))
        result, _, _ = self.run_doc("new", "explainer", "How gates work", "--experiment", "team")
        path = pathlib.Path(result["document"])
        old = (
            path.read_text()
            .replace("<!-- bunko:theme -->\n", "")
            .replace("<!-- /bunko:theme -->\n", "")
            .replace('<meta name="bunko:theme" content="house">\n', "")
            .replace("nav.toc", "nav.old-toc")
        )
        path.write_text(old)
        self.run_doc("restyle", str(path))
        page = path.read_text()
        self.assertIn('<meta name="bunko:theme" content="house">\n<!-- bunko:theme -->', page)
        self.assertNotIn("nav.old-toc", page)
        self.assertEqual(page.count("<!-- bunko:theme -->"), 1)
        checked, _, _ = self.run_doc("check", str(path))
        self.assertEqual(checked["errors"], 0)

    def test_restyle_refuses_a_page_it_cannot_read(self):
        page = self.dir / "plain.html"
        page.write_text("<!doctype html><title>x</title><p>hand-made</p>")
        _, _, err = self.run_doc("restyle", str(page), ok=False)
        self.assertIn("Can't find the theme", err)

    def test_render_command_keeps_the_created_date(self):
        output = self.dir / "page.html"
        spec = self.dir / "spec.json"
        spec.write_text(json.dumps(self.spec(meta={"kind": "results", "created": "2020-01-01"})))
        self.run_doc("render", str(spec), "-o", str(output))
        spec.write_text(json.dumps(self.spec()))
        self.run_doc("render", str(spec), "-o", str(output))
        meta = workspace.read_meta(str(output))
        self.assertEqual(meta["created"], "2020-01-01")
        self.assertEqual(meta["updated"], workspace.today().isoformat())

    def test_a_new_theme_extends_its_source_unless_copied(self):
        made, _, _ = self.run_doc("theme", "new", "wide")
        self.assertEqual((made["extends"], made["files"]), ("house", ["theme.json"]))
        folder = pathlib.Path(made["created"])
        (folder / "style.css").write_text("main{max-width:1400px}")
        page = themes.Theme("wide", config.Settings()).render(self.spec())
        self.assertIn("main{max-width:1400px}", page)
        self.assertIn("figure.frame", page)  # house's own styles stay
        _, _, err = self.run_doc("theme", "new", "other", "--from", "nope", ok=False)
        self.assertIn("No theme named 'nope'", err)

    def test_user_theme_overrides_files_and_falls_back(self):
        self.run_doc("theme", "new", "mine", "--copy")
        folder = self.dir / "config" / "bunko" / "themes" / "mine"
        self.assertNotIn("theme.json", os.listdir(folder))
        (folder / "style.css").write_text("body{color:red}")
        (folder / "provenance.html").unlink()
        page = themes.Theme("mine", config.Settings()).render(self.spec())
        self.assertIn("body{color:red}", page)
        self.assertIn('<details class="provenance">', page)  # from the house theme
        listed, _, _ = self.run_doc("theme", "list")
        self.assertEqual(listed["themes"], ["brief", "house", "mine"])
        _, _code, err = self.run_doc("theme", "new", "mine", ok=False)
        self.assertIn("already exists", err)


class Styles(Case):
    """Colors and fonts, chosen apart from the page's structure."""

    def test_house_colors_live_in_the_house_style(self):
        settings = config.Settings()
        theme_css = themes.Theme("house", settings).file("style.css")
        self.assertNotIn("--accent:", theme_css)  # the theme only uses the tokens
        spec = {"title": "T", "sections": [{"title": "A", "body": "<p>x</p>"}]}
        page = themes.Theme("house", settings).render(spec)
        self.assertIn("--paper: #f7f6f2", page)
        self.assertIn("/* style: house */", page)
        self.assertIn('<meta name="bunko:style" content="house">', page)
        self.assertIn("fonts.googleapis.com", page)

    def test_dark_colors_are_for_screens_so_print_keeps_the_style(self):
        css = themes.Style("house", config.Settings()).file("style.css")
        self.assertIn("@media screen and (prefers-color-scheme: dark)", css)
        self.assertNotIn("\n@media (prefers-color-scheme: dark)", css)
        self.assertNotIn("--accent:", themes.Theme("house", config.Settings()).file("style.css"))

    def test_one_style_for_every_theme_in_a_scope(self):
        self.init()
        team = self.dir / "team"
        team.mkdir()
        made, _, _ = self.run_doc("style", "new", "team", "--scope", str(team))
        self.assertEqual(made["files"], ["fonts.html", "style.css"])
        css = pathlib.Path(made["created"]) / "style.css"
        css.write_text(css.read_text().replace("--accent: #0f6e73", "--accent: #d7282d"))
        self.run_doc("style", "use", "team", "--scope", str(team))
        self.run_doc("config", "set", "root", str(team / "docs"), "--scope", str(team))
        os.chdir(team)
        long, _, _ = self.run_doc("new", "explainer", "How", "--experiment", "w")
        short, _, _ = self.run_doc("new", "status", "Week", "--experiment", "w")
        for result, theme in ((long, "house"), (short, "brief")):
            page = pathlib.Path(result["document"]).read_text()
            self.assertEqual(result["theme"], theme)
            self.assertIn("--accent: #d7282d", page)
            self.assertIn('<meta name="bunko:style" content="team">', page)
        listed, _, _ = self.run_doc("style", "list")
        self.assertEqual((listed["current"], listed["styles"]), ("team", ["house", "team"]))

    def test_restyle_switches_a_documents_style_and_keeps_its_content(self):
        self.init()
        result, _, _ = self.run_doc("new", "explainer", "How", "--experiment", "w")
        path = pathlib.Path(result["document"])
        path.write_text(path.read_text().replace("To write.", "Kept."))
        made, _, _ = self.run_doc("style", "new", "plum")
        css = pathlib.Path(made["created"]) / "style.css"
        css.write_text(css.read_text().replace("--accent: #0f6e73", "--accent: #6b2d5c"))
        done, _, _ = self.run_doc("restyle", "--style", "plum", str(path))
        self.assertEqual(
            (done["documents"][0]["style"], done["documents"][0]["changed"]), ("plum", True)
        )
        page = path.read_text()
        self.assertIn("--accent: #6b2d5c", page)
        self.assertIn('<meta name="bunko:style" content="plum">', page)
        self.assertEqual(page.count('name="bunko:style"'), 1)
        self.assertIn("Kept.", page)
        again, _, _ = self.run_doc("restyle", str(path))  # keeps the style it now records
        self.assertEqual(
            (again["documents"][0]["style"], again["documents"][0]["changed"]), ("plum", False)
        )
        _, _, err = self.run_doc("restyle", "--style", "nope", str(path), ok=False)
        self.assertIn("No style named 'nope'", err)

    def test_a_style_needs_only_the_tokens_it_changes(self):
        made, _, _ = self.run_doc("style", "new", "accent")
        (pathlib.Path(made["created"]) / "style.css").write_text(":root { --accent: #d7282d; }\n")
        page = themes.Theme("brief", config.Settings()).render(
            {"title": "T", "sections": [{"title": "A", "body": "x"}]}, style="accent"
        )
        self.assertIn("--on-color: #ffffff", page)  # from house
        self.assertLess(page.index("--paper: #f7f6f2"), page.index("--accent: #d7282d"))

    def test_sample_shows_every_block_in_the_chosen_style(self):
        self.init()
        made, _, _ = self.run_doc("style", "new", "plum")
        css = pathlib.Path(made["created"]) / "style.css"
        css.write_text(":root { --accent: #6b2d5c; }\n")
        out, _, _ = self.run_doc("sample", "--style", "plum")
        page = pathlib.Path(out["written"])
        self.assertEqual(page, self.dir / "home" / "Bunko" / "bunko-sample" / "sample.html")
        html = page.read_text()
        for block in (
            'class="takeaway"',
            'class="note"',
            'table class="data"',
            'svg class="chart"',
            "<pre>",
        ):
            self.assertIn(block, html)
        self.assertIn("--accent: #6b2d5c", html)
        self.assertTrue((page.parent / "data" / "sample" / "frame.png").is_file())
        checked, _, _ = self.run_doc("check", str(page))
        self.assertEqual(checked["errors"], 0)
        brief, _, _ = self.run_doc("sample", "-o", str(self.dir / "b.html"), "--theme", "brief")
        self.assertEqual(brief["theme"], "brief")

    def test_system_fonts_load_no_font_link(self):
        self.init("--fonts", "system")
        result, _, _ = self.run_doc("new", "explainer", "How", "--experiment", "w")
        self.assertNotIn("fonts.googleapis.com", pathlib.Path(result["document"]).read_text())


class Checks(Case):
    def new_report(self):
        self.init()
        result, _, _ = self.run_doc("new", "explainer", "Guide", "--experiment", "w")
        return pathlib.Path(result["document"])

    def test_a_new_report_is_clean(self):
        report = self.new_report()
        result, _code, _ = self.run_doc("check", str(report))
        self.assertEqual((result["errors"], result["warnings"]), (0, 0))

    def test_problems_are_found_and_contents_fixed(self):
        report = self.new_report()
        (report.parent / "img").mkdir()
        (report.parent / "img" / "ok.png").write_bytes(b"x")
        extra = (
            '<section class="lesson" id="extra"><h2>Extra &amp; more</h2>'
            '<img src="img/ok.png"><img src="img/missing.png"><a href="#nowhere">x</a>'
            '<img src="/home/me/a.png"><script src="https://cdn.example.com/x.js"></script></section>\n'
        )
        report.write_text(
            report.read_text().replace(
                "<!-- bunko:provenance -->", extra + "<!-- bunko:provenance -->"
            )
        )
        result, code, _ = self.run_doc("check", str(report), ok=False)
        self.assertEqual(code, 1)
        messages = " | ".join(problem["message"] for problem in result["problems"])
        for expected in (
            "missing from the contents",
            "#nowhere",
            "missing.png",
            "Absolute path",
            "from the network",
        ):
            self.assertIn(expected, messages)
        self.assertNotIn("ok.png", messages)
        fixed, code, _ = self.run_doc("check", "--fix", str(report), ok=False)
        self.assertTrue(fixed["contents_rebuilt"])
        self.assertNotIn("missing from the contents", json.dumps(fixed))
        self.assertIn('<span class="num">07</span>Extra &amp; more</a>', report.read_text())

    def test_pages_without_markers_and_basics(self):
        page = self.dir / "bare.html"
        page.write_text("<p>hi</p>")
        problems = check.check(str(page))
        self.assertEqual({problem["level"] for problem in problems}, {"error", "warning"})
        self.assertFalse(check.fix(str(page), themes.Theme("house", config.Settings())))


class Skill(Case):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(
            os.environ,
            {
                "CLAUDE_CONFIG_DIR": str(self.dir / "claude"),
                "CODEX_HOME": str(self.dir / "codex"),
                "XDG_CONFIG_HOME": str(self.dir / "config"),
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_install_for_each_agent(self):
        first = skills.install()
        again = skills.install()
        self.assertEqual([item["status"] for item in first], ["installed", "installed"])
        self.assertEqual([item["status"] for item in again], ["unchanged", "unchanged"])
        claude = (self.dir / "claude" / "skills" / "bunko" / "SKILL.md").read_text()
        codex = (self.dir / "codex" / "prompts" / "bunko.md").read_text()
        self.assertTrue(claude.startswith("---\nname: bunko\ndescription: "))
        self.assertTrue(codex.startswith("---\ndescription: "))
        self.assertNotIn("name: bunko", codex)
        self.assertIn("bunko doc new", codex)

    def test_install_explains_bunko_and_the_skill(self):
        self.assertFalse(skills.installed())
        out = io.StringIO()
        with redirect_stdout(out):
            skills.main(["install"])
        text = out.getvalue()
        self.assertTrue(skills.installed())
        for words in ("A file server.", "/bunko explain this repo to me", "document kind", "scope"):
            self.assertIn(words, text)

    def test_a_second_claude_folder_is_installed_into_and_remembered(self):
        other = self.dir / "claude-work"
        other.mkdir()
        with redirect_stdout(io.StringIO()):
            skills.main(["install", "--claude-dir", str(other)])
        skill = other / "skills" / "bunko" / "SKILL.md"
        self.assertTrue(skill.is_file())
        skill.unlink()
        done = skills.install()  # a later install, without the option
        self.assertEqual(
            [(item["agent"], item["status"]) for item in done],
            [("claude", "unchanged"), ("claude", "installed"), ("codex", "unchanged")],
        )
        with redirect_stdout(io.StringIO()):
            skills.main(["install", "--forget-claude-dir", str(other)])
        self.assertEqual(skills.remembered(), [])
        self.assertTrue(skill.is_file())  # forgetting leaves its copy
        with self.assertRaises(SystemExit) as stop, redirect_stdout(io.StringIO()):
            skills.main(["install", "--claude-dir", str(self.dir / "nowhere")])
        self.assertIn("CLAUDE_CONFIG_DIR", str(stop.exception))

    def test_install_retires_the_old_report_skill_but_not_someone_elses(self):
        ours = self.dir / "claude" / "skills" / "report" / "SKILL.md"
        ours.parent.mkdir(parents=True)
        ours.write_text("---\nname: report\n---\nRun `bunko report new`.\n")
        theirs = self.dir / "codex" / "prompts" / "report.md"
        theirs.parent.mkdir(parents=True)
        theirs.write_text("A different report prompt.\n")
        done = skills.install()
        self.assertIn(
            {"agent": "claude", "skill": "report", "path": str(ours), "status": "removed"}, done
        )
        self.assertFalse(ours.parent.exists())
        self.assertTrue(theirs.exists())


if __name__ == "__main__":
    unittest.main()
