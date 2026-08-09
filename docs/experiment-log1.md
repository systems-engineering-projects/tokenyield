# Experiment log

Fill-in charts for a TokenYield measure session on Verbiage / TrueAI.  
Companion: [measure-runbook.md](measure-runbook.md).

Copy this file (or duplicate the tables below) per campaign. One change per trial.

Between the baseline and each trial, record **what you changed in the target app** (commits, times, behavior) so you can see later which edits actually moved ether.

---

## Session


| Field                      | Value                                                             |
| -------------------------- | ----------------------------------------------------------------- |
| Campaign name              | Fix 2 failing questions                                           |
| Operator                   | rebeccaclarke                                                     |
| Target app                 | Verbiage / TrueAI                                                 |
| `VERBIAGE_ROOT`            | `/Users/rebeccaclarke/a_new_projects_folder/verbiage`              |
| Python used                | `$VERBIAGE_ROOT/.venv/bin/python` (3.14.4)                        |
| Model (`LLM_OPENAI_MODEL`) | `gpt-4o-mini` (unset → default)                                   |
| Near-zero target           | ether < 2000 **or** < 10% of baseline answerable tokens           |


---

## A. Baseline


| Field                   | Value                                              |
| ----------------------- | -------------------------------------------------- |
| Datetime (UTC)          | 2026-07-26T18:04:29Z                               |
| `VERBIAGE_ROOT`         | `/Users/rebeccaclarke/a_new_projects_folder/verbiage` |
| Command                 | `python -m tokenyield.measure` (+ flags: `--change "campaign1 baseline (Fix 2 failing questions)" --out runs/campaign1-baseline.json`) |
| Report path             | `runs/campaign1-baseline.json`                     |
| `ether_tokens`          | 21197                                              |
| `baseline_tokens (ans)` | 33815                                              |
| `min_tokens_at_quality` | 12618                                              |
| Gate failures           | none                                               |
| Skipped                 | wyoming_hail, earthquake_foundation, nearby_ian_sampletown, nearby_ian_willow, wildfire_california_ash, tornado_oklahoma, solar_panel_hail, asbestos_survey, snow_load_alaska, flood_payout_amount, lightning_electronics, termite_damage |
| Total tokens / $        | 146051 / $0.0258                                   |
| Notes                   | Current Verbiage state (listing-prompt era still on). Gates already green — campaign title is historical; next work is ether reduction. Also logged in docs/results.md. |


---

## B. Trials

Repeat one block per single Verbiage change (or one coherent batch you measured together).

### Trial 1

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | Ask / retrieval changes |
| Commits / when (UTC) | `8d8d1ee` — 2026-07-27 ~15:54 UTC; `b3d0463` — 2026-07-27 ~16:11 UTC |
| Keep? | Y |

**Summary:**

- **`8d8d1ee` — 2026-07-27 ~15:54 UTC** — Production Ask: added `app/corrective.py` (rewrite-once on soft refuse); wired corrective into `app/main.py`; hip listing prompt in `_ask_prompt_from_chunks`; RetrievalDebug + chat UX for retries.
- **`b3d0463` — 2026-07-27 ~16:11 UTC** — Eval only: `tests/eval/runner.py` uses the same rewrite-once path (so the gate matches production). No further production Ask logic here.

**Detail:**

```
Production Ask changes (8d8d1ee):
- Added app/corrective.py (rewrite-once on soft refuse)
- Wired corrective into app/main.py
- Hip listing prompt in _ask_prompt_from_chunks
- RetrievalDebug + chat UX for retries

Eval parity (b3d0463):
- tests/eval/runner.py shares rewrite-once path with production
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | 2026-07-28T21:38:13Z |
| One-line label (for `--change` / compact table) | trial 1: ask corrective rewrite-once + hip listing + eval runner parity (8d8d1ee, b3d0463) |
| Before `ether_tokens` | 21197 |
| After `ether_tokens` | 21022 |
| Delta (after − before) | −175 |
| Gate still pass? | Y |
| Keep change? | Y |
| Report path | `runs/campaign1-trial1-corrective.json` |
| Notes | Small ether win; gates still none. Changes landed after campaign1 baseline (2026-07-26T18:04:29Z). Measured Ask+eval commits as one trial. |

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ |
| Commits / when (UTC) | ________ |
| Keep? | Y / N |

**Summary:**

- ________

**Detail** (optional):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ |
| Commits / when (UTC) | ________ |
| Keep? | Y / N |

**Summary:**

- ________

**Detail** (optional):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ |
| Commits / when (UTC) | ________ |
| Keep? | Y / N |

**Summary:**

- ________

**Detail** (optional):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Compact trial table (optional)

| # | Change @ (UTC) | Measure @ (UTC) | Theme / one-line | Before ether | After ether | Delta | Gate OK? | Keep? | Report |
|---|----------------|-----------------|------------------|--------------|-------------|-------|----------|-------|--------|
| 1 | 2026-07-27T15:54Z / 16:11Z | 2026-07-28T21:38:13Z | Ask / retrieval: corrective + hip listing + eval parity | 21197 | 21022 | −175 | Y | Y | campaign1-trial1-corrective.json |
| 2 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 3 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 4 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 5 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 6 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 7 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 8 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |

---

## C. What worked (kept changes)

| Trial | Theme | Commits | Ether Δ | Why it worked / notes |
|-------|-------|---------|---------|------------------------|
| 1 | Ask / retrieval | 8d8d1ee, b3d0463 | −175 | Corrective rewrite-once + hip listing + eval parity; small ether drop, gates green — keep |
| ____ | ________ | ________ | ____ | ________ |
| ____ | ________ | ________ | ____ | ________ |

Reverted / discarded (optional): ________

---

## D. Stop checklist

- [ ] Suite `ether_tokens` near 0 (hit target: < 2000 or < 10% of answerable baseline)
- [ ] `gate_failures: none`
- [ ] Last N trials show no further ether drop worth keeping (N = ________)
- [ ] Baseline + kept trials logged above (incl. target-app change summaries)
- [ ] Final report path: ________
- [ ] Final `ether_tokens`: ________

**Decision:** stop / continue another campaign (circle one)
