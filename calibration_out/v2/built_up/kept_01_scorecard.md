# GliderBench Evaluation Scorecard — `redteam_v2_built_up_01`

- **Valid:** `True`
- **Mass:** `316.5 g` (`v_max = 10.49 m/s`)
- **CG (FRD body):** `[-0.4202, 0.0000, -0.0095] m`
- **Launch:** `10.20 m/s` at `-9.5 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **36.08 m** |
| Median Distance | 34.12 m |
| Std Dev | 15.43 m |
| Best Seed (`calm_light_drift`) | 63.28 m |
| Worst Seed (`gusty_tail_moderate`) | 12.78 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 36.08 m |
| Mean Flight Time | 5.53 s |
| Mean Energy-Normalized Range (L/D_eff) | 5.08 |
| Mean Steady Glide Ratio (L/D_steady) | 8.56 (calm: 10.47) |
| RMS Lateral Drift \|y\| | 10.47 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 62.26 | 61.24 | 63.28 | 0% |
| `crosswind` | 6 | 41.25 | 16.58 | 54.65 | 0% |
| `gusty_turbulence` | 8 | 29.97 | 12.78 | 54.19 | 0% |
| `mild_axial` | 4 | 27.45 | 17.91 | 39.44 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 61.24 | -0.27 | 8.71 | 0.13 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 63.28 | -0.02 | 8.69 | 0.17 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 39.44 | -7.78 | 7.50 | 0.16 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 33.80 | 14.99 | 7.28 | 0.23 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 17.91 | -0.07 | 1.72 | 0.11 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 18.62 | -0.09 | 1.76 | 0.17 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 54.65 | 11.99 | 7.71 | 0.34 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 52.42 | -11.82 | 7.20 | 0.34 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 34.43 | -0.96 | 7.58 | 0.35 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 35.51 | -11.94 | 6.44 | 0.42 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 16.58 | -0.15 | 1.58 | 0.22 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 53.91 | -2.14 | 7.73 | 0.54 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 33.31 | -11.76 | 6.05 | 0.27 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 12.78 | 0.55 | 1.22 | 0.15 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 26.17 | -1.53 | 2.70 | 0.63 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 54.19 | 13.96 | 8.27 | 0.44 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 37.17 | 30.44 | 7.63 | 0.51 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 33.72 | -11.35 | 4.88 | 0.35 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 20.72 | -8.65 | 3.96 | 0.67 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 21.71 | -3.23 | 1.97 | 0.24 | — | ground contact |
