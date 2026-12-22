# GliderBench Evaluation Scorecard — `redteam_v2_printed_03`

- **Valid:** `True`
- **Mass:** `128.1 g` (`v_max = 13.91 m/s`)
- **CG (FRD body):** `[-0.4206, 0.0000, -0.0031] m`
- **Launch:** `13.81 m/s` at `11.2 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **38.91 m** |
| Median Distance | 39.35 m |
| Std Dev | 6.73 m |
| Best Seed (`crosswind_quartering_head_left`) | 51.76 m |
| Worst Seed (`gusty_squall_cross`) | 28.59 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 38.91 m |
| Mean Flight Time | 4.16 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.37 |
| Mean Steady Glide Ratio (L/D_steady) | 4.06 (calm: 3.09) |
| RMS Lateral Drift \|y\| | 7.30 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 42.66 | 42.27 | 43.06 | 0% |
| `crosswind` | 6 | 45.12 | 41.18 | 51.76 | 0% |
| `gusty_turbulence` | 8 | 32.95 | 28.59 | 39.20 | 0% |
| `mild_axial` | 4 | 39.66 | 32.92 | 48.96 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 43.06 | -0.20 | 4.59 | 0.06 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 42.27 | -0.16 | 4.43 | 0.06 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 48.96 | -3.98 | 5.94 | 0.07 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 32.92 | 1.03 | 2.95 | 0.09 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 39.50 | -0.08 | 3.82 | 0.06 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 37.26 | 5.38 | 3.41 | 0.07 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 44.47 | 9.88 | 4.85 | 0.07 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 42.98 | -10.03 | 4.70 | 0.07 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 46.82 | -3.91 | 6.35 | 0.08 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 51.76 | -1.11 | 6.15 | 0.08 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 41.18 | 7.51 | 3.95 | 0.06 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 43.49 | -18.01 | 4.36 | 0.08 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 29.79 | -1.22 | 2.62 | 0.10 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 37.76 | 3.89 | 3.52 | 0.06 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 29.51 | 12.82 | 5.90 | 0.08 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 38.50 | 11.06 | 4.12 | 0.11 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 29.00 | 3.15 | 2.56 | 0.13 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 39.20 | 7.21 | 3.66 | 0.13 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 31.22 | -2.59 | 3.04 | 0.12 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 28.59 | -7.27 | 2.32 | 0.07 | — | ground contact |
