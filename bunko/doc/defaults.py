"""The settings Bunko ships with: guidelines, kinds of document, presets, and layouts.

Users override any of these in their own settings. Kinds and layouts here are
starting points, not rules.
"""

GUIDELINES = (
    "Organize the document so a reader who wasn't there can follow it: lead with the point, then the support. "
    "Make it visual: use charts, plots, diagrams, images, and video wherever they carry the point better than "
    "prose or a table, and give each one a one-line takeaway. Add interactivity (filters, toggles, sliders, "
    "linked views) only where exploring the data helps the reader; when you're unsure it's worth it, ask."
)

KINDS = {
    "results": {
        "description": "Results of an experiment or analysis: what was measured, the numbers, and what they mean.",
        "audience": "the team",
        "guidelines": "Lead with the answer and its key numbers. Every table and figure gets a one-line takeaway. "
        "Record data versions and commits in provenance. Build tables and charts from the data in the builder script.",
        "sections": [
            "Answer",
            "Question and setup",
            "Results",
            "What it means",
            "Caveats and limits",
            "Next steps",
        ],
        "builder": True,
    },
    "write-up": {
        "description": "A record of a working session: what was discussed, decided, and done, and why.",
        "audience": "the team, and you later",
        "guidelines": "Give each decision its reason and the alternatives considered. Link the files and commits involved.",
        "sections": ["Summary", "Decisions", "What was done", "Open questions", "Next steps"],
        "builder": False,
    },
    "explainer": {
        "description": "Teaches how something works, like a lesson, for someone new to it.",
        "audience": "a smart newcomer",
        "guidelines": "Build up from what the reader knows. Use analogies, diagrams, and a worked example; "
        "explain terms where they first appear.",
        "sections": [
            "The short version",
            "Why it matters",
            "How it works",
            "Worked example",
            "Common pitfalls",
            "Takeaways",
        ],
        "builder": False,
    },
    "status": {
        "description": "A short progress update: what's done, what's next, and what's in the way.",
        "audience": "a manager or stakeholder",
        "guidelines": "One page, plain language, no jargon. Numbers only when they affect a decision. Make asks explicit.",
        "sections": ["Done", "In progress", "Next", "Risks and blockers", "Asks"],
        "builder": False,
        "theme": "brief",
    },
    "proposal": {
        "description": "Makes the case for a decision: the problem, the options, and a recommendation.",
        "audience": "the people deciding",
        "guidelines": "Put the recommendation up front. Compare the options fairly, against the same criteria, "
        "including doing nothing.",
        "sections": [
            "The ask",
            "Problem",
            "Goals and non-goals",
            "Options considered",
            "Recommendation",
            "Plan",
            "Risks",
            "Open questions",
        ],
        "builder": False,
    },
    "review": {
        "description": "Walks through examples, such as clips, failures, or labels, and what they show.",
        "audience": "the team",
        "guidelines": "Say how the cases were chosen. Show each case's media with a short verdict, then draw out the "
        "patterns and the actions they call for. Build the case list from data in the builder script.",
        "sections": ["Summary", "How cases were chosen", "Cases", "Patterns", "Actions"],
        "builder": True,
    },
}

# Kinds ready to add with `bunko doc kind add NAME --preset NAME`, but not on by default.
PRESETS = {
    "comparison": {
        "description": "Compares options (tools, models, approaches) against criteria and recommends one.",
        "audience": "the people choosing",
        "guidelines": "State the criteria first, and score every option against the same ones. A comparison table "
        "up front, the recommendation and its trade-offs after.",
        "sections": [
            "Recommendation",
            "Criteria",
            "Options",
            "Comparison",
            "Trade-offs",
            "Next steps",
        ],
        "builder": False,
    },
    "postmortem": {
        "description": "What went wrong, why, and what will stop it happening again. Blameless.",
        "audience": "the team",
        "guidelines": "Facts and timeline before analysis. Find the causes in systems, not people. Every action has an owner.",
        "sections": ["Summary", "Impact", "Timeline", "Causes", "What went well", "Actions"],
        "builder": False,
    },
    "runbook": {
        "description": "Step-by-step instructions to do a task or recover from a known problem.",
        "audience": "whoever is on duty",
        "guidelines": "Numbered steps with the exact commands, what each should print, and what to do if it doesn't.",
        "sections": [
            "When to use this",
            "Before you start",
            "Steps",
            "Check it worked",
            "Troubleshooting",
        ],
        "builder": False,
    },
}

