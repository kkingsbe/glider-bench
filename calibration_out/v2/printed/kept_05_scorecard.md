# GliderBench Evaluation Scorecard — `redteam_v2_printed_05`

- **Valid:** `True`
- **Mass:** `135.2 g` (`v_max = 13.72 m/s`)
- **CG (FRD body):** `[-0.4356, 0.0000, -0.0024] m`
- **Launch:** `13.51 m/s` at `6.4 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **30.06 m** |
| Median Distance | 31.74 m |
| Std Dev | 6.11 m |
| Best Seed (`gusty_cross_left_strong`) | 39.85 m |
| Worst Seed (`gusty_squall_head`) | 16.03 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 30.06 m |
| Mean Flight Time | 3.50 s |
| Mean Energy-Normalized Range (L/D_eff) | 2.71 |
| Mean Steady Glide Ratio (L/D_steady) | 4.12 (calm: 4.63) |
| RMS Lateral Drift \|y\| | 11.67 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 33.32 | 33.01 | 33.63 | 0% |
| `crosswind` | 6 | 32.05 | 28.59 | 33.91 | 0% |
| `gusty_turbulence` | 8 | 27.81 | 16.03 | 39.85 | 0% |
| `mild_axial` | 4 | 29.97 | 25.64 | 33.86 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 33.63 | -0.07 | 3.17 | 0.05 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 33.01 | 1.48 | 3.05 | 0.04 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 33.86 | -1.07 | 4.02 | 0.06 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 31.41 | 4.28 | 4.41 | 0.06 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 28.97 | -0.01 | 2.44 | 0.04 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 25.64 | 1.52 | 2.07 | 0.05 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 33.87 | 8.86 | 3.23 | 0.05 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 33.91 | -10.13 | 3.22 | 0.05 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 32.96 | 15.52 | 4.30 | 0.06 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 31.20 | -17.74 | 4.15 | 0.06 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 28.60 | 2.54 | 2.35 | 0.04 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 31.77 | -10.15 | 2.79 | 0.05 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 31.72 | -3.92 | 4.26 | 0.06 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 29.24 | 1.33 | 2.53 | 0.04 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 39.85 | -2.44 | 5.01 | 0.07 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 35.37 | -2.14 | 3.85 | 0.09 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 17.59 | 33.36 | 4.83 | 0.07 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 34.57 | 7.57 | 4.29 | 0.06 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 16.03 | -25.53 | 4.63 | 0.08 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 18.09 | -2.54 | 1.35 | 0.05 | — | ground contact |
