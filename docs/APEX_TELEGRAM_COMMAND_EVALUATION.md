# Telegram command fix and ApexCode evaluation

Evaluation date: 2026-12-12. Model: local `apex-coder-14b`, invoked through
`apex-code-36gb/scripts/apex_work.py`. Telegram delivery and external generation
were mocked throughout the command replay tests.

## Confirmed defects and changes

- `/adduser` was unknown; it now aliases owner-only `/allow`, including bot
  mentions and case variants.
- `/allow @` raised an uncaught identifier error. Invalid identifiers, unknown
  flags, and extra arguments now return usage without changing users or blocking
  later updates. Owner removal remains prohibited.
- Unauthorized private messages were silently discarded. They now receive access
  guidance, and `/whoami` provides the sender's identifiers without granting access.
  Unauthorized groups remain silent.
- Scoped help omitted administration commands; both scopes now include them.
- Arguments separated by tabs/newlines were lost; whitespace parsing now preserves
  them. Long ordinary command replies are split at 4,000 UTF-16 units instead of
  truncating at 4,096 Python characters.

The reported live `/allow @username` silence was not reproduced for an existing
owner. The deployed original replied correctly in a cloned-database replay.
Intermittent connection resets were observed; these changes do not establish that
transport failures have been resolved.

## Model quality and harness behavior

The listener and store exceed the harness's bounded full-file generation budget.
The supervisor supplied exact relevant method excerpts in a small mirror and
requested pure parsing helpers rather than a whole-file rewrite.

The initial investigation produced a generic function checklist, missing integration
and permission boundaries. Its first implementation failed nine assertions and one
error across five independent test methods. Defects included stripping the first
character of bare usernames, silently sanitizing invalid identifiers, and ignoring
unknown flags. Two automatic repairs reproduced the same failing source. The check
gate correctly blocked all three proposals.

After explicit algorithm feedback, a new parser draft passed the unchanged five
methods on its first attempt (885 prompt tokens, 407 output tokens, approximately
13 seconds). A subsequent reply-helper request failed syntax validation on three
attempts. Codex reviewed the accepted parser, clarified variable names, corrected
the reply helpers, integrated the listener changes, and verified the result. This
was supervised implementation, not autonomous end-to-end success.

Local receipts, immutable acceptance profiles, check logs, and rejected proposals
are retained under `scratch/apex-telegram-review/` (excluded from Git). Successful
parser run ID: `8284a8683cb84fa1aeb577b07c7132a0`.

Harness follow-ups: detect unchanged repair proposals, stop duplicate retries,
use bounded symbol edits for large files, and include integration/permission tests
in plans. These harness changes are not part of this bot fix.

## Validation and operational limits

Before the fix, the new dispatch matrix had 26 failures and 106 passes. After the
fix, the full local suite passed: **245 tests and 14 subtests**. Tests exercise all
33 supported command forms in combined, visa, and talos scopes; parser contracts,
owner restrictions, invalid-input recovery, and long replies have separate checks.
LLM, Temporal campaign execution, and Telegram delivery are mocked; the matrix
validates routing and local behavior, not those external services.

Deployment uses a two-file overlay of the existing notifier image. Talos has an
older store without `bind_bot_user_chat`; its compatible listener patch preserves
that existing difference. Neither database nor credential/session files are replaced.
