# Results: real LLM run (Day 3 end-to-end)

Run `2026-12-17T17-13-27Z_f50850`, 2026-12-17, provider OpenAI, model `gpt-4o`
(served `gpt-4o-2024-08-06`), prompt `attr-v1`, lookup table `a26bbd180033`, 42-item test set.
Command: `python -m garment_hs.cli run samples/items.json`, then
`python scripts/evaluate.py evidence/examples/07_llm_testset.jsonl --out docs/results_llm.md`.

Evidence: `evidence/examples/07_llm_testset.jsonl`

| # | Criterion | Result | Target | Pass |
|---|---|---|---|---|
| S1 | Construction correct | 96.9 % (31/32) | ≥ 90 % | yes |
| S2 | Garment type correct | 100.0 % (32/32) | ≥ 85 % | yes |
| S3 | Gender correct | 84.4 % (27/32) | ≥ 80 % | yes |
| S4 | Code correct when classified | 100.0 % (18/18) | ≥ 90 % | yes |
| S5 | Wrong results caught by review | 100.0 % (2/2) | ≥ 80 % | yes |
| S6 | Automation rate (garments with material) | 90.0 % (18/20) | reported | yes |
| S7 | Invalid codes sent | 0 | 0 | yes |
| S8 | Broken inputs / non-garments rejected correctly | 100.0 % (10/10) | 100 % | yes |
| S11 | Max LLM calls per item | 1 | ≤ 2 | yes |
| S12 | p95 latency per item (ms) | 2009 | < 15000 | yes |
| S13 | Items without evidence / failures without code | 0 / 0 | 0 / 0 | yes |

## Notes

- **Outcome:** 32 sent (18 `classified`, 14 `needs_review`), 10 rejected: 5 broken inputs at
  input validation and 5 `NOT_A_GARMENT`, all with the expected code. No repair call was needed.
- **Errors of the model:** 1 construction error (13092: woven instead of knitted; it had no
  declared material, so it went to `needs_review` without a code) and 5 gender misses, none of
  them the opposite gender: 3 garments for men returned as `unisex`/`unknown` (15321, 17899,
  15334, all sent as `needs_review`), and 2 on headings that are not split by gender (25021
  sweater, 12834 T-shirt), where the code was still correct. No wrong code was sent as
  `classified` (S4 = 18/18).
- **Confidence was always `high`** (32/32), so it gave no review signal in this run. Review came
  from the deterministic rules (`material_unknown`, `gender_unknown`, `gender_unisex_note9`).
  S5 is 2/2, a very small sample.
- **Automation (S6):** 18 of the 20 garments with a declared material were classified.
- **Thresholds** were not changed after the measurement.
