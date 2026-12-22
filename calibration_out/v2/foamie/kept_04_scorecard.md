# GliderBench Evaluation Scorecard — `redteam_v2_foamie_04`

- **Valid:** `True`
- **Mass:** `174.1 g` (`v_max = 12.78 m/s`)
- **CG (FRD body):** `[-0.1029, 0.0000, -0.0033] m`
- **Launch:** `12.32 m/s` at `3.1 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **35.65 m** |
| Median Distance | 37.49 m |
| Std Dev | 9.03 m |
| Best Seed (`crosswind_right_mild`) | 46.85 m |
| Worst Seed (`gusty_squall_head`) | 9.54 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 35.65 m |
| Mean Flight Time | 4.54 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.74 |
| Mean Steady Glide Ratio (L/D_steady) | 7.00 (calm: 9.47) |
| RMS Lateral Drift \|y\| | 12.82 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 43.64 | 43.05 | 44.24 | 0% |
| `crosswind` | 6 | 41.21 | 37.71 | 46.85 | 0% |
| `gusty_turbulence` | 8 | 28.45 | 9.54 | 39.61 | 0% |
| `mild_axial` | 4 | 37.73 | 33.99 | 43.81 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 44.24 | -0.43 | 4.62 | 0.02 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 43.05 | 0.11 | 4.40 | 0.02 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 43.81 | -6.43 | 5.93 | 0.03 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 35.85 | 15.01 | 5.61 | 0.03 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 37.27 | 0.16 | 3.46 | 0.02 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 33.99 | 1.24 | 3.03 | 0.03 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 46.85 | 6.82 | 5.01 | 0.06 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 46.20 | -7.10 | 4.92 | 0.07 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 38.64 | -4.10 | 5.84 | 0.06 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 39.06 | -14.24 | 5.56 | 0.09 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 37.71 | 2.23 | 3.45 | 0.04 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 38.77 | -13.89 | 3.91 | 0.10 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 36.63 | -8.25 | 5.36 | 0.06 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 31.46 | 1.21 | 2.76 | 0.02 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 30.24 | 5.33 | 3.77 | 0.09 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 39.61 | 14.75 | 4.49 | 0.10 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 17.30 | 41.27 | 5.99 | 0.07 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 35.98 | -10.51 | 4.77 | 0.06 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 9.54 | -18.32 | 5.61 | 0.21 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 26.83 | -6.22 | 2.21 | 0.06 | — | ground contact |
