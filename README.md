# Project Memory Skill

Pick up where you left off in Codex, Claude Code or OpenCode. Project Memory
saves decisions, checks and next steps in Markdown. It works in Git
repositories and ordinary project folders.

[Quick start](#install)

## Example handoff

You ask Codex to record the archive lead's decision about which fields to
export and how to sort them. The next day, you open the same folder in
Claude Code and ask, “Where did we leave off?”

> The 12-record sample passed. Next, check all 80 records using the approved
> fields. Sort by accession month to match the archive's folder dividers
> and keep the original scan labels.

This example is based on a test project. See [what Codex saved](tests/fixtures/handoff/codex-direct-update.diff)
and the [results for all six handoffs](tests/AGENT_SMOKE_TESTS.md#paired-results-with-a-fixed-model).

## Install

For a fresh Codex install on macOS or Linux, you need Git to download the
skill and **Python 3.9 or later** (`python3 --version`). The scripts use only
the standard library. Setup and repair need a filesystem that supports the
[permissions and metadata they preserve](#metadata-hygiene).

Start in an empty directory outside your project. If the skill is already
installed, [refresh your copy](#refresh-an-existing-install) instead.

```bash
git clone https://github.com/liewcf/project-memory.git pm-src
mkdir -p ~/.agents/skills
cp -R pm-src/project-memory ~/.agents/skills/
```

Check that `~/.agents/skills/project-memory/SKILL.md` exists. If Codex
doesn't list the skill in a new session, restart Codex.

**Claude Code or OpenCode?** Use the [install paths and prompts for your agent](project-memory/references/compatibility.md#vendor-documented-discovery).
To share `AGENTS.md` with Claude Code, [preview the import](#share-instructions-with-claude-code).

## Usage

Open the project you want to remember in a new Codex session. If it already
has populated memory in `docs/`, skip straight to `update`.

For first-time setup, ask Codex to create `AGENTS.md` and four files in `docs/`.
Setup can also migrate older memory files. You can [preview changes first](#manual-setup-script).

```text
$project-memory setup
```

Setup creates the structure. To record project facts, decisions and what
you've checked, ask Codex to update the files.

```text
$project-memory update
```

In a fresh session in the same folder, ask for the next action and any
outstanding checks. Compare the answer with `docs/TASKS.md`.

```text
$project-memory status
```

Other supported modes:

- `$project-memory review`: inspect memory quality without rewriting by default.
- `$project-memory repair`: normalize broken or duplicated memory structure.
- `$project-memory compact`: shorten noisy or stale memory while preserving useful history.

## What It Creates

Running setup in a project root creates or updates these files:

- `AGENTS.md`: practical instructions for future agents.
- `docs/PROJECT_CONTEXT.md`: stable project facts, structure, workflows, resources, and constraints.
- `docs/DECISIONS.md`: dated project, product, technical, process, or content decisions and rationale.
- `docs/TASKS.md`: current tasks, blockers, and next actions.
- `docs/CHANGELOG_WORK.md`: dated work log for changed files, docs, assets, behavior, deliverables, process, tooling, checks, and verification.

Setup preserves populated memory docs. Run it again to upgrade the generated
instructions in `AGENTS.md` or add a Claude Code import.

## Refresh an existing install

From the root of an up-to-date source checkout (`pm-src` above), use `rsync`
to refresh the installed Codex skill. This replaces matching files in the
installed copy. Save any local edits first.

```bash
rsync -a --exclude '__pycache__' --exclude '.DS_Store' project-memory/ ~/.agents/skills/project-memory/
```

## Keeping memory current

At wrap-up, run a completion memory check. Update memory only if durable project context changed.
Record decisions with their rationale, checks with their target and result, and open questions
that affect the next action. Current instructions and project evidence take precedence when
they conflict with saved memory.

## Worked Examples

- No durable change: Do not run `$project-memory update` after task completion when the work was a typo fix, routine formatting, a reverted experiment, or already covered by current memory. Say that no update was needed.
- Other threads: Do not inspect other project threads for `update` unless the user asks for that context or provides it directly. Other threads can be stale, private, or about a different checkout. Use the current repo, current task, local files, current memory, and cheap git evidence.
- Current tasks: Keep current items in `docs/TASKS.md` as bullets. Use numbered lists only when the order itself matters, such as a step-by-step next action.

## Resume a handoff

For substantive work in a fresh or switched session, read applicable
instructions, the active task sections, and the project overview and
constraints. Follow relevant headings or evidence links into decisions and
history. In a continuing session, reread changed state before relying on it and
reread target files before editing.

Keep active scope, unresolved blockers, target-specific verification gaps, and
one next action together in `docs/TASKS.md`. Record accepted decisions with their
rationale and keep consequential history once in the work log. Repeating an
update with identical evidence leaves existing file contents unchanged.

## Manual Setup Script

The command format is `python3 <project-memory skill dir>/scripts/setup_project_memory.py`.
Replace `<project-memory skill dir>` with the folder you installed. For the
Codex install above, set the script path once in your shell.

```bash
setup_script="$HOME/.agents/skills/project-memory/scripts/setup_project_memory.py"
```

**Check older installations first.** Some older scripts run setup even when
given an unknown option. In an empty disposable directory, run
`python3 "$setup_script" --help`. Confirm the help lists `--dry-run` and the
directory is still empty. Then run `python3 "$setup_script" --dry-run` there.
It should list proposed changes and leave the directory empty.

From your project root, preview the changes without writing files.

```bash
python3 "$setup_script" --dry-run
```

Check the project path and proposed changes. When you're ready, apply them.

```bash
python3 "$setup_script"
```

Setup upgrades intact `Project Memory Requirement` sections from older versions,
including those that list the four memory files at the project root. It
preserves the text around the section. If the section contains custom edits,
appears twice, or has damaged or unknown version markers, setup stops before
writing and identifies the conflict. A literal `<!--` inside a Markdown code
span is safe to keep in your instructions.

### Share instructions with Claude Code

With `setup_script` set [as above](#manual-setup-script), list the agents
you use after `--agents`. This previews setup for all three.

```bash
python3 "$setup_script" --dry-run --agents codex,claude-code,opencode
```

Check which instruction files would change. To apply the changes, use
the same agent list without `--dry-run`.

```bash
python3 "$setup_script" --agents codex,claude-code,opencode
```

Codex and OpenCode use `AGENTS.md` directly. For Claude Code, setup creates a
root `CLAUDE.md` containing `@AGENTS.md`, or adds the relative import to the
existing `CLAUDE.md` or `.claude/CLAUDE.md`. Setup also reuses an import such
as `@docs/../AGENTS.md` that becomes active when it creates `docs/`. If this
would activate a duplicate import, both preview and apply stop before writing.
An import shown in a code example, including a multiline code span, stays an
example. If both Claude instruction files exist, setup asks you to resolve
which one should hold the import.

Apply checks the files again. If an editor changes or moves an `AGENTS.md`
that setup planned to leave unchanged, setup stops before writing the Claude
import. Review the current files and rerun the preview. Earlier file operations
may already have completed.

## Test the skill

From the source checkout, run the repository regression suite and the package smoke test.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p "test_*.py"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s project-memory/tests -p "test_*.py"
```

The suite includes regression cases for Claude imports through existing and
planned directories. The [regression properties](tests/REGRESSION_PROPERTIES.md)
explain the proof assumptions and link to counterexamples. To compare parser throughput
and repeat CLI latency against a separate original checkout, run
`python3 tests/benchmark_cli.py /path/to/original-checkout`.

Normal discovery includes the 12 checks in `tests/test_linux_metadata.py` on
Linux. They use synthetic files and standard-library ACL/xattr APIs, with no
Docker or extra Python packages required. Other platforms and filesystems
without the required ACL/xattr support report explicit skips. The group-change
check also requires a supplementary group different from the effective group.

Check all bundled scripts parse without writing bytecode into the repository:

```bash
PYTHONPYCACHEPREFIX=/tmp/project-memory-pycache python3 -m py_compile project-memory/scripts/*.py
```

## Metadata Hygiene

Memory files under `docs/` carry Project Memory Metadata v1 YAML frontmatter (title, doc_type, status, dates, tags, audience, related). `AGENTS.md` stays plain Markdown without frontmatter. The Markdown body remains the source of truth.

Metadata v1 intentionally supports only scalar `key: value` fields and indented
`- item` lists. Flow mappings, flow sequences, nested YAML, and other
unsupported frontmatter lines are rejected. Repair skips unsupported
frontmatter instead of silently converting or discarding it.
Repair and validation report unreadable UTF-8 per file, continue with the other
files, and return a nonzero exit status. Repair preserves the unreadable bytes.
Mapping colons require whitespace before a value; bare `key:` fields remain
supported. Lines such as `title:Roadmap` are rejected.

Quoted scalars support JSON-compatible double-quoted escapes and doubled single
quotes. Rendering quotes ambiguous scalar and list-item values; repair reparses
generated metadata and checks the values match before publishing it.
Whitespace-separated inline comments are recognized outside quoted values.
Scalar values remain strings, including quoted boolean, numeric, null and date
spellings. Anchors, aliases, tags, block scalars and unquoted collection or
mapping syntax are rejected in both fields and list items.

Unterminated frontmatter, repeated keys, list items following a scalar, and
changing list indentation are rejected without rewriting the affected file.
Setup checks paths and legacy frontmatter before writing. Migration publishes
the complete docs copy before removing the root copy; a removal failure leaves
both copies for manual reconciliation.

Setup and repair stage each complete file before publishing it. Failed staging
or publication preserves the previous destination. Existing ownership,
permission bits, ACLs and extended attributes are retained through descriptors
on macOS and Linux; failure to preserve metadata stops publication. Atomic
replacement creates a new inode, so hard-linked aliases retain their original
contents. Repair and AGENTS refresh carry the file version captured during
reading into publication and refuse detected intervening edits or replacements.
Changes detected during a read also stop that operation. These are per-file
guarantees, not a transaction across every file or a lock against concurrent writers. See the
[state transition reference](project-memory/references/state-transitions.md).

On macOS, copying metadata replaces the staging file's ACL exactly, clearing
inherited entries that are absent from the source. A source with no ACL remains
without one after replacement or migration.

If a file is published but its temporary hard link cannot be removed, repair
reports `PUBLISHED` with a cleanup warning and the retained temporary name;
setup also reports that publication occurred. Both return a nonzero exit status.
The destination is already saved. A migration keeps its legacy source in this
case, leaving both copies available for reconciliation.

From your project root, validate metadata with the Codex installation above.

```bash
python3 "$HOME/.agents/skills/project-memory/scripts/validate_metadata.py"
```

To repair metadata, run this separately. It can change files or create missing ones.

```bash
python3 "$HOME/.agents/skills/project-memory/scripts/repair_metadata.py"
```

Both scripts accept `--root /path/to/project` for a different project folder.
Add `--touch` to repair only if you want to refresh the `updated` date on
otherwise unchanged files.

## Repository layout

| Location | Contents |
| --- | --- |
| [project-memory/](project-memory/) | Installable skill, including the entrypoint, agent metadata, references, scripts, and package smoke test. |
| [tests/](tests/) | Repository regression tests and synthetic fixtures for legacy upgrades and agent handoffs. |
| [Agent smoke record](tests/AGENT_SMOKE_TESTS.md) | Handoff procedure, observed results, and measurement limits. |

Maintainer memory and completed plans stay local in `docs/` and `plans/`.

## Safety

Do not store secrets, credentials, API keys, private tokens, database dumps, or sensitive personal data in project memory files.

Metadata repair uses descriptor-relative no-follow operations when the runtime
exposes the required POSIX primitives. If those race-safe primitives are
unavailable, repair exits with an explicit error instead of falling back to an
unsafe path-based write.

## License

MIT. See `LICENSE`.
