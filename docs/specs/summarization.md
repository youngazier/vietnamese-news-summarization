# Summarization workflow spec

← Back to [architecture](../architecture.md)

Each eligible `pending` article runs through **one LangGraph invocation**. Local ViT5 writes the summary; Gemini supplies category/keywords and reviews the summary against the source. Gemini never replaces ViT5 as the summarizer.

## Graph

```mermaid
flowchart TD
    START((START)) --> Prepare[Prepare source in Python]
    Prepare --> Draft[Draft: ViT5 summary + Gemini metadata]
    Draft --> Review[Gemini review against source]
    Review --> Gate{Approved?}
    Gate -->|Yes| Accepted((END: approved))
    Gate -->|No, drafts remain| Draft
    Gate -->|No, attempts = 2| Rejected((END: needs_review))
```

- Built by `agents/graph.py` (`build_news_graph`) with `StateGraph`, explicit conditional mapping, and `recursion_limit=8` as a safety stop.
- **At most two drafts** (`MAX_GRAPH_DRAFT_ATTEMPTS`, can be lowered to 1).
- Each invocation starts from article inputs only; no stale approval/attempt state.
- Draft resets approval/feedback and recomputes metadata. Review feedback **never** goes into ViT5 input (ViT5 is not a chat model).

## Prepare

`services/summary_preparation.py` prepares the source once at the start of each graph run. It removes “Xem thêm” lines when the marker stands alone or introduces related reading with a colon, dash, or HTTP(S) link. It strips trailing author credits with labels such as “Tác giả” or “Bài và ảnh” and treats a final two- to five-word capitalized line beginning with a common Vietnamese surname as a byline. Retained paragraphs stay in order, with blank lines between paragraphs preserved.

The shared splitter scans each paragraph for terminal punctuation followed by whitespace. It preserves `TP.`, `TS.`, `ThS.`, `PGS.`, `GS.`, `UBND.`, `HĐND.` and uppercase initials, including Vietnamese diacritics. A period inside a number such as `1.500` stays with the number, and an additional period can end the sentence. A paragraph ending without punctuation still contributes a sentence.

`PreparedSource` holds cleaned `text` for ViT5 and a tuple of `numbered_sentences` formatted as `[1] First sentence` through `[N] Last sentence` in source order. The graph rejects input over 20,000 characters or empty after cleanup before drafting. Metadata and review use the original extracted source. Persistence validates that same source against the stored article, and the prepared data remains in the graph result for citation work.

## State

`agents/state.py` — `NewsState(TypedDict, total=False)`:

| Field | Meaning |
| --- | --- |
| `article_id`, `title`, `source_text`, `content_origin` | Inputs |
| `prepared_source` | Cleaned ViT5 text and numbered source sentences |
| `inference_text`, `input_truncated` | Exact text kept after tokenizer truncation |
| `summary`, `category`, `keywords` | Draft outputs |
| `approved`, `feedback` | Review result |
| `attempts` | Drafts so far (starts at 0, max 2) |
| `outcome` | `approved` or `needs_review` |

## Output schemas

`agents/schemas.py`:

| Schema | Content |
| --- | --- |
| `ArticleMetadata` (Gemini) | `category: Category`; 3–5 distinct non-empty Vietnamese keywords, ≤ 80 chars each |
| `NewsDraft` (assembled in Python) | metadata + ViT5 `summary` |
| `ReviewResult` (Gemini) | `approved: StrictBool`; `feedback` ≤ 1,000 chars, reason required on rejection |

Unknown fields are rejected.

## ViT5 (`services/summary_service.py`)

- Model `VietAI/vit5-base-vietnews-summarization`, loaded **once** from `SUMMARIZATION_MODEL_PATH` with `local_files_only=True`, CPU, `eval()`, `torch.inference_mode()`. Missing/corrupt files fail at startup; never download at runtime.
- `model_manifest.json` (written by `download_summarization_model.py`) records model ID, revision, sizes and SHA-256; it is validated before loading.
- Input ≤ 1,023 content tokens + EOS (1,024 total). No instruction prefix.
- Deterministic decoding, ≤ 256 new tokens, no repeated trigrams. Attempt 1: 4 beams, length penalty 1.0. Attempt 2: 2 beams, length penalty 0.8.
- `SUMMARIZATION_CPU_THREADS` (default 4).
- Only the worker (and explicit CLI processing) loads the model; the API never does.

Smoke test: `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --locked --env-file .env python -m app.services.summary_service --smoke-test`

## Gemini (`services/gemini_service.py`)

