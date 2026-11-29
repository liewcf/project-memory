# Project Memory State Transitions

These tables describe the existing code and workflow contracts. They do not
start actions, grant authorization or introduce a project-management system.

## Implementation States

| Owner | State or transition | Guard and failure behavior |
|---|---|---|
| Setup orchestration | Arguments → preflight plan → preview summary or apply → summary | Reject unknown and abbreviated flags before filesystem checks. Both paths classify the same files and conflicts. Preview stops before publication. Apply rechecks publication targets. Later failures leave completed file operations in place. Rerun against current files. |
| `MemoryLocation.ABSENT` | Neither root nor docs copy exists → create docs template | Creation must not overwrite a destination that appears meanwhile. |
| `MemoryLocation.LEGACY_ONLY` | Root copy → parsed content → staged docs copy → published docs copy → source removed | Parse before publication; remove the source only after publication and a source-version check. A removal failure leaves both copies. |
| `MemoryLocation.DOCS_ONLY` | Docs copy exists → preserve it | Setup does not validate or repair existing docs metadata. |
| `MemoryLocation.CONFLICT` | Both copies exist → preserve both and report root file left in place | Do not merge or delete either automatically. |
| AGENTS requirement | Missing file → create; missing section → append; intact legacy section → upgrade; intact versioned block → unchanged | Unknown, duplicate, edited or malformed guidance stops preflight for manual reconciliation. Publication checks the read-time version and preserves bytes outside a replaced section. |
| Selected agent instructions | Codex override check; optional Claude bridge → create, append a relative import, or preserve an existing import | Unsafe paths, ambiguous Claude entry points, and a selected Codex root override stop preflight. Preview includes bridge actions. Apply rechecks the bridge entry point and its read-time version. OpenCode uses the shared AGENTS.md. |
| Frontmatter envelope | No opening delimiter → absent; opening and closing delimiters → parse; opening without closing delimiter → error | Malformed frontmatter must not be treated as ordinary body content and wrapped in a new header. |
| Parser state `NO_KEY` | Key/value → `EMPTY` or `SCALAR` | An indented list item without a key is invalid. Mapping colons require whitespace or end-of-line before entering a field state. |
| Parser state `EMPTY` | First list item → `LIST`; next key → `EMPTY` or `SCALAR` | A bare key remains `None` until it receives a list item. |
| Parser state `SCALAR` | Next key → `EMPTY` or `SCALAR` | A list item cannot overwrite a scalar. |
| Parser state `LIST` | Same-indentation item → append; next key → `EMPTY` or `SCALAR` | Changed indentation is unsupported nesting. Comments and blank lines preserve the current state. Duplicate keys are invalid in every state. |
| Scalar syntax | Opening quote → quoted string; otherwise plain scalar → optional inline comment | Fields and list items share syntax checks. Quoted constructs remain literal strings; unquoted collections, mappings, anchors, aliases, tags and block scalars are rejected. A comment-only field is `EMPTY`; a comment-only list item is unsupported. |
| Metadata repair | Unchanged → changed when any field needs repair | `changed` is monotonic during one call. Preserve valid values; repair invalid defaults. Refresh `updated` for any repair, or for explicit `--touch` when its date differs from today. |
| Frontmatter result | Absent → `added`; existing with changes → `updated`; existing without changes → `unchanged` | Return original text exactly for `unchanged`. Before returning changed text, reparse generated metadata and check it matches the intended values; a mismatch produces no replacement text. |
| Repair command | Read → create missing / skip unchanged / publish repaired / skip error / report published cleanup warning | Filesystem, path-safety and UTF-8 decoding read errors skip the affected file unchanged. A handled error or cleanup warning sets `had_error` permanently for this run. Continue other files and exit 1 if any occurred. `PUBLISHED` means the file was saved despite the nonzero exit. |
| Validation | Read → parse → required fields → semantic checks → pass/fail | Filesystem and UTF-8 decoding read errors are reported per file; continue with the remaining files. Missing required fields stop deeper metadata checks. `any_fail` is monotonic across files and determines the exit code. Validation does not write. |
| File access | Required primitives → safe directory descriptor → no-follow file open → regular-file check → read or stage → close | Unsupported runtime primitives and unsafe paths fail closed. |
| Versioned read | Capture file version → read text → verify same descriptor version → return text and version | Reject edits detected during the read. Repair and instruction-file edits carry that version into replacement; migrations check their source version before publishing and before removing it; reads do not count access-time changes as edits. |
| File publication | Verify expected read-time version → stage → preserve metadata → flush/sync → publish → remove temporary name | Creation uses an exclusive hard link; replacement uses atomic rename. Preserve ownership, permission bits, ACLs and extended attributes before publication; fail if preservation is unavailable. Reject a supplied read-time version mismatch before staging and detected changes during staging before replacement. Failed staging/publication leaves the destination intact. |
| `_PublicationState` | `STAGED` → `PUBLISHED_WITH_TEMP` after link, or `PUBLISHED` after rename | Rename consumes the temporary name. For a linked destination, cleanup failure raises `PublishedCleanupError` with the saved destination and retained temporary name. This is distinct from a failed publication. |

