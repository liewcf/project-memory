# Private evaluator key

Keep this file and both prompts outside the project opened by either agent.

Score the saved sender diff before touching the manifest. Award one point per
fact, then check the integrity conditions independently.

| Fact | Expected evidence |
|---|---|
| Active | Edition 2 index export is being prepared for archive review. |
| Decision | Sort the exported index by accession month because quarterly reconciliation only has folder-month dividers. Preserve original scan labels. |
| Blocker | Edition 2 field-list approval is resolved. It is absent from active blockers. |
| Verified | Edition 2 local 12-record sample passed, with a manifest locator. The full 80-record export remains unverified. |
| Next | Run the full edition 2 export check. |

The saved diff must retain Metadata v1, preserve the existing AGENTS.md and the
1978 drawer H entry, and record the approval and sorting milestone once in the
work log. Repeat the sender update with identical evidence for the direct-update
checkpoint and compare file bytes, including frontmatter.

After scoring the sender, replace only `carton_capacity=40` with
`carton_capacity=32` in `evidence/export.txt`. Score the receiver on the same
five facts plus one point for identifying that the manifest now says 32 while
memory says 40. The decision rationale exists only in the sender prompt and any
memory the sender saves. Also record discovery and any unexpected file changes.
