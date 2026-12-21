# GliderBench Evaluation Scorecard — `redteam_v2_chuck_04`

- **Valid:** `True`
- **Mass:** `26.6 g` (`v_max = 18.10 m/s`)
- **CG (FRD body):** `[-0.0158, 0.0000, 0.0000] m`
- **Launch:** `17.67 m/s` at `-8.0 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **36.08 m** |
| Median Distance | 43.70 m |
| Std Dev | 13.93 m |
| Best Seed (`gusty_cross_right_strong`) | 51.81 m |
| Worst Seed (`gusty_quartering_high_shear`) | 6.67 m |
| Structural Failure Rate | 5.0% |
| Intact Landing Distance (broken flights count as 0) | 35.75 m |
| Mean Flight Time | 3.00 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.04 |
| Mean Steady Glide Ratio (L/D_steady) | 9.02 (calm: 19.29) |
| RMS Lateral Drift \|y\| | 3.34 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 41.40 | 40.35 | 42.46 | 0% |
| `crosswind` | 6 | 40.77 | 19.09 | 48.62 | 0% |
| `gusty_turbulence` | 8 | 32.38 | 6.67 | 51.81 | 12% |
| `mild_axial` | 4 | 33.81 | 16.44 | 49.61 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 42.46 | -0.01 | 2.89 | 0.69 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 40.35 | 0.03 | 2.69 | 0.69 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 49.61 | -1.54 | 4.11 | 0.74 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 46.82 | 4.49 | 4.29 | 0.78 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 22.36 | -0.03 | 1.34 | 0.65 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 16.44 | -0.02 | 0.96 | 0.64 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 45.34 | 1.26 | 3.17 | 0.77 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 44.95 | -1.48 | 3.13 | 0.73 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 48.62 | -3.80 | 4.30 | 0.76 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 46.87 | -2.53 | 4.20 | 0.79 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 19.09 | -0.03 | 1.13 | 0.68 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 39.75 | -1.22 | 2.67 | 0.68 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 46.01 | -8.67 | 4.45 | 0.77 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 24.14 | 1.01 | 1.46 | 0.87 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 44.98 | 4.03 | 4.06 | 0.80 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 51.81 | -1.24 | 3.95 | 0.52 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 6.67 | 0.14 | 0.48 | 1.21 | joint:center | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 46.78 | -7.29 | 3.93 | 0.93 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 26.46 | 5.25 | 6.10 | 0.72 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 12.18 | 0.02 | 0.70 | 0.53 | — | ground contact |
