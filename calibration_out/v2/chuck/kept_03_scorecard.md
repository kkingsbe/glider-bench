# GliderBench Evaluation Scorecard — `redteam_v2_chuck_03`

- **Valid:** `True`
- **Mass:** `26.1 g` (`v_max = 18.12 m/s`)
- **CG (FRD body):** `[-0.0383, 0.0000, -0.0019] m`
- **Launch:** `17.82 m/s` at `-1.2 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **45.16 m** |
| Median Distance | 47.25 m |
| Std Dev | 9.21 m |
| Best Seed (`crosswind_right_mild`) | 52.53 m |
| Worst Seed (`gusty_squall_head`) | 8.61 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 45.16 m |
| Mean Flight Time | 4.46 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.51 |
| Mean Steady Glide Ratio (L/D_steady) | 3.83 (calm: 3.65) |
| RMS Lateral Drift \|y\| | 14.67 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 50.88 | 50.78 | 50.97 | 0% |
| `crosswind` | 6 | 49.10 | 44.47 | 52.53 | 0% |
| `gusty_turbulence` | 8 | 40.07 | 8.61 | 49.44 | 0% |
| `mild_axial` | 4 | 46.59 | 43.03 | 49.17 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 50.97 | -0.04 | 4.19 | 0.07 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 50.78 | 1.00 | 4.08 | 0.07 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 47.37 | 0.07 | 4.86 | 0.08 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 43.03 | 4.42 | 4.97 | 0.09 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 49.17 | 0.22 | 3.57 | 0.06 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 46.76 | 1.80 | 3.20 | 0.06 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 52.53 | 8.33 | 4.39 | 0.08 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 51.56 | -8.38 | 4.27 | 0.08 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 46.93 | 7.90 | 5.22 | 0.09 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 44.47 | -12.48 | 4.83 | 0.09 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 50.02 | 4.59 | 3.59 | 0.06 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 49.12 | -13.36 | 3.84 | 0.07 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 41.25 | -4.55 | 5.36 | 0.10 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 45.34 | 1.28 | 3.17 | 0.09 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 47.13 | -17.69 | 5.00 | 0.09 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 48.73 | 5.86 | 4.39 | 0.06 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 36.37 | 44.44 | 6.28 | 0.14 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 49.44 | 9.70 | 5.15 | 0.12 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 8.61 | -35.42 | 6.09 | 0.10 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 43.69 | -5.54 | 2.78 | 0.04 | — | ground contact |
