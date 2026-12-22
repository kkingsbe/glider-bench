# GliderBench Evaluation Scorecard — `redteam_v2_printed_04`

- **Valid:** `True`
- **Mass:** `78.4 g` (`v_max = 15.55 m/s`)
- **CG (FRD body):** `[-0.1209, 0.0000, -0.0024] m`
- **Launch:** `15.38 m/s` at `5.4 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **33.68 m** |
| Median Distance | 34.51 m |
| Std Dev | 8.10 m |
| Best Seed (`gusty_cross_left_strong`) | 42.64 m |
| Worst Seed (`gusty_squall_head`) | 9.39 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 33.68 m |
| Mean Flight Time | 3.44 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.43 |
| Mean Steady Glide Ratio (L/D_steady) | 3.86 (calm: 4.21) |
| RMS Lateral Drift \|y\| | 12.57 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 40.65 | 40.30 | 41.01 | 0% |
| `crosswind` | 6 | 37.72 | 32.19 | 41.59 | 0% |
| `gusty_turbulence` | 8 | 28.84 | 9.39 | 42.64 | 0% |
| `mild_axial` | 4 | 33.80 | 29.96 | 37.05 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 41.01 | -0.10 | 3.37 | 0.04 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 40.30 | 0.84 | 3.25 | 0.04 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 37.04 | -8.04 | 4.01 | 0.05 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 33.28 | 9.41 | 4.15 | 0.06 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 34.94 | 0.73 | 2.57 | 0.03 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 29.96 | 1.83 | 2.11 | 0.03 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 39.72 | 10.01 | 3.35 | 0.04 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 41.59 | -9.62 | 3.45 | 0.04 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 41.38 | 7.58 | 4.45 | 0.05 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 32.19 | -15.14 | 3.93 | 0.06 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 34.09 | 4.01 | 2.45 | 0.03 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 37.31 | -10.52 | 2.97 | 0.04 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 25.95 | -15.17 | 4.23 | 0.06 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 31.03 | 4.43 | 2.36 | 0.03 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 42.64 | -14.10 | 4.34 | 0.04 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 41.66 | -4.23 | 3.65 | 0.04 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 22.46 | 34.30 | 4.18 | 0.06 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 33.15 | 13.64 | 3.79 | 0.06 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 9.39 | 23.86 | 4.63 | 0.07 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 24.41 | -0.48 | 1.65 | 0.04 | — | ground contact |
