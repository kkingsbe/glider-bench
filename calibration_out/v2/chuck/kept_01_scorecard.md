# GliderBench Evaluation Scorecard — `redteam_v2_chuck_01`

- **Valid:** `True`
- **Mass:** `23.9 g` (`v_max = 18.27 m/s`)
- **CG (FRD body):** `[-0.0213, 0.0000, -0.0002] m`
- **Launch:** `18.13 m/s` at `-7.6 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **44.15 m** |
| Median Distance | 48.36 m |
| Std Dev | 10.97 m |
| Best Seed (`gusty_cross_right_strong`) | 58.87 m |
| Worst Seed (`gusty_squall_cross`) | 16.58 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 44.15 m |
| Mean Flight Time | 3.95 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.38 |
| Mean Steady Glide Ratio (L/D_steady) | 8.64 (calm: 7.60) |
| RMS Lateral Drift \|y\| | 10.47 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 51.59 | 51.15 | 52.03 | 0% |
| `crosswind` | 6 | 49.76 | 43.69 | 53.63 | 0% |
| `gusty_turbulence` | 8 | 37.72 | 16.58 | 58.87 | 0% |
| `mild_axial` | 4 | 44.88 | 34.14 | 52.55 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 52.03 | -0.02 | 3.85 | 0.07 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 51.15 | 0.24 | 3.70 | 0.07 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 52.56 | -1.21 | 4.76 | 0.07 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 48.71 | 4.21 | 4.87 | 0.08 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 44.10 | -0.10 | 2.88 | 0.07 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 34.14 | 0.17 | 2.08 | 0.08 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 53.63 | 4.01 | 4.07 | 0.08 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 52.72 | -3.73 | 3.97 | 0.07 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 49.94 | -3.98 | 4.95 | 0.07 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 49.20 | -4.82 | 4.75 | 0.08 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 43.69 | 0.67 | 2.83 | 0.08 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 49.39 | -4.18 | 3.55 | 0.06 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 45.06 | -12.92 | 5.07 | 0.09 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 35.96 | 1.92 | 2.24 | 0.12 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 45.02 | 2.12 | 4.65 | 0.08 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 58.87 | 6.38 | 4.93 | 0.07 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 34.55 | 34.37 | 5.81 | 0.15 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 48.01 | -10.50 | 4.39 | 0.09 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 17.66 | -24.08 | 4.72 | 0.10 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 16.58 | -0.05 | 0.94 | 0.07 | — | ground contact |
