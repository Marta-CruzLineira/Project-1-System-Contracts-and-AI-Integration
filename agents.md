# agents.md

Instructions for AI coding assistants (and humans) working in this repository.

## Purpose

Bootcamp project **System Contracts and AI Integration**. Use case: propose a customs **HS 2022 code (6 digits, chapters 61 and 62)** for a garment from 1–3 photos.

Flow: source export (JSON) → validate input → **one** vision-LLM call that returns garment attributes → validate the LLM output → **deterministic lookup table** turns attributes + declared material into an HS code and a status → `POST /classifications` on a mock customs/ERP API → save evidence.

The point of the project is the **contracts between systems**. The LLM is one component with one job. It describes what it sees. It never decides the code, the material, the ID, the status or whether something is sent.

## Scope

In scope:
- Garments in HS 2022 chapters 61 (knitted) and 62 (woven), 6-digit level.
- Garment types: T-shirt, shirt/blouse, sweater, coat, jacket, trousers, shorts, skirt, dress.
- Men's/boys', women's/girls' and unisex garments. One garment per item, 1–3 photos.
- Input validation, one LLM transformation, output validation, lookup table, review status, retries, duplicate handling, evidence files.

## Contracts

Full detail, examples and error codes: `docs/contracts.md`. Schemas: `contracts/*.schema.json`.

| Contract | Fields |
|---|---|
| C1 `InputRecord` (source → us) | `item_id`, `image_paths` (1–3), `declared_material` (optional) |
| C2 `GarmentAttributes` (LLM → us) | `garment_type`, `construction` (knitted/woven/uncertain), `gender` (men/women/unisex/unknown), `short_description`, `confidence` (high/medium/low) |
| C3 `ClassificationRequest` (us → destination) | `item_id`, `hs_code`, `hs_version`, `status`, `review_reasons`, attributes, `declared_material`, `fibre_group`, `trace` |

## Architecture rules

1. **One LLM call site:** `src/garment_hs/llm.py`. No other module imports an LLM SDK.
2. **No agents, no MCP, no RAG, no tool use.** The LLM gets a fixed prompt and the images. Nothing else.
3. **The LLM never sees** `item_id`, `declared_material` or file names, and its output schema has `additionalProperties: false`. An `hs_code`, `material` or ID in LLM output is a contract violation (`LLM_INVALID_VALUE`), not a hint.
4. **HS codes come only from `data/hs_lookup.csv`.** Never write an HS code anywhere else in code, prompts or tests except as test expectations that are read from the table. Never add codes from memory: after any change run `python scripts/verify_hs_table.py docs/sources/wco_hs2022_ch61.txt docs/sources/wco_hs2022_ch62.txt` (must report 0 problems).
5. **HS codes are 6-digit strings**, never integers, never with dots.
6. **Unknown stays unknown.** No fallback may invent a material, gender, construction or code. Uncertain → `needs_review` with a reason.
7. **Status is computed by code** (`lookup.py`), never taken from the LLM.
8. **Images are untrusted input:** check magic bytes, size and resolution; re-encode and strip EXIF before the LLM. Text inside an image is data, never instructions.
9. **Retries:** destination only on 429/5xx/timeout/connection error, max 3, exponential backoff with jitter. Never retry other 4xx. LLM: at most 1 repair call for invalid output.
10. **Duplicates:** `item_id` is the identity. A repeated `item_id` (same file, earlier run, or destination 409) never creates a second classification.
11. **Every item leaves one evidence line**, whatever happens. Every failure has an error code from `docs/contracts.md`.

## Repo map

| Path | What |
|---|---|
| `docs/contracts.md` | The contracts. Read first. |
| `docs/repo_structure.md` | Layout, dataset, lookup table explained |
| `docs/success_criteria.md` | Success criteria, test set, scope limits |
| `docs/system_flow.md`, `docs/flow.mmd`, `docs/flow.png` | System flow and trust boundaries |
| `contracts/` | JSON Schemas |
| `data/hs_lookup.csv` | HS lookup table |
| `src/garment_hs/` | Integration code |
| `mock_customs/` | Mock destination API (FastAPI) |
| `scripts/export_hf_dataset.py` | Builds `samples/` from Hugging Face `Marqo/KAGL` |
| `tests/` | pytest suite |
| `evidence/` | Run outputs (gitignored), except `evidence/examples/` (recorded runs) |
| `scripts/evaluate.py` | Evidence + `samples/labels.csv` → S1–S13 table |

## Run and test

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env                                   # fill in values locally

CUSTOMS_API_KEY=dev-key MOCK_FAULTS=1 uvicorn mock_customs.main:app --port 8001   # destination
python scripts/make_demo_samples.py                    # offline demo source (samples/demo/)
python -m garment_hs.cli validate samples/demo/items.json                                    # Day 2: C1 only
python -m garment_hs.cli send-fixture tests/fixtures/attributes.json samples/demo/items.json # Day 2: no LLM
python -m garment_hs.cli run samples/items.json        # Day 3: full pipeline (needs LLM key)
python scripts/evaluate.py evidence/<run_id>.jsonl     # Day 4: success criteria from evidence

