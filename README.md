# garment-hs

Garment photos → attributes (one vision-LLM call) → HS 2022 code (lookup table, chapters 61/62) → mock customs API, with evidence for every item.

Bootcamp project: **System Contracts and AI Integration**. Read `docs/contracts.md` and `agents.md` first.

## Requirements

- **Python 3.11 or 3.12 recommended** (`requires-python = ">=3.11,<3.15"`, `.python-version` = 3.12). Also tested on 3.13; 3.14 is very new, so some wheels may be missing there.
- An OpenAI API key for the LLM step (or an Anthropic key with `LLM_PROVIDER=anthropic`). Everything else runs offline.

## Contracts at a glance

| Point | How it is done | Where |
|---|---|---|
| Attributes come from the LLM | The LLM returns only `garment_type`, `construction`, `gender`, `short_description`, `confidence` (no extra fields allowed) | C2, `contracts/llm_output.schema.json`, `llm.py` |
| HS code is mapped by code, not by the LLM | `construction + garment_type + gender + fibre_group` → `data/hs_lookup.csv` (verified against WCO HS 2022 text) | `lookup.py`, `docs/hs_verification.md` |
| Material is an input | `declared_material` comes from the source record; the LLM never sees it and may not return it | C1, `contracts/input_record.schema.json` |
| "Needs review" for uncertain cases | `status = needs_review` with reasons: `material_unknown`, `construction_uncertain`, `low_confidence`, `gender_unknown`, ... | C3, `lookup.py` |
| Duplicate key | `item_id`: checked in the file and in a local ledger before the LLM; sent as `Idempotency-Key`; the destination answers 409 for a repeated `item_id` | C1 rule 1.10, `destination.py`, `mock_customs/main.py` |
| Dataset licence | See "Dataset and licence" below | `samples/SOURCE.md` |

## Dataset and licence

- Test images: Hugging Face [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL), licence **MIT** as stated on the dataset card. The card says Marqo does not own the images; they originate from the Kaggle "Fashion Product Images" dataset by Param Aggarwal.
- **The images are not committed** (`samples/images/*` is in `.gitignore`). Re-create them with `python scripts/export_hf_dataset.py --revision <sha>`; selection details in `samples/SOURCE.md`. Only `items.json`, `labels.csv` and `material_overrides.csv` are in git.
- The 20 `declared_material` values are assumed for the test (KAGL has no fibre data).

## Status

| Day | Content | State |
|---|---|---|
| 1 | Contracts, agents.md, success criteria, scope, flow + trust boundaries | done |
| 2 | Source loading + input validation, mock API, retrying client, lookup, evidence, tests without LLM | done |
| 3 | Prompt `attr-v1`, `llm.py` (the one LLM call, images re-encoded without EXIF, 1 repair call), `cli run` | done (real run with `gpt-4o`: `docs/results_llm.md`) |
| 4 | Tests for every failure, logs + user-facing error hints, recorded evidence (`evidence/examples/`), `scripts/evaluate.py`, agents.md update | done |

## Quick start (no LLM needed)

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"                          # or: pip install -r requirements-dev.txt
cp .env.example .env                             # then set CUSTOMS_API_KEY (any value for the mock)
pytest && ruff check .

# terminal 1: destination
CUSTOMS_API_KEY=dev-key MOCK_FAULTS=1 uvicorn mock_customs.main:app --port 8001

# terminal 2: source -> canned attributes -> lookup -> destination
export CUSTOMS_API_KEY=dev-key
python scripts/make_demo_samples.py
python -m garment_hs.cli validate samples/demo/items.json
curl -X POST localhost:8001/_faults -H 'content-type: application/json' -d '{"fail_next":2,"status":503}'
python -m garment_hs.cli send-fixture tests/fixtures/attributes.json samples/demo/items.json
python -m garment_hs.cli send-fixture tests/fixtures/attributes.json samples/demo/items.json  # again: all duplicates
```

Evidence lands in `evidence/<run_id>.jsonl` (one line per item), `evidence/<run_id>.summary.json` and `evidence/<run_id>.log`. Recorded example runs (success, retries, duplicates, destination down): `evidence/examples/README.md`. Results: `docs/results.md`.

## Full pipeline with the vision LLM (Day 3)

```bash
# .env: CUSTOMS_API_KEY=dev-key, LLM_PROVIDER=openai, LLM_MODEL=gpt-4o, LLM_API_KEY=<your OpenAI key>
# (or leave LLM_API_KEY empty and set the OPENAI_API_KEY environment variable)
python -m garment_hs.cli run samples/items.json        # add -v for debug logs
python scripts/evaluate.py evidence/<run_id>.jsonl --out docs/results_llm.md
```

The model gets only the re-encoded photos and the fixed prompt `attr-v1` (`src/garment_hs/llm.py`). Invalid output gets one repair call, then the item is rejected with an error code. A wrong key or unknown model (HTTP 401/403/404) stops the run after the first item, so you do not get 37 identical failures; every item still gets an evidence line.

Providers (`LLM_PROVIDER`): `openai` (default, Chat Completions with image input and JSON mode, default model `gpt-4o`) or `anthropic` (Messages API, default `claude-opus-5-5`). Both use the same prompt, contracts and repair call; `--provider` / `--model` override `.env` for one run.

## Real test set

`python scripts/export_hf_dataset.py --revision <sha>` exports a sample of Hugging Face [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL) (MIT on the dataset card) into `samples/`. Then fill `samples/labels.csv` by hand (construction, material, expected HS code).