- Official `google-genai` SDK, Developer API (`vertexai=False`), `client.interactions.create(..., store=False, response_format={type: "text", mime_type: "application/json", schema: <Pydantic JSON schema>})`.
- Parse `interaction.output_text` with `model_validate_json`; require completed, non-empty output.
- 30 s timeout per HTTP attempt. `HttpRetryOptions.attempts=2` means **2 retries = 3 wire requests** in google-genai 2.29. Retries on 429/500/502/503/504 only. No extra app retry loop.
- Worst case: 2 operations × 2 drafts × 3 requests = **12 requests per article**.
- Prompts (`agents/prompts.py`) keep instructions separate from article JSON. Article and summary text are untrusted data, not instructions.
- `GEMINI_MODEL` is configurable and drives both metadata and review. Verified: `gemini-3.8-flash`, and `gemini-3.5-flash-lite` (2026-11-27: a live check on synthetic Vietnamese text returned valid metadata, approved a correct summary and rejected one with a planted number and fee error; this does not measure review quality, and the full pipeline was not run).

Review checks names, dates, numbers, quotes and critical claims against the supplied source. It is a quality heuristic, **not fact-checking**.

## Processing and persistence

- `services/article_processing.py` (`process_article`, `NewsProcessor`) checks source AI permission, claims one pending article in a short committed transaction, then runs the graph outside any transaction. The deterministic [extraction gate](ingestion.md#text-quality-contract) moves rejected text and RSS-only rows to `needs_review` without inference.
- `services/summary_persistence.py` (`persist_summary`) locks the article, checks the source text is unchanged, and writes summary + article status + job counter in **one transaction**.
- The validated graph outcome determines publication. Approved drafts are saved as `approved=True` with article status `ready`. Exhausted reviews persist the final draft and review feedback with `approved=False`, set the article to `needs_review`, and increment the job’s needs-review counter. Rejected articles are excluded from the list and return 404 on detail reads.
- Previously auto-approved rows retain their stored state because the previous persistence code discarded the review outcome and free-form feedback cannot reliably reconstruct it.
- Model/provider/schema failures save `failed` with a fixed `AI processing failed` message and no partial summary. Ready/failed articles are never reprocessed automatically.
- `services/pipeline.py` (`open_pipeline`) builds the graph and providers once for the worker and CLI.

Process one article manually:

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --locked --env-file .env \
  python -m app.cli.ingest --source-id SOURCE_ID --process-article-id ARTICLE_ID
```

## Evaluation baseline

`python -m app.cli.eval` runs the current MVP graph without saving model outputs to the application database. It also evaluates first-draft ViT5 on a fixed slice of the published VietNews test split. See the [evaluation procedure](testing.md#priority-1-evaluation) for preparing inputs and labeling. The report uses aggregate metrics, source counts and artifact digests.

- ROUGE-1, ROUGE-2 and ROUGE-L are macro-average F1 scores using Unicode-normalized, casefolded Vietnamese word tokens. CPU inference time excludes model load and Gemini. Peak RSS covers the whole process. Logical Gemini operations and HTTP attempts are tracked separately, including retries. Online wall-clock measurements include request pacing.
- Extraction metrics treat valid full text as the positive class. The tuner maximizes mean F1 against paired human and Gemini labels on four ID buckets and reports precision and recall on the fifth. It leaves defaults in effect pending review of the held-out results.
- Synthetic tests create one known edit per variant and retain sentence labels. Date shifts support numeric day/month and day/month/year forms, preserving separators and year precision. The existing MVP judge reviews each whole variant and its unmodified control. A rejected corrupted candidate counts as a catch. The TSV publication supplies body and reference only, so synthetic checks use the lead sentence as the title surrogate.
- Faithfulness agreement is Cohen's κ on human-labeled, frozen ViT5 drafts. The false-reject rate uses the subset labeled faithful paraphrases. Two stateless reviews of the same payload measure stability. Missing denominators and undefined κ values are represented as null.

## Optional later: read-only tools

Not implemented. If added: only bounded read-only tools (`get_source_article`, `search_related_articles` with `LIMIT 5`), max 3 tool calls, no DB writes or arbitrary network. Collection, extraction, dedup and persistence stay ordinary services, never LLM tools.

## Related

- [Ingestion spec](ingestion.md) — how `pending` text is prepared
- [Backend spec](backend.md) — worker loop and job counters
- [Day 5 log](../logs/2026-10-15-day-5-vit5-gemini.md), [Day 6 log](../logs/2026-10-15-day-6-review-persistence.md)
