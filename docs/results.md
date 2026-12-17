# Results

## Run 04: oracle fixture (everything after the LLM)

The LLM answers are replaced by the human labels (`tests/fixtures/oracle_attributes.json`), so
S1–S3 are 100 % **by construction** and say nothing about the model. This run measures the
deterministic part: lookup table, status rules, destination, evidence. S12 here excludes the LLM.

Evidence: `evidence/examples/04_testset_oracle_fixture.jsonl`

| # | Criterion | Result | Target | Pass |
|---|---|---|---|---|
| S1 | Construction correct | 100.0 % (32/32) | ≥ 90 % | yes |
| S2 | Garment type correct | 100.0 % (32/32) | ≥ 85 % | yes |
| S3 | Gender correct | 100.0 % (32/32) | ≥ 80 % | yes |
| S4 | Code correct when classified | 100.0 % (20/20) | ≥ 90 % | yes |
| S5 | Wrong results caught by review | n/a | ≥ 80 % | yes |
| S6 | Automation rate (garments with material) | 100.0 % (20/20) | reported | yes |
| S7 | Invalid codes sent | 0 | 0 | yes |
| S8 | Broken inputs / non-garments rejected correctly | 100.0 % (10/10) | 100 % | yes |
| S11 | Max LLM calls per item | 1 | ≤ 2 | yes |
| S12 | p95 latency per item (ms) | 3 | < 15000 | yes |
| S13 | Items without evidence / failures without code | 0 / 0 | 0 / 0 | yes |

## Real LLM run

Done on 2026-12-17 with OpenAI `gpt-4o`: see `docs/results_llm.md` (all criteria met;
S1 96.9 %, S2 100 %, S3 84.4 %, S4 18/18, S7 0, S8 10/10, p95 2.0 s).