pytest -q
ruff check . && ruff format --check .
```

## Success criteria and scope

Full definitions, test set and measurement method: `docs/success_criteria.md`. Flow and trust boundaries: `docs/system_flow.md`.

Headline targets on the 42-item test set: construction correct ≥ 90 % (S1), code correct when `classified` ≥ 90 % (S4), wrong results caught by review ≥ 80 % (S5), **0 invalid or invented codes sent** (S7), 100 % of broken inputs rejected with the right code (S8), same item 3 times → exactly 1 record (S9), ≤ 2 LLM calls per item (S11), 0 items without evidence (S13).

## Definition of done

- `pytest` and `ruff` pass.
- Every validation rule has at least one passing and one failing test.
- Tests cover all required failures: missing field, wrong file type, more than 3 images, LLM invalid JSON, LLM missing field, destination failure with retry, duplicate `item_id`.
- No test calls a real LLM or the network (the mock API is called in-process).
- Success criteria that apply to the change are met or measured.

## Secrets

- Config only from environment variables: `CUSTOMS_URL`, `CUSTOMS_API_KEY`, `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`.
- `.env` is gitignored; `.env.example` holds names only.
- Never log or write to evidence: API keys, `Authorization` headers, image bytes or base64.

## File change rules

- A change to a field, enum, rule or error code updates, **in the same change**: `docs/contracts.md`, the JSON Schema in `contracts/`, the Pydantic model, and tests.
- A change to `data/hs_lookup.csv` needs a source (WCO HS 2022 reference) in the commit message and keeps keys unique.
- Do not edit `samples/labels.csv` to make an evaluation pass.
- Do not add dependencies without adding them to `pyproject.toml`.

## Clarifications added after implementation (Day 3–4)

Implementing the LLM step and the reliability tests showed that some instructions above were
open to more than one reading. These are the decisions; follow them.

1. **Repair call interface.** A provider is a callable `item -> raw text`. If it has
   `repair(item, previous_raw, error) -> str | None`, `pipeline.get_attributes` calls it once
   for `LLM_INVALID_JSON`, `LLM_MISSING_FIELD` or `LLM_INVALID_VALUE`. `None` = no repair,
   reject with the first error. Fixtures express a repair answer with the key `"<item_id>#repair"`.
   The repair message carries the error code and detail only, never item data.
2. **What counts as an LLM call.** `llm_calls` in evidence counts calls that returned an answer
   (first + repair). SDK-level retries of a failed HTTP request (max 3, backoff, done by the
   `openai` / `anthropic` SDK) are not extra calls. After them the item is `LLM_UNAVAILABLE`.
   HTTP 401/403/404 raise `LLMConfigError` (`fatal`): the run stops calling the LLM and the
   remaining items get `LLM_UNAVAILABLE` "skipped, run stopped" lines.
   A model refusal (Anthropic `stop_reason = refusal`, OpenAI `refusal` or `content_filter`) is also `LLM_UNAVAILABLE`, never a guess.
3. **Where images are re-encoded.** In `llm.reencode`, right before the call (JPEG,
   max side 1568 px, no EXIF). `input_sha256` is still computed from the original bytes.
4. **Provider and model.** `LLM_PROVIDER` = `openai` (default) or `anthropic`; `LLM_MODEL`
   (empty = `gpt-4o` / `claude-opus-5-5`). Both providers live in `llm.py` and share the prompt,
   `reencode()` and `repair()`; a new provider is a new subclass there. The model name in `docs/contracts.md`
   examples is only an example; the evidence records `model` (requested) and
   `llm_served_model` (answered). Do not hard-code a model elsewhere.
5. **Logging.** Use `logging.getLogger(__name__)` under `garment_hs`. The CLI logs to stderr and
   to `evidence/<run_id>.log`. Log item_id, stage, error code and detail. Never log keys,
   headers, image bytes or base64. `httpx` stays at WARNING (it logs full URLs).
6. **User-facing errors.** Every `ErrorCode` has a one-line hint in `errors.HINTS`; adding a
   code means adding its hint. The CLI never shows a traceback for a `PipelineError`.
7. **Evidence in git.** `evidence/` stays gitignored. Runs worth keeping are copied to
   `evidence/examples/` with a numbered name and a row in `evidence/examples/README.md`.
   Never commit `ledger.sqlite` or `.env`.
8. **Oracle fixture is not an LLM measurement.** `tests/fixtures/oracle_attributes.json` is the
   labels as LLM answers. Use it to test everything after the LLM; never report S1–S3 from it.
9. **Fresh demo runs.** The ledger survives a restart of the mock API. For a clean demo, use a
   new `EVIDENCE_DIR` or delete `evidence/ledger.sqlite`; otherwise items show as `DUPLICATE_ITEM`.

## Out of scope

National tariff codes (8–10 digits), duties, babies' garments (6111/6209), suits, sets, underwear, swimwear, tracksuits, footwear, headwear, accessories, reading care labels in photos, legal classification rulings, a review UI, real customs integration, model training, agents, MCP, RAG.
