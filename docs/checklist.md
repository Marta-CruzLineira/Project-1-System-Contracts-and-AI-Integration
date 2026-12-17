# Project checklist (Days 1–4)

| Day | Step | Where |
|---|---|---|
| 1 | Choose a use case | `README.md`, `docs/contracts.md` (garment photos → HS 2022 code, ch. 61/62) |
| 1 | Name the source and destination systems | `docs/contracts.md` (systems table), `docs/system_flow.md` |
| 1 | Input, LLM and output contracts | `docs/contracts.md`, `contracts/*.schema.json`, `src/garment_hs/models.py` |
| 1 | Create agents.md | `agents.md` |
| 1 | Measurable success criteria and scope limits | `docs/success_criteria.md` |
| 1 | System flow and trust boundaries | `docs/system_flow.md`, `docs/flow.mmd`, `docs/flow.png` |
| 2 | Repository and environment setup | `pyproject.toml`, `requirements*.txt`, `.env.example`, `.gitignore`, `src/garment_hs/config.py` |
| 2 | Source loading and input validation | `src/garment_hs/source.py`, `validation.py`, `tests/test_source.py` |
| 2 | Destination API client or safe mock | `mock_customs/main.py`, `src/garment_hs/destination.py`, `tests/test_mock_api.py`, `tests/test_destination.py` |
| 2 | Test both connections without the LLM | `cli send-fixture`, `tests/test_pipeline.py`, `evidence/examples/02*` |
| 3 | Write and test the prompt | `src/garment_hs/llm.py` (`SYSTEM_PROMPT`, `attr-v1`; OpenAI or Anthropic), `tests/test_llm.py` |
| 3 | Call the LLM with only the required fields | `llm.build_messages` (images + fixed text only), `test_model_never_sees_item_data` |
| 3 | Validate LLM output against the contract | `pipeline.parse_attributes` / `get_attributes` (1 repair call), `tests/test_llm_output.py` |
| 3 | One end-to-end run | `cli run samples/items.json` with OpenAI `gpt-4o` → `evidence/examples/07_llm_testset.*`, `docs/results_llm.md` |
| 4 | Missing fields, invalid types, malformed LLM output, API failure, duplicate input | `tests/test_source.py`, `test_llm_output.py`, `test_llm.py`, `test_destination.py`, `test_pipeline.py` |
| 4 | Clear logs and user-facing errors | `cli.py` (`setup_logging`, `print_report`), `errors.HINTS`, `evidence/examples/*.log`, `tests/test_cli.py` |
| 4 | Evidence for successful and failed runs | `evidence/examples/README.md`, `docs/results.md`, `scripts/evaluate.py` |
| 4 | Update agents.md | `agents.md` → "Clarifications added after implementation" |
