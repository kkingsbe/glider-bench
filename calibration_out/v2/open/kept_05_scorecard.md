# GliderBench Evaluation Scorecard — `redteam_v2_open_05`

- **Valid:** `True`
- **Mass:** `26.6 g` (`v_max = 18.10 m/s`)
- **CG (FRD body):** `[-0.0158, 0.0000, 0.0000] m`
- **Launch:** `17.67 m/s` at `-8.0 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **35.21 m** |
| Median Distance | 42.97 m |
| Std Dev | 14.32 m |
| Best Seed (`gusty_cross_right_strong`) | 51.02 m |
| Worst Seed (`gusty_quartering_high_shear`) | 6.67 m |
| Structural Failure Rate | 5.0% |
| Intact Landing Distance (broken flights count as 0) | 34.88 m |
| Mean Flight Time | 2.93 s |
| Mean Energy-Normalized Range (L/D_eff) | 1.99 |
| Mean Steady Glide Ratio (L/D_steady) | 9.20 (calm: 19.84) |
| RMS Lateral Drift \|y\| | 6.38 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 40.59 | 39.49 | 41.69 | 0% |
| `crosswind` | 6 | 40.30 | 18.67 | 48.39 | 0% |
| `gusty_turbulence` | 8 | 30.92 | 6.67 | 51.02 | 12% |
| `mild_axial` | 4 | 33.47 | 16.22 | 49.32 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 41.69 | -0.01 | 2.83 | 0.66 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 39.49 | 0.02 | 2.63 | 0.66 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 49.32 | -1.57 | 4.06 | 0.71 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 46.70 | 4.45 | 4.26 | 0.75 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 21.62 | -0.03 | 1.30 | 0.62 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 16.22 | -0.02 | 0.95 | 0.61 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 44.64 | 1.13 | 3.11 | 0.73 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 44.26 | -1.35 | 3.07 | 0.69 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 48.39 | -3.86 | 4.26 | 0.73 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 46.77 | -2.77 | 4.17 | 0.75 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 18.67 | -0.04 | 1.10 | 0.65 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 39.06 | -1.14 | 2.62 | 0.65 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 45.68 | -8.65 | 4.39 | 0.74 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 23.65 | 0.98 | 1.43 | 0.83 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 44.75 | 4.22 | 4.01 | 0.76 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 51.02 | -1.29 | 3.86 | 0.50 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 6.67 | 0.14 | 0.48 | 1.16 | joint:center | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 46.54 | -7.20 | 3.89 | 0.89 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 16.94 | -24.84 | 5.42 | 0.70 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 12.11 | 0.02 | 0.70 | 0.51 | — | ground contact |
