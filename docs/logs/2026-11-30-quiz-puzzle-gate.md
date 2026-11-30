# Quiz and puzzle quality gate

**Date** 2026-11-30 · [Ingestion spec](../specs/ingestion.md#text-quality-contract)

## Goal and changes

Exclude quiz and puzzle articles such as calibration article 84 before summarization. The shared quality gate returns `quiz_or_puzzle` for an explicit publisher format, a labeled headline or a reader challenge paired with an answer line. It runs both on newly extracted text and when claiming a pending article for AI processing.

## Verification

- `pytest -q tests/test_article_quality.py tests/test_extractor.py --tb=no` passed all 70 tests, including fictional HTML for a hidden-faces quiz, a number puzzle and a news report with a question headline.
- `pytest -m "not integration" -q --tb=no` passed 348 tests, skipped four opt-in live/model checks and deselected 118 database integration tests.
- `ruff check --line-length 100 backend tests` and `ruff format --check --line-length 100 backend tests` passed.
- On the local 50-article calibration snapshot, article 84 was the only newly excluded article. Its only reason was `quiz_or_puzzle`.
