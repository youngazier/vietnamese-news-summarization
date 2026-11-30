# Vietnamese source sentence preparation

**Date** 2026-11-30 · **Branch** `factory/002-vietnamese-sentence-preparation` · **Spec** [Summarization](../specs/summarization.md)

## Goal

Clean the source before ViT5 drafts and give its sentences stable numbers for future citations.

## What changed

- The graph runs Prepare once per article. It strips “Xem thêm” lines and trailing bylines, keeps paragraph breaks for ViT5, and emits sequentially numbered source sentences.
- The shared splitter handles the listed Vietnamese abbreviations, accented initials, and periods in grouped numbers.
- Offline tests cover preparation, reporting paragraphs that begin with “Xem thêm,” and graph retries with fake providers, including validation of the original source for persistence.

## Verification

- `PYTHONPATH="$PWD/backend" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m pytest -m 'not integration and not live and not model' -q --tb=no` passed using the repository virtual environment. 363 tests passed and 122 were deselected.
- `ruff check backend tests`, `ruff format --check` on the nine changed Python files, and `git diff --check` passed.

## Follow-ups

- P2.1 tracks ViT5 token packing and decoding evaluation. [Todos](../todos.md)
