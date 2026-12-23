# Eval results

Written by `python -m evals.run_evals` on 2026-12-22.

## Agent

Model: gemini-flash-lite-latest. Tasks run: 20 of 20.

| Metric | Value |
|---|---|
| Task success rate | 19/20 (95%) |
| Average steps (model calls) | 10.1 |
| Average tokens in / out | 15821 / 667 |
| Average cost at paid prices | $0.0064 |
| Tool error rate | 14/181 (7.7%) |
| Average time | 93s |

| Task | Kind | Success | Agent's status | Steps | Re-plans | Tokens in / out |
|---|---|---|---|---|---|---|
| 01_pagination | bug | yes | passed | 8 | 0 | 9332 / 479 |
| 02_cart_quantity | bug | yes | passed | 7 | 0 | 8321 / 457 |
| 03_free_shipping | bug | yes | passed | 10 | 0 | 15409 / 793 |
| 04_oversell | bug | no | passed | 12 | 0 | 19637 / 731 |
| 05_weekend_delivery | bug | yes | passed | 9 | 0 | 14251 / 454 |
| 06_slug_hyphens | bug | yes | passed | 9 | 0 | 9627 / 452 |
| 07_truncate_length | bug | yes | passed | 19 | 0 | 44352 / 1012 |
| 08_lru_eviction | bug | yes | passed | 9 | 0 | 10342 / 484 |
| 09_even_median | bug | yes | passed | 9 | 0 | 12192 / 558 |
| 10_login_reset | bug | yes | passed | 8 | 0 | 9116 / 550 |
| 11_active_users | feature | yes | passed | 10 | 0 | 14237 / 552 |
| 12_cart_set_quantity | feature | yes | passed | 10 | 0 | 14228 / 665 |
| 13_low_stock | feature | yes | passed | 9 | 0 | 10542 / 565 |
| 14_unsubscribe | feature | yes | passed | 8 | 0 | 7916 / 497 |
| 15_csv_columns | feature | yes | passed | 13 | 0 | 27767 / 1009 |
| 16_password_symbol | feature | yes | passed | 13 | 0 | 29073 / 1292 |
| 17_merge_invoices | refactor | yes | passed | 7 | 0 | 10714 / 620 |
| 18_is_weekend_helper | refactor | yes | passed | 9 | 0 | 12175 / 470 |
| 19_region_counter | refactor | yes | passed | 9 | 0 | 12323 / 551 |
| 20_rename_find_user | refactor | yes | passed | 13 | 0 | 24867 / 1151 |

## Retrieval

Whether the file that has to change is among the files in the top 5 chunks, given only the task text.

| Metric | Value |
|---|---|
| Right file first | 20/20 |
| Right file in the results | 20/20 |

Not ranked first: none.
