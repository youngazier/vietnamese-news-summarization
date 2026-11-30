# Implementation logs

One file per milestone, named `YYYY-MM-DD-short-topic.md` (date the milestone finished). Logs are history: don't rewrite old ones; if something later changes, note it in the relevant spec and the newer log. Logs are never moved to `archived/`.

| Date | Log |
| --- | --- |
| 2026-10-14 | [Day 2 — database to REST](2026-10-14-day-2-database-to-rest.md) |
| 2026-10-14 | [Day 3 — RSS collection and dedup](2026-10-14-day-3-rss-collection.md) |
| 2026-10-15 | [Day 4 — text extraction](2026-10-15-day-4-text-extraction.md) |
| 2026-10-15 | [Day 5 — ViT5 and Gemini](2026-10-15-day-5-vit5-gemini.md) |
| 2026-10-15 | [Day 6 — review and persistence](2026-10-15-day-6-review-persistence.md) |
| 2026-10-15 | [Day 7 — worker and jobs](2026-10-15-day-7-worker-jobs.md) |
| 2026-10-27 | [Day 8 — frontend reader](2026-10-27-day-8-frontend-reader.md) |
| 2026-11-07 | [Auto-approved summaries, extraction/AI enabled](2026-11-07-auto-approve-summaries.md) |
| 2026-11-08 | [Article images](2026-11-08-article-images.md) |
| 2026-11-25 | [Ingestion refactor](2026-11-25-refactor-ingestion.md) |
| 2026-11-26 | [Cleanup and CI](2026-11-26-cleanup-and-ci.md) |
| 2026-11-26 | [Review publication gate](2026-11-26-review-gate.md) |
| 2026-11-26 | [MVP runtime verification](2026-11-26-mvp-runtime-verification.md) |
| 2026-11-26 | [Paragraph-preserving extraction and quality gate](2026-11-26-text-quality-gate.md) |
| 2026-11-26 | [Provisional Priority 1 evaluation baseline](2026-11-26-evaluation-baseline.md) |
| 2026-11-27 | [RSS description and approved AI summary display](2026-11-27-rss-summary-display.md) |
| 2026-11-30 | [Codex software factory](2026-11-30-codex-software-factory.md) |
| 2026-11-30 | [Direct Git and per-job factory state](2026-11-30-factory-direct-git.md) |
| 2026-11-30 | [Quiz and puzzle quality gate](2026-11-30-quiz-puzzle-gate.md) |
| 2026-11-30 | [Single-terminal factory workflow](2026-11-30-lean-factory.md) |
| 2026-11-30 | [Vietnamese source sentence preparation](2026-11-30-vietnamese-sentence-preparation.md) |

## Template

```markdown
# <Milestone title>

**Date:** YYYY-MM-DD · **Branch/commits:** `...` · **Specs touched:** [x](../specs/x.md)

## Goal
One or two sentences.

## What changed
- Files/modules and behavior changes.

## Verification
- Commands run and results (counts, pass/fail, skipped checks).

## Follow-ups
- Anything left open (also add to todos.md).
```