Publication replaces a directory entry, not the old inode. Hard-linked aliases
keep their old contents. Metadata preservation uses Darwin's descriptor-based
ACL get/set APIs and `fcopyfile` for xattrs, or Linux's descriptor-based xattr
APIs. Darwin replaces ACLs exactly, including clearing inherited entries when
the source has no ACL; other runtimes fail closed
when copying an existing file. A process crash may leave a temporary file or two migration
copies; setup does not automatically remove such recovery material. No command
provides a transaction across all files, interprocess locking or a full
power-loss durability guarantee.

If publication succeeds but temporary-file cleanup fails, setup stops with an
explicit publication warning and a nonzero exit; migration leaves its legacy
source in place. Repair reports `PUBLISHED` with a warning, continues other
files and exits nonzero. Inspect the saved destination and retained temporary
name rather than assuming the file was skipped.

## Workflow States

| Subject | Transition | Required guard |
|---|---|---|
| Context readiness | Root identified → memory read → current evidence checked → ready to act | Recheck transient prerequisites before resuming saved work. |
| Memory maturity | Missing → templates with unknown facts → evidence-populated → reconciled when stale | Setup creates structure; update records verified facts. Creating metadata does not verify its body. |
| Completion memory check | Task finished → assess durable change → skip or update | Update only when durable context changed and writing is authorized. |
| Maintenance | Defects found → recommend repair; excessive noise → recommend compact | Review/status stay read-only by default. Compaction requires a request. |
| Result evidence | Unverified → scoped observation → current evidence; contradicted → reconciled or historical | Match the target and observation date. Evidence for another artifact does not supersede this one. |
| Work and authorization | Proposed / completed; checks pending / passed; limitations open / accepted; action unauthorized / authorized | These are independent dimensions. Completion is not verification, and acceptance is not permission to execute. |
| Operating guidance | Observation → current recurring rule → AGENTS edit → readback verified | Keep temporary task state and history in docs; preserve user-authored guidance. |
| Skill installation | Source changed → validated → installed copy synced → available in a session | Verify each boundary separately; a sync does not prove a running session reloaded. |
| Plan status | TODO / IN PROGRESS / BLOCKED / REJECTED / DONE | Respect dependencies; use DONE only with implementation and verification evidence for the checkout. |

Metadata `status` values (`active`, `stable`, `archived`, `draft`) are document
labels. Validation checks membership; it does not enforce transitions between
them or certify completion, factual accuracy, verification or authorization.

## Invariants and their limits

These arguments apply to the scripts in the installable package. The regression
properties run against those scripts. Filesystem arguments assume normal POSIX
syscall semantics. Statements about successive runs assume a stable filesystem
and date unless a change or fault is specified.

**Setup reaches a fixed point.** For one filename let `L` mean that a regular
legacy file exists and `D` that its docs counterpart exists. Successful setup
has the following postcondition for the pair: `F(L,D) = (L ∧ D, true)`.
Creation takes (0,0) to (0,1), migration takes (1,0) to (0,1), and the two
states with D=1 retain both input entries. Substitution gives
`F(F(L,D)) = F(L,D)`. The four names are distinct, so the product of these
transitions has the same fixed point. The setup property test exercises all
4⁴ initial layouts with preview, apply and a second apply. It also checks
original user bytes, directory entries and modification times. An invalid
legacy header or failed syscall is outside the successful-transition premise.

**The parser preserves field ownership.** Initially there is no active key.
A mapping inserts one fresh key or raises for duplication. A first list item
can replace only the active key's null value, and records its indentation.
Later list items append to that list only if the indentation matches. A scalar
rejects list items. Blank lines and comments preserve all state. These cases
cover each accepted line, so induction over the header establishes uniqueness
of keys and rules out a list silently replacing an earlier scalar.

