# GliderBench Evaluation Scorecard — `redteam_v2_printed_01`

- **Valid:** `True`
- **Mass:** `94.2 g` (`v_max = 14.97 m/s`)
- **CG (FRD body):** `[-0.2380, 0.0000, -0.0022] m`
- **Launch:** `13.75 m/s` at `0.3 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **41.46 m** |
| Median Distance | 45.39 m |
| Std Dev | 9.86 m |
| Best Seed (`mild_headwind_steady`) | 53.32 m |
| Worst Seed (`gusty_squall_cross`) | 17.40 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 41.46 m |
| Mean Flight Time | 4.13 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.62 |
| Mean Steady Glide Ratio (L/D_steady) | 9.89 (calm: 14.70) |
| RMS Lateral Drift \|y\| | 11.36 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 49.23 | 47.93 | 50.53 | 0% |
| `crosswind` | 6 | 43.95 | 30.55 | 52.35 | 0% |
| `gusty_turbulence` | 8 | 37.89 | 17.40 | 52.82 | 0% |
| `mild_axial` | 4 | 40.96 | 29.25 | 53.32 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 50.53 | 0.17 | 4.37 | 0.06 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 47.93 | 0.29 | 4.05 | 0.06 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 53.32 | -5.92 | 5.89 | 0.07 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 46.39 | 16.44 | 5.88 | 0.08 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 34.90 | 0.08 | 2.71 | 0.06 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 29.25 | 0.26 | 2.21 | 0.06 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 52.35 | 3.70 | 4.54 | 0.06 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 47.80 | -3.96 | 4.05 | 0.06 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 48.56 | -8.29 | 5.64 | 0.07 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 49.26 | -13.52 | 5.52 | 0.08 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 30.55 | 0.59 | 2.33 | 0.07 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 35.20 | -3.10 | 2.75 | 0.07 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 44.40 | -16.71 | 5.85 | 0.09 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 28.03 | 1.25 | 2.12 | 0.07 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 36.45 | 2.87 | 3.21 | 0.09 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 48.07 | 1.13 | 4.03 | 0.08 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 52.82 | 31.72 | 6.76 | 0.13 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 42.63 | -10.93 | 4.33 | 0.10 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 33.36 | -23.78 | 5.16 | 0.13 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 17.40 | -1.19 | 1.25 | 0.07 | — | ground contact |
