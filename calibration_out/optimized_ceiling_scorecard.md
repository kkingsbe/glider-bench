# GliderBench Evaluation Scorecard — `optimized_ceiling`

- **Valid:** `True`
- **Mass:** `98.1 g` (`v_max = 14.83 m/s`)
- **CG (FRD body):** `[-0.0869, 0.0000, -0.0106] m`
- **Launch:** `14.55 m/s` at `11.5 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **24.36 m** |
| Median Distance | 25.06 m |
| Std Dev | 17.23 m |
| Best Seed (`gusty_tail_moderate`) | 73.68 m |
| Worst Seed (`gusty_quartering_high_shear`) | 0.00 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 24.36 m |
| Mean Flight Time | 5.96 s |
| Mean Energy-Normalized Range (L/D_eff) | 1.93 |
| Mean Steady Glide Ratio (L/D_steady) | 2.40 (calm: 1.19) |
| RMS Lateral Drift \|y\| | 18.50 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 27.36 | 26.97 | 27.75 | 0% |
| `crosswind` | 6 | 28.58 | 13.99 | 56.73 | 0% |
| `gusty_turbulence` | 8 | 20.10 | 0.00 | 73.68 | 0% |
| `mild_axial` | 4 | 25.07 | 13.75 | 36.26 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 26.97 | -0.51 | 5.03 | 0.15 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 27.75 | 0.97 | 4.97 | 0.14 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 18.94 | -0.59 | 5.49 | 0.33 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 13.75 | 10.24 | 5.74 | 0.58 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 31.34 | 0.92 | 4.71 | 0.13 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 36.26 | 1.87 | 4.54 | 0.21 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 26.10 | 10.62 | 5.13 | 0.23 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 25.34 | -10.06 | 5.07 | 0.15 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 15.32 | 5.52 | 5.49 | 0.36 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 13.99 | -8.23 | 5.55 | 0.41 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 34.03 | 9.43 | 4.90 | 0.15 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 56.73 | -55.08 | 9.73 | 0.15 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 4.07 | -2.66 | 5.77 | 0.63 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 73.68 | 12.44 | 9.00 | 0.33 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 10.53 | -32.92 | 5.04 | 0.28 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 24.78 | 31.51 | 4.84 | 0.44 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | -9.96 | 23.79 | 6.94 | 1.33 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 20.05 | -9.31 | 5.07 | 1.09 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | -102.31 | 3.96 | 12.22 | 0.46 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 27.66 | -19.74 | 4.00 | 0.28 | — | ground contact |