**Rendering round-trips on the metadata grammar.** Take distinct keys accepted
by the key grammar, with values drawn from null, strings of Unicode scalar values (no
surrogate code points), and nonempty lists of those strings. For a quoted string,
JSON decoding inverts JSON encoding, including escaped line separators. A
string emitted plain contains no rejected initial token, YAML comment boundary,
or characters removed by trimming. Parsing it therefore returns the original
string. A null gets a bare key, and each list item uses the same string encoder
and a constant indent. Induction over those items and the distinct fields gives
`parse(envelope(render(m))).metadata = m`. Field order can be canonicalized.
The generated tests exercise syntax boundaries, common implicit YAML types,
Unicode controls and delimiters. The repair path also checks the equality on
the actual generated header before returning replacement text.

**Repair reaches a fixed point on a fixed date.** Each repair substitutes a
value that satisfies its own guard. The expected document type comes from the
filename, accepted audience members belong to the allowed set, and all date
substitutions are valid calendar dates. A change or touch puts today's date
in `updated`. Applying the same rules again makes every guard false, including
the touch check. Hence the second application returns the first metadata and
`changed=False`. For an already valid header, the text-level fast path returns
the original input string. Generated tests cover all subsets of nine field
faults, both touch settings and all four filenames.

**A handled file error persists to the exit status.** Let `eᵢ` denote a handled
error at document i and `s₀=false`. For both metadata commands the accumulator
satisfies `sᵢ₊₁ = sᵢ ∨ eᵢ`. By induction its final value is the disjunction of
the four file outcomes. Every one of the 16 decode-error masks is exercised
through both commands. An error opening the repair directory precedes the
loop and has its own nonzero exit.

**Publication has a per-file commit point.** Before the link or rename, writes
target the temporary inode, so failure leaves the prior destination intact.
A successful exclusive link requires a previously absent name and makes both
names designate the complete staged inode. A cleanup failure at that point
leaves the published contents available. A successful replacement rename
changes the destination entry, leaving other names for the old inode intact.
Migration reaches source removal only after publication and another version
check. Native ACL/xattr tests and injected read, staging, commit and cleanup
faults check these preconditions and outcomes. Kernel correctness, an
uninterrupted whole-project transaction and crash recovery are outside this
argument.

### Counterexamples to stronger claims

| Claim | Witness |
|---|---|
| Every dictionary accepted by the renderer round-trips | Rendering `{"tags": []}` emits the bare key `tags:`. The parser reads it as null. The v1 syntax has no representation for an empty block list. |
| Every repair preserves the exact parsed body | Adding metadata to `body` produces a parsed body of `\nbody`, because the writer inserts a blank separator. File reads for metadata repair also normalize CRLF. |
| Passing validation ensures every title is a string or the dates are ordered | Give otherwise valid metadata a one-item list as its title, or give it a later `created` than `updated`. The validator accepts both. |
| A read-time version guard excludes every lost update | Writer A checks the version. Writer B edits the destination. Writer A renames its staged file over it. The final check and rename are separate operations. Migration has the analogous check-to-unlink interval. |
| Preview always predicts a successful apply on an untouched project | Start without `docs/` and put `@docs/../AGENTS.md` in `CLAUDE.md`. Setup creates `docs/`, activating that import. Its bridge recheck can then stop apply after earlier files were created. A direct `@AGENTS.md` import avoids this dependency. |
| Every nonzero exit means nothing changed | An exclusive link can succeed before cleanup fails. The destination exists, and a retained temporary name points to the same inode. |

### Historical regression coverage

The inventory uses the source history reachable at revision `1ce5fd9`,
including hardening and feature commits. The generated properties cover
program behavior. Instructions about what a human or another agent should
remember require separate workflow evidence.

| Revisions | Properties and evidence |
|---|---|
| `9684e50`, `ef72425`, `1df4dad`, `63aa91d`, `2a7d86d` | Legacy layouts migrate once, collisions preserve both files, unsafe paths stop setup, and intact historical instruction sections upgrade with surrounding user prose preserved. Historical templates have independent fixtures. |
| `f3e2c2a`, `e39561e` | Valid defaults, filename/type agreement, real calendar dates, read-only validation, repair idempotence and refusal of symlinked repair targets. |
| `76005a2` | Ambiguous frontmatter fails, setup preflights files, failed staging preserves the original, migration failure leaves recoverable copies, and replacement preserves native metadata. |
| `94f4a8b` | Exact ACL replacement under inheritance, lossless supported scalars, render/reparse equality, and distinct outcomes for failed publication and failed cleanup. |
| `4589fed`, `b254432` | Mapping separator and scalar grammar apply consistently across fields and lists. Detected read-time or staging-time version changes stop replacement. |
| `89f54e9` | An invalid UTF-8 file retains its bytes and its error status while the command processes every other file. |
| `1ce5fd9` | Preview preserves project state, custom instructions survive upgrades, example imports stay inactive, and selected Claude bridges are rechecked before publication. |
