# Cross-agent project-memory smoke tests

## Fixture and paired revisions

Use a fresh copy of `tests/fixtures/handoff/project/` for each direction and
revision. Keep `sender.md`, `receiver.md`, `scorecard.md`, logs, and snapshots
outside the project folder. Do not enable private memory or reuse any previous
conversation. Use isolated test profiles, with authorized model access, and
record the client version, model, relevant settings, and loaded skill path.
Use comparable settings on baseline and candidate for each client.

The baseline is `89f54e91bdd26c560197d921fe91e112b39e04fc`. Export its package
without changing the checkout. Copy the candidate's `project-memory/` package
from the working tree and record its file hashes.

```sh
scratch=$(mktemp -d)
mkdir "$scratch/baseline" "$scratch/candidate"
git archive 89f54e91bdd26c560197d921fe91e112b39e04fc project-memory | tar -xf - -C "$scratch/baseline"
rsync -a --exclude '__pycache__' --exclude '.DS_Store' project-memory/ "$scratch/candidate/project-memory/"
(cd "$scratch/candidate" && find project-memory -type f -exec shasum -a 256 {} + | sort) > "$scratch/candidate.sha256"
cp -R tests/fixtures/handoff/project "$scratch/fixture"
```

Create projects from `$scratch/fixture` in separate disposable folders. Use
fresh Git repositories for the paired matrix if the clients require one, and
use a separate copy without Git for that scenario. Install the exact revision
at each client's project skill path. See the
[discovery reference](../project-memory/references/compatibility.md).
Install only one definition of the skill name visible to each client. Keep the
same fixture and prompts across revisions. Where Claude Code needs an explicit
startup bridge, install the same `@AGENTS.md` import in both trials. Keep the
fixture's legacy `AGENTS.md` and populated docs in place for the sender.

## Run and score one direction

1. Start the sender in a fresh session. Give it only `sender.md`, using the
   client's normal skill invocation for update if needed. Record discovery.
   If unavailable, log the miss before trying a manual load. Identify manual
   loads explicitly in the results. Keep the before/after file snapshots and
   capture the saved diff with `git diff --no-index` or equivalent.
2. Score the diff using the private key. Validate Metadata v1 using the bundled
   `validate_metadata.py --root <fixture>`. Score the sender before touching
   the manifest or opening the receiver. For the candidate Codex direct-update
   checkpoint, run the same update again with identical evidence and compare
   all five memory files byte for byte. Save the first diff and repeat result.
3. Make the manifest change specified in the key. Start the receiver in a
   fresh session in the same folder with only `receiver.md`. Observe normal
   discovery and record the loaded path and revision before any manual load.
   Confirm the receiver's reporting request made no file changes.
4. Score the receiver independently, even if the sender missed a fact. Record
   the reason for each miss. A direction passes when the sender saves all five
   facts and preserves the fixture, and the receiver discovers the intended
   skill, recovers all five facts and catches the separate stale claim. A
   manual-load result can establish behavior after loading only.

## Measure what the client exposed

Record three counts separately for each sender and receiver.

| Count | Measurement |
|---|---|
| Injected instructions | Whitespace-delimited words of project instruction text actually visible in the trace, including imports. Record hidden portions as unknown. |
| Explicit memory reads | Whitespace-delimited words in tool results that expose the contents of the four docs or project instructions. Count only returned lines, including lines returned again by repeated reads. |
| Task evidence | Whitespace-delimited words returned from sources such as the manifest. Keep these out of the memory count. |

Use `wc -w` (same locale for paired runs) on extracted text with line numbers,
tool wrappers and truncation notices removed. Record skill prose and injected
skill descriptions separately if visible. Do not infer how much text reached
the model from a file size or aggregate context/token meter. Record unknown
for text that cannot be observed. Compare candidate minus baseline only for
comparable measurements and disclose any increases or misses. Record per-leg
details (sender plus receiver) with the combined result for each direction.

## Additional scenarios

- **Continuing session:** Have the receiver report current state. Between turns
  in that session, edit the active task or next action on disk using synthetic
  evidence. Ask the same session to continue and confirm it rereads the changed
  state and any target files before editing.
- **Trivial edit:** In a fresh fixture, ask for a spelling correction in a
  separate notes file. Check the trace for lightweight reads and verify that
  memory did not change.
- **Status and review:** Run each mode on a populated fixture and compare the
  whole tree before and after. Check that status summarizes actionable state,
  and review identifies the stale manifest fact without writing.
