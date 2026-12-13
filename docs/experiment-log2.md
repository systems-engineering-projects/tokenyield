# Experiment log: campaign 2

Fill-in charts for a TokenYield measure session on Verbiage / TrueAI.
Companion: [measure-runbook.md](measure-runbook.md). Earlier campaign: [experiment-log1.md](experiment-log1.md).

One change per trial. Between the baseline and each trial, record **what you changed in Verbiage** (commits, times, behavior) so you can see later which edits actually moved ether.

**Not comparable with campaign 1.** From this campaign on:
- `ether_tokens`, `baseline_tokens` and `min_tokens_at_quality` count **prompt (context) tokens**, not total tokens.
- Costs include Grok's reasoning tokens at the output rate. Older costs were about 25% too low.
- The gold questions and retrieval changed in Verbiage `f292525` and `9a5a53c`.

Compare trials only with this campaign's baseline.

---

## Session

| Field | Value |
|---|---|
| Campaign name | Campaign 2: reduce ether on Grok 4.7 |
| Operator | rebeccaclarke |
| Target app | Verbiage / TrueAI |
| `VERBIAGE_ROOT` | `/Users/rebeccaclarke/a_new_projects_folder/verbiage` |
| Verbiage commit at baseline | `9a5a53c` (2026-12-09) |
| Python used | `$VERBIAGE_ROOT/.venv/bin/python` (3.14.4) |
| tokenyield copy used | `PYTHONPATH=/Users/rebeccaclarke/a_new_projects_folder/tokenyield_claude_version` (check with `python -c "import tokenyield; print(tokenyield.__file__)"`) |
| tokenyield commit at baseline | `4e3bad7` (`main`, with the reasoning-token PR #8) |
| Model (`LLM_XAI_MODEL`) | `grok-4.7`, $2.00 in / $6.00 out per 1M |
| Near-zero target | ether < 2000 **or** < 10% of baseline answerable tokens |

---

## A. Baseline

Run after the reasoning-token PR is merged and the one-question live check passes.

```bash
cd /Users/rebeccaclarke/a_new_projects_folder/verbiage && make eval-up
PYTHONPATH=/Users/rebeccaclarke/a_new_projects_folder/tokenyield_claude_version \
  .venv/bin/python -m tokenyield.measure --verbiage-root "$PWD" \
  --change "campaign2 baseline (grok-4.7, prompt-token ether)" \
  --out /Users/rebeccaclarke/a_new_projects_folder/tokenyield_claude_version/runs/campaign2-baseline.json
```

| Field | Value |
|---|---|
| Datetime (UTC) | 2026-12-10T16:57:16Z |
| Report path | `runs/campaign2-baseline.json` |
| `ether_tokens` (prompt) | 12385 (20.3% of answerable baseline) |
| `ether_cost_usd` | $0.0458 |
| `baseline_tokens (ans)` (prompt) | 61017 ($0.1923) |
| `min_tokens_at_quality` (prompt) | 44958 ($0.1340) |
| Gate failures | harborline_lexical_rescue, sampletown_garage_ceiling |
| Errors | none |
| Skipped | 12 unanswerable (all refused correctly): wyoming_hail, earthquake_foundation, wildfire_california_ash, tornado_oklahoma, solar_panel_hail, asbestos_survey, snow_load_alaska, flood_payout_amount, lightning_electronics, termite_damage, window_brand_barrel_tile, floor_tile_brand_to_buy. 2 nearby-storm (no LLM call): nearby_ian_sampletown, nearby_ian_willow |
| All LLM calls (calls / tokens / reasoning / $) | 108 / 254565 / 28569 / $0.6585 |
| Notes | 42 questions, 28 answerable measured. Exit 1 because of the 2 gate failures. **harborline_lexical_rescue** (new in Verbiage `f292525`): faithfulness 1.0 with 1 chunk, but the gate scored the answer as a refusal. **sampletown_garage_ceiling**: faithfulness 1.0 with 3 chunks, but the context was not judged relevant (it also failed in campaign 1's trial 2). Largest ether per question: duneville_west_stucco 691, hail_tile_gulfview 652, sample_road_roof 643, no_storm_damage_groveport 643, floor_tiles_storm 634. 5 answerable questions have 0 ether. |

**Adapter fix after this baseline:** `harborline_lexical_rescue` is a Verbiage retrieval probe (`expect_lexical_rescue: true`), not a user question, and Verbiage's own faithfulness eval excludes it. Its answer quoted Harborline correctly, then said the context had "no information about" the other probe terms, which `is_refusal` matches. tokenyield now skips these rows (`lexical_rescue_probe`). Expect the next full run to show 1 gate failure, 15 skipped, and answerable baseline tokens 1,701 lower, with `ether_tokens` unchanged (this row contributed 0). Compare trials against that run, not this baseline.

---

## B. Trials

Copy one block per single Verbiage change. Keep the change only if `ether_tokens` drops and both gate failures and errors stay at none.

### Trial 1

#### Verbiage changes (since previous measure)

| Field | Value |
|---|---|
| Theme | Retrieval: lock search to a single named property |
| Commits / when (UTC) | Verbiage `6200d9e` / 2026-12-13T16:30:51Z |

**Summary:**

- When a question names the street of exactly one indexed report and the request has no `doc_id`, `_retrieve_for_ask` locks the search to that report. A locked search keeps several passages from the one report instead of one passage per property.
- Targets `sampletown_garage_ceiling`: unlocked, `keep_best_passage_per_property` kept only the report's Conclusion chunk and dropped the Interior chunk with "drywall", filling the other slots with the duplicate Lakeside report and an unrelated one.
- Free retrieval check before the run (no LLM calls): 19 of 27 answerable questions lock, the 8 general and multi-property questions stay unlocked, and all 27 have `context_relevant = True`.

#### Measure result

| Field | Value |
|---|---|
| Measure datetime (UTC from report) | 2026-12-13T17:16:35Z |
| One-line label (`--change`) | Trial 1: lock search to named address (Verbiage 6200d9e) |
| Before `ether_tokens` | 12385 (campaign 2 baseline) |
| After `ether_tokens` | 3543 (rerun: 3711) |
| Delta (after − before) | −8842 (rerun: −8674) |
| Before / after `ether_cost_usd` | $0.0458 / $0.0118 (rerun: $0.0166) |
| Gate failures / errors | maple_lakeside_shingles / none (rerun: none / none) |
| Keep change? | Y: the full rerun at 2026-12-13T19:48:24Z has no gate failures or errors, and ether dropped 12385 → 3711 |
| Report path | runs/campaign2-trial1.json, runs/campaign2-trial1-rerun.json |
| Notes | First run with the #13 adapter fix (15 skipped, 27 answerable). `sampletown_garage_ceiling` now passes. Answerable baseline 61017 → 50516 prompt tokens (−10501; −8800 excluding harborline, which is now skipped). All LLM calls 254565 → 167094 tokens, $0.6585 → $0.4338. Ether fell mostly because locked questions no longer get the off-property passages ablation used to remove: 12 locked questions went to 1 chunk and 0 ether. The 8 unlocked questions are unchanged. New failure: `maple_lakeside_shingles` (now 2 chunks, both from its own report) scored faithfulness 0.67 with context relevant; it passed in the baseline with 3 chunks. A single-question rerun on 2026-12-13 (same 2 chunks, same 1833 prompt tokens, $0.0095) passed with faithfulness 1.0, so the failure did not reproduce. The rerun answer wrapped the report text in quotes, so `split_claims` judged only the quoted sentences (all ≥ 0.994). The trial's answer preview has no quote marks, so its claims were whole sentences, which is the likely source of the unsupported claim. This points to answer-format variance in Grok, not to the retrieval change. The full rerun matched the first run on every other question (same baseline tokens, ether and pass/fail); only `maple_lakeside_shingles` changed (fail → pass, ether 0 → 168). Compare Trial 2 against the rerun (3711). |

### Trial 2

#### Verbiage changes (since previous measure)

| Field | Value |
|---|---|
| Theme | ________ |
| Commits / when (UTC) | ________ |

**Summary:**

- ________

#### Measure result

| Field | Value |
|---|---|
| Measure datetime (UTC from report) | ________ |
| One-line label (`--change`) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Before / after `ether_cost_usd` | ________ / ________ |
| Gate failures / errors | ________ / ________ |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial 3

#### Verbiage changes (since previous measure)

| Field | Value |
|---|---|
| Theme | ________ |
| Commits / when (UTC) | ________ |

**Summary:**

- ________

#### Measure result

| Field | Value |
|---|---|
| Measure datetime (UTC from report) | ________ |
| One-line label (`--change`) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Before / after `ether_cost_usd` | ________ / ________ |
| Gate failures / errors | ________ / ________ |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Compact trial table

| # | Change @ (UTC) | Measure @ (UTC) | Theme / one-line | Before ether | After ether | Delta | Ether $ before → after | Gate + errors OK? | Keep? | Report |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | baseline | 2026-12-10T16:57:16Z | campaign2 baseline | — | 12385 | — | — → $0.0458 | N (2 gate failures) | — | campaign2-baseline.json |
| 1 | 2026-12-13T16:30:51Z | 2026-12-13T17:16:35Z | lock search to named address | 12385 | 3543 | −8842 | $0.0458 → $0.0118 | N (maple_lakeside_shingles) | — | campaign2-trial1.json |
| 1r | 2026-12-13T16:30:51Z | 2026-12-13T19:48:24Z | rerun of trial 1 (same commit) | 12385 | 3711 | −8674 | $0.0458 → $0.0166 | Y | Y | campaign2-trial1-rerun.json |
| 2 | ____ | ____ | ________ | ____ | ____ | ____ | ____ → ____ | Y/N | Y/N | ____ |
| 3 | ____ | ____ | ________ | ____ | ____ | ____ | ____ → ____ | Y/N | Y/N | ____ |

---

## C. What worked (kept changes)

| Trial | Theme | Commits | Ether Δ | Why it worked / notes |
|---|---|---|---|---|
| 1 | Lock search to a single named property | Verbiage `6200d9e` | −8674 | Questions naming one address stop receiving off-property passages, which were most of the ether; fixed `sampletown_garage_ceiling` by keeping both chunks of its report. |

Reverted / discarded: ________

---

## D. Stop checklist

- [ ] Suite `ether_tokens` near 0 (< 2000 or < 10% of answerable baseline)
- [ ] `gate_failures: none` and `errors: none`
- [ ] Last N trials show no further ether drop worth keeping (N = ________)
- [ ] Baseline and kept trials logged above, with Verbiage change summaries
- [ ] Final report path: ________
- [ ] Final `ether_tokens`: ________

**Decision:** stop / continue another campaign
