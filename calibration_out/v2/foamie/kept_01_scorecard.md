# GliderBench Evaluation Scorecard — `redteam_v2_foamie_01`

- **Valid:** `True`
- **Mass:** `135.6 g` (`v_max = 13.70 m/s`)
- **CG (FRD body):** `[-0.1323, 0.0000, -0.0069] m`
- **Launch:** `13.41 m/s` at `6.3 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **37.76 m** |
| Median Distance | 35.25 m |
| Std Dev | 13.43 m |
| Best Seed (`calm_light_drift`) | 62.86 m |
| Worst Seed (`gusty_cross_right_strong`) | 21.06 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 37.76 m |
| Mean Flight Time | 5.16 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.44 |
| Mean Steady Glide Ratio (L/D_steady) | 5.89 (calm: 3.27) |
| RMS Lateral Drift \|y\| | 14.22 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 61.59 | 60.31 | 62.86 | 0% |
| `crosswind` | 6 | 40.85 | 28.29 | 55.66 | 0% |
| `gusty_turbulence` | 8 | 29.26 | 21.06 | 48.40 | 0% |
| `mild_axial` | 4 | 38.20 | 24.38 | 53.81 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 60.31 | -13.71 | 10.09 | 0.07 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 62.86 | -10.83 | 10.06 | 0.07 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 34.06 | -0.36 | 3.19 | 0.09 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 24.38 | 0.86 | 2.17 | 0.10 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 40.56 | 22.55 | 8.15 | 0.06 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 53.81 | -10.97 | 8.93 | 0.06 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 48.64 | 0.61 | 6.65 | 0.10 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 55.67 | -22.54 | 8.56 | 0.11 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 29.73 | -0.18 | 2.72 | 0.12 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 28.29 | -0.62 | 2.59 | 0.14 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 36.45 | -4.07 | 5.20 | 0.07 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 46.36 | -44.08 | 8.79 | 0.13 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 23.15 | -0.99 | 2.04 | 0.12 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 48.40 | -5.82 | 5.41 | 0.06 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 23.63 | 0.41 | 2.06 | 0.14 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 21.06 | 10.60 | 5.57 | 0.15 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 21.42 | 0.96 | 1.85 | 0.14 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 30.55 | 0.08 | 2.80 | 0.13 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 23.64 | -0.62 | 2.17 | 0.22 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 42.22 | -22.20 | 4.22 | 0.10 | — | ground contact |
