# Evidence of runs (Day 4)

Recorded on 2026-12-17 with the real CLI against the mock customs API
(`CUSTOMS_API_KEY=dev-key MOCK_FAULTS=1 uvicorn mock_customs.main:app --port 8001`).
Runs 02–05 use **canned LLM answers** (`send-fixture`), not the real model.
The real-LLM run is `07_llm_testset.*`.

Each `.jsonl` has one line per item (contract in `docs/contracts.md` → Traceability and evidence).
`.summary.json` has the counts, `.log` is the console log of that run.
No file contains API keys, `Authorization` headers or image data.

| # | Files | Command | What it shows | Result |
|---|---|---|---|---|
| 01 | `01_validate_testset.*` | `cli validate samples/items.json` | Input validation (C1) on the 42-item test set, no LLM | 37 valid, 5 rejected with the expected codes: `INVALID_FILE_TYPE` (PDF named .jpg), `INVALID_IMAGE_COUNT` (4 photos), `MISSING_FIELD` (no item_id), `INVALID_IMAGE` (truncated JPEG), `DUPLICATE_ITEM` |
| 02 | `02_demo_retry_503x2.*` | `POST /_faults {"fail_next":2,"status":503}` then `cli send-fixture tests/fixtures/attributes.json samples/demo/items.json` | **Successful run** with a flaky API, plus every failure type | 5 sent (DEMO-TEE needed **3 attempts**: 503, 503, 201 → S10). 7 rejected: 5 at input, `LLM_INVALID_JSON` (prose answer), `LLM_MISSING_FIELD` (no gender) |
| 03 | `03_demo_rerun_duplicates.*` | same command again | **Duplicate input**: the same items a second time | 0 sent; the 5 items sent in run 02 are `DUPLICATE_ITEM` (ledger), nothing reaches the LLM or the API |
| 04 | `04_testset_oracle_fixture.*` | `cli send-fixture tests/fixtures/oracle_attributes.json samples/items.json` | Everything after the LLM on the 42-item set, with answers equal to the human labels ("perfect LLM") | 32 sent (20 `classified`, 12 `needs_review`), 5 `NOT_A_GARMENT`, 5 broken inputs. `scripts/evaluate.py`: S4 100 %, S7 0, S8 10/10, S13 0 → `docs/results.md` |
| 05 | `05_destination_down.*` | `POST /_faults {"fail_next":20,"status":503}` then `cli send-fixture <fixture with DOWN-1> samples/demo/items_down.json` | **Failed run**: destination down | `DESTINATION_UNAVAILABLE` after 4 attempts (1 + 3 retries); item not in the ledger, so it can be sent later |
| 07 | `07_llm_testset.*` | `cli run samples/items.json` (OpenAI `gpt-4o`, prompt `attr-v1`) | **Real end-to-end run** on the 42-item set | 32 sent (18 classified, 14 needs_review), 5 broken inputs + 5 `NOT_A_GARMENT` rejected correctly, 1 LLM call per item. Scores: `docs/results_llm.md` |
| 06 | `06_mock_health_after_runs.json` | `GET /health` | Records in the destination after runs 02–04 | 37 = 5 demo + 32 test set. Re-running did not create duplicates (S9) |

## How to record a new LLM run

```bash
# terminal 1: mock API (fresh, so the ledger and the mock agree)
CUSTOMS_API_KEY=dev-key MOCK_FAULTS=1 uvicorn mock_customs.main:app --port 8001
# terminal 2 (.env: LLM_PROVIDER=openai, LLM_MODEL=gpt-4o, LLM_API_KEY=...)
python -m garment_hs.cli run samples/items.json
python scripts/evaluate.py evidence/<run_id>.jsonl --out docs/results_llm.md
```

If `evidence/ledger.sqlite` already has the items from an earlier run, delete it first
(or use a new `EVIDENCE_DIR`), otherwise they are skipped as duplicates.
