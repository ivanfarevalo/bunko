# Agent design: asking your files

Status: **plan**, after the [search design](Search-Design.md). Extends the
"Ask your files" section of the [Roadmap](Roadmap.md).

## Goal

An agent in Bunko that answers questions about the files it serves ("which
runs used the 480x864 input, and what did they score?") and cites the files
it used, each citation opening the file at that spot.

Bunko is also a place to try agent designs side by side and measure them, so
the plan builds the pieces one at a time and compares the alternatives with
an evaluation instead of choosing by taste.

## How current agents find things

Agents with long context windows mostly **explore with tools**: list a
folder, search names, grep, read a file, then decide what to read next. That's
how coding agents work, and Bunko already has each of those operations behind
its API, under its access checks. Retrieval over embeddings (RAG) still earns
its place where the words in a question don't appear in the files, and over
large document sets. The plan treats it as one more tool to measure, not the
foundation.

## Stages

### 1. Bunko as tools

An MCP server exposing Bunko's read-only operations:

| Tool | What it does |
|---|---|
| `map` | The folder map from the search index: kinds, sizes, the shape of each collection |
| `search_names` | Name search |
| `search_contents` | Content search, with kinds (documents, data, code) |
| `list` | A folder's entries |
| `read` | A file's text (Markdown, HTML as text, PDF and Office through the same extraction content search uses), in ranges |
| `link` | The Bunko URL for a path, for citations |

Coding agents such as Claude Code can use Bunko through it from day one.
Access is enforced by the server, not the prompt: the tools can only reach
what Bunko serves, and dotfiles and credential files stay hidden.

### 2. An agent of our own

An **Ask** panel in the app, backed by an agent loop written for Bunko on the
Claude API (the official `anthropic` SDK, as an optional extra:
`bunko[agent]`), using the same tools in-process. Owning the loop is the
point: approvals, logging, budgets and context handling are ours to design
and to explain. Answers stream into the panel with citations as Bunko links.

The core stays dependency-free; without the extra, there's no Ask panel.

### 3. Retrieval (RAG) as an experiment

Chunk documents (Markdown, HTML, PDF and Office text), embed them, and store
the vectors next to the name index, with SQLite full-text search for keyword
matching. Offer it to the agent as a `retrieve` tool. Compare embedding
models, including a local one, and keyword-only against hybrid retrieval.

### 4. Evaluation

A set of questions about real folders with known answers and the files that
support them. Each run scores:

- **correctness** (exact facts where possible, a model as judge otherwise);
- **citations** (do the cited files hold the answer?);
- **cost and speed** (tokens, tool calls, seconds).

Configurations to compare: tools only, retrieval only, both; our loop against
Claude Code over MCP; different models and effort levels.

### 5. Safety

- **Read-only by construction:** no tool writes.
- **Hooks** before and after each tool call: allow or deny, redact, log.
- **Budgets:** tokens and tool calls per question, and per day.
- **Prompt injection:** files are data, never instructions. Test it with
  documents that carry planted instructions, and check the agent doesn't
  follow them or leak other files.
- **An audit log** of questions, tool calls and the files they read.
- **Privacy:** off unless the server is started with it; a local model as a
  first-class option for folders that must not leave the machine.

### 6. Skills

Bunko already ships a skill (`/bunko`) that teaches agents to write
documents. Later skills can teach agents to use the MCP tools well: how to
read the map before searching, how to cite.

## Open questions

- Which questions make a fair evaluation set, and how many?
- Where the Ask panel's history lives (per user, on the server, like
  favorites).
- Whether retrieval's chunks and vectors share the index file or get their
  own.
