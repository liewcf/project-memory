# Agent discovery and instruction bridges

Use the same project-memory package revision in each agent. Copy the whole
`project-memory/` directory, including `references/` and `scripts/`, from a
single checkout or release. Record the commit or release and, for a local
candidate, the content hashes. After loading the skill, verify the resolved
`SKILL.md` path in its tool output or session log and compare that file with
the intended copy. For example, run
`shasum -a 256 /resolved/project-memory/SKILL.md` in the installation environment.
If the surface hides the resolved path, record it as unknown. Avoid duplicate
installations of the same skill name during a comparison.

## Vendor-documented discovery

Paths below are relative to the project root or to the current user's home.
Start a new session at the project root after installing.

| Agent | Project skill path | User skill path | Invocation | Shared instructions |
|---|---|---|---|---|
| Codex | `.agents/skills/project-memory/` | `~/.agents/skills/project-memory/` | Select the skill or use `$project-memory update`. | Codex reads global guidance, then project guidance from root to working directory. At a given level, `AGENTS.override.md` takes precedence over `AGENTS.md`, followed by configured fallback names. |
| Claude Code | `.claude/skills/project-memory/` | `~/.claude/skills/project-memory/` | `/project-memory update` or ask Claude to use the skill. | `CLAUDE.md` and local instructions are loaded from ancestors at startup and lower directories as needed. A relative import resolves from the Claude instruction file. Direct `AGENTS.md` discovery depends on version, instructions settings, and whether Claude instruction files are present. |
| OpenCode | `.agents/skills/project-memory/` (also `.opencode/skills/` and `.claude/skills/`) | `~/.agents/skills/project-memory/` (also `~/.config/opencode/skills/` and `~/.claude/skills/`) | Mention `@project-memory` or load `project-memory` through the skill tool. | OpenCode combines `AGENTS.md` guidance from global and project levels. In a directory, `AGENTS.md` takes precedence over its `CLAUDE.md` fallback. |

- Codex can list duplicate skill names. Confirm the selected path. [Build skills](https://developers.openai.com/codex/skills) · [Custom instructions with AGENTS.md](https://developers.openai.com/codex/guides/agents-md)
- Claude Code prioritizes enterprise skills over personal skills and personal
  skills over project skills with the same name. Check loaded instruction files
  with `/memory`. [Skills](https://code.claude.com/docs/en/skills) · [Project memory](https://code.claude.com/docs/en/memory)
- OpenCode applies discovery precedence across compatible sources, native sources,
  and explicit config. Check permissions, duplicate definitions, and the
  skill tool's resolved base directory. [Skills](https://opencode.ai/docs/skills/) · [Instructions](https://opencode.ai/docs/instructions/)

## Enable the project-local bridge

Set the script path for the skill you installed. This example uses the
Codex user directory. For a different installation, adjust the path first.

```sh
setup_script="$HOME/.agents/skills/project-memory/scripts/setup_project_memory.py"
```

For an installation of uncertain age, check the exact script in an empty
disposable directory first. Run it with `--help`, confirm the help lists
`--dry-run` and the directory is still empty, then run it with `--dry-run`
and confirm the directory stays empty. Older scripts can apply setup when
given an unknown flag.

From the project root, preview the changes for all three agents.

```sh
python3 "$setup_script" --dry-run --agents codex,claude-code,opencode
```

Check the project path and the files listed. When you're ready, apply the changes.

```sh
python3 "$setup_script" --agents codex,claude-code,opencode
```

With no selection, setup handles the shared `AGENTS.md` and memory docs.
Selecting `codex` detects a root `AGENTS.override.md` that can shadow shared
guidance. Selecting `opencode` uses the same `AGENTS.md`.
Selecting `claude-code` creates a root `CLAUDE.md` with `@AGENTS.md`, or
adds the equivalent relative import to the sole existing
`CLAUDE.md` or `.claude/CLAUDE.md`. Setup preserves existing content and
reuses a valid existing import. If both entry points exist, setup reports
the ambiguity for manual reconciliation. Check ancestor instructions,
`CLAUDE.local.md`, custom configuration, trust and managed policies in the
agent when discovery differs. Setup operates on the selected project paths.
The bridge imports shared guidance only. Agents read the memory docs as needed.

## Verification

Vendor documentation establishes the expected paths above. Local bridge tests
verify the files and resolved import target. Codex app-server 0.162.1
discovered the baseline and initial candidate in offline `skills/list` checks.
On 2026-11-20 the revised package passed live handoffs in both directions
between each pair of Codex CLI 0.162.1, Claude Code 2.1.327, and OpenCode
2.3.0 using the documented fixture and project skill paths. The source repository records the model settings, observed
reads, and trace limitations in `tests/AGENT_SMOKE_TESTS.md`.