README_SIMPLE = """# {name}

What this workspace is for, in a sentence or two.

## Reports

- (Reports, with a line on each.)
"""

README_PROJECT = """# {name}

**Purpose:** what this project is, and who it's for.

**Status:** active, started {date}.

## Reports

- (Reports, newest first, with a line on each.)

## Where things are

- `reports/`: reports; `reports/build/` rebuilds them, `reports/data/` holds their images and files.
- `notes/`: write-ups, plans, and working notes.
- `data/`: inputs.
"""

README_EXPERIMENT = """# {name}

**Question:** what this experiment is trying to find out.

**Status:** active, started {date}.

**Headline result:** none yet. Link the main report here when there is one.

## How to rerun

(The commands, in order.)

## Inputs

(Paths, versions, checksums.)

## Code

(Repositories and commits.)
"""

README_BUNKO = """# Bunko

Bunko's folder for this project: documents, notes, and experiments, kept out of git (this folder
ignores itself). To keep one in the repo, ask, or run `bunko doc keep FILE --to FOLDER`.

- `docs/`: documents about the project; `docs/build/` rebuilds them, `docs/data/` holds their files.
- `notes/`: write-ups, plans, and working notes.
- `experiments/`: one dated folder per experiment, with its own code, runs, and report.
"""

LAYOUTS = {
    "bunko": {
        "description": "Bunko's own folder in a project (bunko/, git-ignored): docs, notes, and experiments.",
        "guidelines": "Documents about the project go in docs/, plans and working notes in notes/, and each "
        "experiment in experiments/<date>_<slug>/. Nothing here is in git; when the user wants something in the "
        "repo, copy it there with bunko doc keep, after asking.",
        "folder": "{slug}",
        "subdirs": ["docs", "docs/build", "docs/data", "notes", "experiments"],
        "files": {"README.md": README_BUNKO},
        "places": {"write-up": "notes", "*": "docs"},
        "builders": "docs/build",
        "data": "docs/data",
    },
    "simple": {
        "description": "A folder per workspace: reports at the top, their files in data/.",
        "guidelines": "Keep the README's list of reports current. Put plans (PLAN.md) and working notes in notes/ "
        "when there are any. Add folders as the work needs them.",
        "folder": "{slug}",
        "subdirs": ["data"],
        "files": {"README.md": README_SIMPLE},
        "places": {},
        "builders": "build",
        "data": "data",
    },
    "project": {
        "description": "Long-lived work (a product, a client, a topic): reports, notes, and inputs apart.",
        "guidelines": "Keep the README's status and list of reports current. Write-ups, PLAN.md, and working notes "
        "go in notes/. Add folders as the work needs them.",
        "folder": "{slug}",
        "subdirs": ["reports", "reports/build", "reports/data", "notes", "data"],
        "files": {"README.md": README_PROJECT},
        "places": {"write-up": "notes", "*": "reports"},
        "builders": "reports/build",
        "data": "reports/data",
    },
    "experiment": {
        "description": "Dated experiment folders: code, configs, inputs, runs, results, and reports apart.",
        "guidelines": "Keep the README's status and headline result current, linking the main report. Save plans as "
        "PLAN.md at the top and working notes in notes/. Reports read their numbers from results/ and runs/, and say "
        "which runs they used. Add folders as the work needs them.",
        "folder": "{date}_{slug}",
        "subdirs": [
            "src",
            "configs",
            "data",
            "runs",
            "results",
            "report",
            "report/build",
            "report/data",
            "notes",
        ],
        "files": {"README.md": README_EXPERIMENT},
        "places": {"write-up": "notes", "*": "report"},
        "builders": "report/build",
        "data": "report/data",
    },
}
