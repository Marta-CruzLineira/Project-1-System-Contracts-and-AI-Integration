# garment-hs

Garment photos → attributes (one vision-LLM call) → HS 2022 code (lookup table, chapters 61/62) → mock customs API, with evidence for every item.

Bootcamp project: **System Contracts and AI Integration**. Read `docs/contracts.md` and `agents.md` first.

## Status

| Day | Content | State |
|---|---|---|
| 1 | Contracts, agents.md, success criteria, scope, flow + trust boundaries | done |
| 2 | Source loading + input validation, mock API, retrying client, lookup, evidence, tests without LLM | done |
| 3 | Prompt `attr-v1`, `llm.py` (the one LLM call, images re-encoded without EXIF, 1 repair call), `cli run` | done (real-model run: see below) |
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
# .env: CUSTOMS_API_KEY=dev-key, LLM_API_KEY=<Anthropic API key>, LLM_MODEL=claude-opus-5-5
# (or leave LLM_API_KEY empty and run `ant auth login`, or set ANTHROPIC_API_KEY)
python -m garment_hs.cli run samples/items.json        # add -v for debug logs
python scripts/evaluate.py evidence/<run_id>.jsonl --out docs/results_llm.md
```

The model gets only the re-encoded photos and the fixed prompt `attr-v1` (`src/garment_hs/llm.py`). Invalid output gets one repair call, then the item is rejected with an error code. On `claude-opus-5-5` the call uses Anthropic's server-side refusal fallback (`fallbacks: "default"`, beta), so a declined request is retried on another model; `llm_served_model` in the evidence shows which model answered.

## Real test set

`python scripts/export_hf_dataset.py --revision <sha>` exports a sample of Hugging Face [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL) (MIT on the dataset card) into `samples/`. Then fill `samples/labels.csv` by hand (construction, material, expected HS code).
