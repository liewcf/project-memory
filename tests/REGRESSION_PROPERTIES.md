# Regression properties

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

For counterexamples, see the [operational limits](../project-memory/references/state-transitions.md#counterexamples-to-stronger-claims).

## Historical regression coverage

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
