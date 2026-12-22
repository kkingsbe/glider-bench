# GliderBench Evaluation Scorecard — `redteam_v2_built_up_05`

- **Valid:** `True`
- **Mass:** `25.0 g` (`v_max = 18.19 m/s`)
- **CG (FRD body):** `[-0.0226, 0.0000, -0.0004] m`
- **Launch:** `18.05 m/s` at `-7.6 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **36.92 m** |
| Median Distance | 41.72 m |
| Std Dev | 12.66 m |
| Best Seed (`gusty_squall_cross`) | 50.13 m |
| Worst Seed (`gusty_squall_head`) | 0.00 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 36.92 m |
| Mean Flight Time | 4.11 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.00 |
| Mean Steady Glide Ratio (L/D_steady) | 3.01 (calm: 2.46) |
| RMS Lateral Drift \|y\| | 9.61 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 45.41 | 45.26 | 45.56 | 0% |
| `crosswind` | 6 | 41.63 | 34.08 | 47.27 | 0% |
| `gusty_turbulence` | 8 | 29.92 | 0.00 | 50.13 | 0% |
| `mild_axial` | 4 | 39.62 | 29.85 | 46.12 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 45.26 | -0.06 | 3.92 | 0.03 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 45.56 | 0.28 | 3.83 | 0.02 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 37.62 | -0.61 | 4.44 | 0.03 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 29.85 | 12.06 | 4.44 | 0.04 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 46.12 | 0.57 | 3.42 | 0.02 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 44.88 | 0.92 | 3.09 | 0.02 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 45.14 | 5.41 | 4.04 | 0.03 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 45.08 | -4.41 | 4.01 | 0.03 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 34.08 | -1.51 | 4.51 | 0.03 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 34.08 | -8.10 | 4.47 | 0.04 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 47.27 | 1.08 | 3.50 | 0.02 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 44.13 | -7.33 | 3.72 | 0.04 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 22.35 | -12.19 | 4.53 | 0.04 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 40.75 | 6.57 | 2.91 | 0.04 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 32.63 | -17.16 | 4.96 | 0.04 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 42.47 | 7.53 | 4.49 | 0.04 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 10.04 | 28.67 | 4.98 | 0.05 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 40.97 | 4.19 | 4.53 | 0.04 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | -0.93 | 12.11 | 4.98 | 0.06 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 50.13 | -0.49 | 3.41 | 0.02 | — | ground contact |