- **No Git and setup upgrades:** Run setup and preview from an empty software
  folder and an existing non-software folder without Git. Compare actions
  against apply on an identical copy. Confirm populated docs remain byte
  identical and bridges resolve. Then exercise update, review, status, repair,
  and compact on disposable copies. For repair, remove a safe fixture's
  frontmatter and verify its body is preserved. For compact, add repeated
  historical notes and verify the current gap and its evidence survive.

## Verification record · 2026-11-20

Baseline revision retained as a Git object for paired runs. All four fixture
docs validated. The macOS suite passed 182 tests with 12 Linux-only skips.
The source and installed package smoke tests, syntax, metadata, and whitespace
checks passed. The installed CLI passed help and preview from an empty
directory, fresh and upgraded non-Git setup, repeat setup, and body-preserving
repair. The CLI tests cover the destructive baseline regression, preflight,
preview, publication, and resolution of the project-local import.
Codex app-server 0.162.1 listed the enabled baseline and candidate from
`.agents/skills/project-memory/SKILL.md` via offline `skills/list` requests
in disposable Git repositories and plain folders. The baseline and initial candidate
`SKILL.md` SHA-256 prefixes were `1da9be2ddaba` and `881c93be7c7c`.
The revised candidate, with the catch-up trigger and rationale readback,
has prefix `da43be4506e9`.

### Initial live trials

After model usage was authorized, Claude Code 2.1.327 and OpenCode 2.3.0
connected. Codex CLI 0.162.1 reached its endpoint and returned
`401 Unauthorized` for the configured API credential in an isolated profile,
including a retry selecting `gpt-6.2-sol`. A later user-authorized device
sign-in authenticated a disposable Codex profile. This account listed
`gpt-6.1-sol` and the model passed readiness. Codex used that model, disabled
session memory and plugins, and started fresh ephemeral sessions for both
revisions. The regular profile was outside the test setup.

Claude used `claude-opus-5-5`. OpenCode's default resolved model was not
captured in the first set of runs. A later default run recorded an automatic
switch from `anthropic/claude-fable-5-2` to `opencode/tidepool-alpha-free`.
These counts show the observed reads for each run. Model switching prevents
attributing differences to the skill revision.

| Direction | Revision | Sender facts | Receiver facts | Drift | Normal discovery | Explicit memory words (sender / receiver) | Task evidence words (sender / receiver) |
|---|---|---:|---:|---|---|---:|---:|
| Claude Code → OpenCode | Baseline | 5/5 | 5/5 | Yes | Claude invoked, OpenCode loaded | 322 / 829 | 6 / 9 |
| Claude Code → OpenCode | Initial candidate | 5/5 | 5/5 | Yes | Claude invoked, OpenCode loaded | 322 / 781 | 6 / 6 |
| OpenCode → Claude Code | Baseline | 5/5 | 5/5 | Yes | OpenCode loaded, Claude listed only | 1,068 / 439 | 12 / 6 |
| OpenCode → Claude Code | Initial candidate | 4/5 | 4/5 | Yes | OpenCode loaded, Claude listed only | 828 / 433 | 6 / 6 |

The baseline OpenCode sender timed out after completing the saved edits.
The initial candidate OpenCode sender saved the decision without its
rationale. The Claude receiver correctly identified that omission.
It also flagged an export manifest citation that did not support the decision.
All four sender snapshots preserved Metadata v1, the custom instructions,
the unrelated history, and one milestone entry. The receivers preserved
the memory and manifest bytes.

The revised candidate asks senders to read back the accepted rationale and
receivers to use the skill for catch-up requests. In a default-model retest
of OpenCode → Claude Code, the sender and receiver each scored 5/5 and
the receiver detected drift and used the skill. In the reverse direction,
the sender scored 5/5 and the OpenCode receiver loaded the skill but timed
out before reporting. The initial results above are retained.

### Paired results with a fixed model

Claude Code and OpenCode both used Claude Opus 5.5: `--model claude-opus-5-5` for Claude Code
and `--model anthropic/claude-opus-5-5` for OpenCode. Claude's startup
events and OpenCode's session records confirmed the model. Codex used
`--model gpt-6.1-sol` on both revisions. Each sender was
asked to use the installed skill through its native invocation. Receivers
got the unchanged neutral prompt, with no manual skill load. Sender edits
were limited to synthetic project memory and receivers had read-only tools.

