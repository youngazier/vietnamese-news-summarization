# Single-terminal factory workflow

**Date** 2026-11-30 · **Branch** `master` · [Factory spec](../specs/factory.md)

## Goal

Reduce routine handoffs and model assignments while retaining independent review, local fast-forward merges and recovery.

## Changes

The main thread owns the spec and decision. Autonomous and backlog jobs go directly to a Sol builder when the task is clear. Collaborative planning waits for the user's build instruction. Each version 2 round records the roles required for that candidate and gets one automatic repair per cycle. The dashboard and the read-only evidence check use that selection. Existing jobs retain their original four-reviewer contract.

## Verification

- `python3 -B -m unittest discover -s factory/tests -v` passed seven tests with disposable Git repositories. They covered a code-only fast-forward, recovering a missing specialist report, stale decisions and reports, invalid routing, incomplete checks, human approval evidence and legacy review requirements.
- A local Chromium fixture verified new and old jobs side by side, polling, review chips, links to completed reports, decision viewing and cleanup status.
- An independent Codex session exercised `$factory plan` on a temporary README task. It created a spec, recorded the verified base and worktree, and waited with no builder or candidate.
- The skill validator, local links and anchors, role TOML parsing, Ruff lint and formatting passed. Build and review verdicts in the merge fixtures were synthetic. Live end-to-end quota usage was not measured.
