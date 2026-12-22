# GliderBench Evaluation Scorecard — `redteam_v2_open_02`

- **Valid:** `True`
- **Mass:** `102.8 g` (`v_max = 14.68 m/s`)
- **CG (FRD body):** `[-0.2423, 0.0000, -0.0020] m`
- **Launch:** `13.48 m/s` at `0.3 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **42.63 m** |
| Median Distance | 43.53 m |
| Std Dev | 9.97 m |
| Best Seed (`gusty_cross_right_strong`) | 60.28 m |
| Worst Seed (`gusty_squall_cross`) | 18.86 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 42.63 m |
| Mean Flight Time | 4.61 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.85 |
| Mean Steady Glide Ratio (L/D_steady) | 7.63 (calm: 6.94) |
| RMS Lateral Drift \|y\| | 12.43 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 52.42 | 52.12 | 52.71 | 0% |
| `crosswind` | 6 | 46.90 | 40.85 | 55.41 | 0% |
| `gusty_turbulence` | 8 | 36.89 | 18.86 | 60.28 | 0% |
| `mild_axial` | 4 | 42.82 | 37.86 | 47.84 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 52.71 | 0.20 | 4.96 | 0.03 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 52.12 | 0.26 | 4.80 | 0.03 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 47.84 | -6.69 | 5.65 | 0.03 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 39.53 | 19.38 | 5.59 | 0.04 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 46.05 | 0.75 | 3.83 | 0.03 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 37.86 | 0.44 | 2.98 | 0.03 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 55.41 | 7.28 | 5.28 | 0.03 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 53.46 | -6.09 | 4.98 | 0.03 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 40.85 | -8.90 | 5.58 | 0.03 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 43.56 | -15.45 | 5.37 | 0.03 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 44.63 | 1.33 | 3.63 | 0.03 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 43.50 | -9.09 | 3.65 | 0.03 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 38.99 | -17.88 | 5.78 | 0.04 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 37.84 | 2.50 | 3.00 | 0.03 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 38.38 | 5.83 | 3.97 | 0.04 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 60.28 | 3.68 | 6.27 | 0.04 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 30.70 | 37.18 | 5.63 | 0.06 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 46.19 | -11.86 | 5.33 | 0.04 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 23.92 | -16.60 | 4.50 | 0.06 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 18.86 | -1.59 | 1.38 | 0.03 | — | ground contact |
