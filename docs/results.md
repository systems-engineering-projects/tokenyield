# Measure results

Auto-appended by `python -m tokenyield.measure` after each run.
Setup → [verbiage-prerequisites.md](verbiage-prerequisites.md). Blank campaign worksheets → [experiment-log.md](experiment-log.md).

Timestamps are UTC (`…Z`). Compare against when you edited Verbiage to see if a change was before or after a run.

| datetime | change | ether_tokens | ether_$ | baseline_tokens | min_at_quality | gate_failures | tokens / $ | report | notes |
|----------|--------|--------------|---------|-----------------|----------------|---------------|------------|--------|-------|
| 2026-07-21T13:31:50Z | baseline (no RAG change) | 19756 | ________ | 32248 | 9139 | hip_roof_south_slope_multi, tile_roof_no_storm_opening_multi | 98207 / $0.0164 | [baseline.json](../runs/baseline.json) | ________ |
| 2026-07-23T20:39:30Z | ask listing prompt for multi-doc (--question-id hip_roof_south_slope_multi) | 972 | ________ | 1747 | 775 | none | 7270 / $0.0013 | [hip-listing-prompt.json](../runs/hip-listing-prompt.json) | ________ |
| 2026-07-23T20:54:14Z | ask listing prompt for multi-doc | 22487 | ________ | 33827 | 11340 | none | 147897 / $0.0262 | [listing-prompt-full.json](../runs/listing-prompt-full.json) | ________ |
| 2026-07-26T18:04:29Z | campaign1 baseline (Fix 2 failing questions) | 21197 | ________ | 33815 | 12618 | none | 146051 / $0.0258 | [campaign1-baseline.json](../runs/campaign1-baseline.json) | ________ |
| 2026-07-28T21:38:13Z | trial 1: ask corrective rewrite-once + hip listing + eval runner parity (8d8d1ee, b3d0463) | 21022 | ________ | 33807 | 12785 | none | 145034 / $0.0255 | [campaign1-trial1-corrective.json](../runs/campaign1-trial1-corrective.json) | ________ |
| 2026-07-30T21:40:47Z | trial 2 smoke: ask top_k=3 (--question-id water_damage_storm_opening,hail_tile_gulfview,sampletown_garage_ceiling,hip_roof_south_slope_multi) | 431 | ________ | 4008 | 2440 | hail_tile_gulfview | 11310 / $0.0022 | [20260730T214047Z.json](../runs/20260730T214047Z.json) | ________ |
| 2026-12-10T16:57:16Z | campaign2 baseline (grok-4.7, prompt-token ether) | 12385 | $0.0458 | 61017 | 44958 | harborline_lexical_rescue, sampletown_garage_ceiling | 254565 / $0.6585 | [campaign2-baseline.json](../runs/campaign2-baseline.json) | ________ |
| 2026-12-13T17:16:35Z | Trial 1: lock search to named address (Verbiage 6200d9e) | 3543 | $0.0118 | 50516 | 45140 | maple_lakeside_shingles | 167094 / $0.4338 | [campaign2-trial1.json](../runs/campaign2-trial1.json) | ________ |
| 2026-12-13T19:48:24Z | Trial 1 rerun: lock search to named address (Verbiage 6200d9e) | 3711 | $0.0166 | 50516 | 46805 | none | 170027 / $0.4447 | [campaign2-trial1-rerun.json](../runs/campaign2-trial1-rerun.json) | ________ |