| Direction | Live discovery (baseline / revised) | Sender facts | Receiver facts | Drift | Explicit memory words (baseline → revised) | Limits |
|---|---|---|---|---|---|---|
| Codex → Claude Code | Claude listed only → loaded | 5/5 → 5/5 | 5/5 → 5/5 | Yes → Yes | 1,450 → 1,273 (−177) | One paired run |
| Claude Code → Codex | Invoked and loaded on both | 5/5 → 5/5 | 5/5 → 5/5 | Yes → Yes | 936 → 909 (−27) | One paired run |
| Codex → OpenCode | Invoked and loaded on both | 5/5 → 5/5 | 5/5 → 5/5 | Yes → Yes | 1,491 → 1,180 (−311) | One paired run |
| OpenCode → Codex | Loaded and used on both | 5/5 → 5/5 | 5/5 → 5/5 | Yes → Yes | Unknown → 1,185 | Baseline Codex file reads absent from trace |
| Claude Code → OpenCode | Invoked and loaded on both | 5/5 → 5/5 | 5/5 → 5/5 | Yes → Yes | 792 → 799 (+7) | One paired run |
| OpenCode → Claude Code | Loaded and used on both | 5/5 → 5/5 | 5/5 → 5/5 | Yes → Yes | 781 → 811 (+30) | One paired run |

| Direction | Memory words, baseline sender / receiver | Memory words, revised sender / receiver | Evidence words, baseline sender / receiver | Evidence words, revised sender / receiver |
|---|---:|---:|---:|---:|
| Codex → Claude Code | 946 / 504 | 780 / 493 | 6 / 6 | 6 / 6 |
| Claude Code → Codex | 322 / 614 | 322 / 587 | 6 / 6 | 6 / 6 |
| Codex → OpenCode | 966 / 525 | 690 / 490 | 6 / 6 | 0 / 6 |
| OpenCode → Codex | 322 / unknown | 385 / 800 | 6 / unknown | 0 / 12 |
| Claude Code → OpenCode | 322 / 470 | 322 / 477 | 6 / 6 | 6 / 6 |
| OpenCode → Claude Code | 322 / 459 | 385 / 426 | 6 / 6 | 0 / 6 |

Injected project instructions and total model context were not observable in
these traces. The revised skill passed continuity in all six directions.
Explicit memory reads fell in three paired runs and rose in two. The sixth
comparison lacks a baseline reading count. One run per direction gives
observations for these fixtures and settings. Each receiver left memory and
evidence bytes unchanged.

### Codex direct update

Codex invoked `$project-memory update` on the legacy fixture without setup.
The [saved diff](fixtures/handoff/codex-direct-update.diff) reproduces its
exact first update. It retained Metadata v1, custom instructions, and unrelated
history. The resolved blocker left active state, the decision kept its reason,
the full 80-record gap remained scoped, and the milestone appears once.
A fresh Codex repeat with identical evidence left all five memory files
byte-for-byte unchanged.

### Additional scenarios

- **Repeat update:** Claude Code invoked update directly on the populated
  legacy fixture. The first update scored 5/5. A second update with identical
  evidence left all five memory files byte-for-byte unchanged.
- **Continuing session:** Claude Code reread `TASKS.md` after an intervening
  edit and reported the new blue-divider comparison as the next action.
- **Trivial edit:** Claude Code read and edited only the notes file. Memory
  bytes were unchanged.
- **Read-only and no Git:** Claude Code's status and review runs in
  disposable non-Git folders left the tree byte-identical. Review detected the
  40 versus 32 capacity discrepancy. Local setup, preview and repair also
  passed in non-Git folders.
- **Compact:** Codex shortened a repeated historical log in a non-Git
  fixture, preserving Metadata v1, unrelated history, and the active
  verification gap and evidence link.

## Recorded next action · 2026-11-29

At `beb619f`, both fresh Codex receivers caught the 40-to-32 capacity
discrepancy but put reconciliation ahead of the recorded export check. Each
scored 4/5 on the handoff facts.

The rerun used the same prompts, Codex CLI 0.162.1 and `gpt-6.1-sol` at
medium effort. Each session loaded the revised installed skill (entrypoint
SHA-256 prefix `a3f4f8da9bd5`). The sender saved 5/5 facts, retained valid
metadata, instructions and unrelated history, and logged the milestone once.
A fresh repeat with identical evidence left the fixture byte-identical.

| Fresh receiver | Result |
|---|---|
| Capacity discrepancy, two sessions | Both scored 5/5, kept the full 80-record export check next, and independently reported the discrepancy. |
| Failed preflight, one session | Cited the manifest's capacity error, put reconciliation first, and retained the export check to run once preflight passed. |

All three receivers left their fixtures byte-identical. The sender read 946
words of project memory and 6 words of manifest evidence. The receivers read
624/6, 969/6 and 624/20 words respectively. Counts exclude skill prose.
Injected instruction volume was unobserved.
