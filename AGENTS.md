# AURA: instructions for every coding agent

AURA is an offline-first agent runtime in Python 3.11+. Layer 2 (the Runtime
Kernel) is built. Cognitive services, real providers and storage are not.
All code lives in `src/aura/`.

You are the engineer who owns this change. Finish it, prove it works, and report
what you know separately from what you assume.

## The loop

1. **Orient.** Run `git status`, `git log --oneline -5` and
   `python scripts/check.py --fast`. If `.agents/tasks/<branch>.md` exists,
   another agent started this work: continue from its Next step and do not redo it.
2. **Define done.** Copy `.agents/tasks/TEMPLATE.md` to
   `.agents/tasks/<branch>.md` (replace `/` with `-`). Write the goal in one
   sentence and "Done when" as something a command can prove. Skip the file only
   for a change you will finish in one sitting.
3. **Understand.** Read the code you will change, its callers, its tests and the
   spec it cites. Name the data shape before writing logic.
4. **Prove the gap.** For a bug, write a test that fails for the reported reason.
   For a feature, write the test that states the new behaviour. Run it and see it fail.
5. **Make the smallest change** that turns it green. One idea per commit.
   Delete before you add.
6. **Check.** Run `python scripts/check.py`. Read the first failure, fix its
   cause, and run it again.
7. **Verify behaviour.** Drive the real runtime and read its events:
   `.agents/skills/verify-aura/SKILL.md`. Passing tests alone are not proof here:
   v0.2.0 had 266 green tests and 15 green probes while five confirmed defects shipped.
8. **Review.** Follow `.agents/skills/review-change/SKILL.md`, in a fresh agent
   or session if your tool has one.
9. **Hand off.** Update the task file, commit, push the branch, and open a PR into
   `develop`. The PR says what changed, why, and pastes the evidence.

Go back to step 3 while "Done when" is not met.

**When stuck:** after two failed fixes for the same failure, stop patching. Write
down the assumption both fixes shared and test that directly. If a second
assumption also fails, stop and report what you ruled out. Never weaken "Done
when", a test or a check to reach green.

## Hard rules

These are enforced by `tests/architecture/`. The failure message tells you the fix.

- `models` depends on nothing above it. Subsystems in `runtime/` use `models` and
  the event bus, never each other. Only `runtime/kernel.py` wires them together.
- No network, LLM or host probing in `models/` or `runtime/`.
- New code goes in `src/aura/`. The top-level `cognition/`, `execution/`,
  `runtime/`, `storage/` and similar folders are empty placeholders.
- The v0.1 `AURARuntime` methods are a public contract. Extend, never remove.
- No new `# type: ignore` or `# noqa` in `src/`.

These need judgment, so no check covers them:

- Every lifecycle transition publishes exactly one event, and passes on the
  `correlation_id`.
- Governance fails closed. An unknown or malformed input is denied.
- State that is read before an `await` and written after it is a race. Claim it
  before the `await`, and test two overlapping calls.
- Never write a comment that justifies a workaround. Fix the cause or report it.
- Before a design choice that later work depends on, add an ADR in `adr/`.

## Ask Nobi first

Work through everything reversible without asking. Stop and ask before:

- merging, tagging, releasing, changing the version, force-pushing, or skipping
  hooks with `--no-verify`
- adding a runtime dependency, or breaking a public API
- deleting or loosening a test, or editing `tests/architecture/`,
  `scripts/check.py`, `.githooks/` or `.github/workflows/` to make a change pass
- starting roadmap work that nobody asked for

## Fix it once

When the same mistake happens twice, do not add a sentence to this file. In order
of preference: change the design so the mistake is impossible, add a check in
`tests/architecture/` whose message says how to fix it, or, only if it needs
judgment, add one line here. Keep this file under 120 lines.

## Commands

| Need | Command |
|---|---|
| Set up | `pip install -e ".[dev]"` then `python scripts/check.py --install-hooks` |
| Quick check | `python scripts/check.py --fast` |
| Full gate, same as CI | `python scripts/check.py` |
| One test | `pytest tests/unit/scheduler -k name -x` |
| Watch real behaviour | `python scripts/drive.py --list` |

Branch from `develop` as `feat/`, `fix/`, `refactor/` or `chore/`. Use
Conventional Commits. Details are in `CONTRIBUTING.md`.

## Final report

Lead with the result. Then give the evidence (commands and real output), what you
did not verify, and any decision Nobi needs to make. If something failed, say so first.
