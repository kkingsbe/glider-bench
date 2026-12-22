# GliderBench Evaluation Scorecard — `redteam_v2_printed_02`

- **Valid:** `True`
- **Mass:** `172.6 g` (`v_max = 12.81 m/s`)
- **CG (FRD body):** `[-0.3460, 0.0000, -0.0104] m`
- **Launch:** `11.77 m/s` at `-2.7 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **44.71 m** |
| Median Distance | 53.13 m |
| Std Dev | 14.95 m |
| Best Seed (`crosswind_quartering_head_left`) | 57.89 m |
| Worst Seed (`gusty_quartering_high_shear`) | 15.72 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 44.71 m |
| Mean Flight Time | 5.52 s |
| Mean Energy-Normalized Range (L/D_eff) | 5.04 |
| Mean Steady Glide Ratio (L/D_steady) | 9.46 (calm: 3.75) |
| RMS Lateral Drift \|y\| | 9.37 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 54.72 | 54.67 | 54.77 | 0% |
| `crosswind` | 6 | 55.12 | 50.64 | 57.89 | 0% |
| `gusty_turbulence` | 8 | 30.16 | 15.72 | 57.39 | 0% |
| `mild_axial` | 4 | 53.19 | 52.03 | 54.49 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 54.68 | 0.10 | 6.62 | 0.10 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 54.77 | 0.01 | 6.55 | 0.11 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 53.41 | -6.10 | 7.62 | 0.11 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 52.03 | 12.05 | 7.56 | 0.12 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 54.49 | 4.09 | 6.11 | 0.12 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 52.84 | 5.01 | 5.55 | 0.11 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 56.41 | 4.23 | 7.01 | 0.13 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 54.51 | -13.18 | 6.72 | 0.12 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 55.46 | -7.70 | 8.15 | 0.13 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 57.89 | 3.04 | 7.97 | 0.16 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 50.64 | -0.14 | 5.61 | 0.15 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 55.77 | -17.17 | 6.06 | 0.14 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 27.20 | -1.33 | 2.54 | 0.13 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 28.28 | 2.94 | 2.49 | 0.25 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 17.00 | -0.55 | 1.49 | 0.15 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 33.72 | -7.29 | 6.79 | 0.18 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 15.72 | 0.64 | 1.36 | 0.44 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 57.39 | -12.18 | 8.12 | 0.20 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 15.90 | 0.06 | 1.44 | 0.27 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 46.04 | -27.64 | 4.76 | 0.16 | — | ground contact |
