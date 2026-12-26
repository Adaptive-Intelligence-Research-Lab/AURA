---
name: review-change
description: Review an AURA diff as a sceptical senior engineer before it becomes a PR. Use after check.py passes, ideally in a fresh agent or session that did not write the code.
---

# Review a change

Assume the diff has a bug and find it. Start from the diff and the task file, not
from the author's explanation: `git diff origin/develop...HEAD`.

Ask in this order, and stop at the first serious problem:

1. **Goal.** Does this do what "Done when" says? Is anything in the diff unrelated?
2. **Proof.** Would each new test fail if the change were reverted? Revert it and see.
3. **Root cause.** Does the fix remove the cause, or guard a symptom?
4. **Concurrency.** For each `await`, what can change before it returns?
5. **Failure.** What happens on an exception, a timeout, a cancel or a shutdown?
   Is state left consistent, and is exactly one event published?
6. **Size.** What can be deleted? Wrappers with one caller, unused options and
   code for later all go.
7. **Gate.** Did the diff touch a test, `scripts/check.py`, `.githooks/` or CI in
   a way that makes passing easier? That needs Nobi's approval.

Report only what you can support: `file:line`, the input that breaks it, and what
happens. Say "no findings" when there are none. Do not invent style nits.

The author fixes each real finding and reruns the gate. Two rounds is the limit.
After that, give Nobi the open disagreement.
