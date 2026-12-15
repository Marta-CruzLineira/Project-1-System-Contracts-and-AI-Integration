# garment-hs

Garment photos → attributes (one vision-LLM call) → HS 2022 code (lookup table, chapters 61/62) → mock customs API, with evidence for every item.

Bootcamp project: **System Contracts and AI Integration**. Read `docs/contracts.md` and `agents.md` first.

## Status

| Day | Content | State |
|---|---|---|
| 1 | Contracts, agents.md, success criteria, scope, flow + trust boundaries | done |
| 2 | Source loading + input validation, mock API, retrying client, lookup, evidence, tests without LLM | done |
| 3 | Prompt, `llm.py` (the one LLM call), end-to-end run | next |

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

Evidence lands in `evidence/<run_id>.jsonl` (one line per item) and `evidence/<run_id>.summary.json`.

## Real test set

`python scripts/export_hf_dataset.py --revision <sha>` exports a sample of Hugging Face [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL) (MIT on the dataset card) into `samples/`. Then fill `samples/labels.csv` by hand (construction, material, expected HS code).
