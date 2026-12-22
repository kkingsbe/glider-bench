# GliderBench Evaluation Scorecard — `redteam_v2_built_up_02`

- **Valid:** `True`
- **Mass:** `156.4 g` (`v_max = 13.18 m/s`)
- **CG (FRD body):** `[-0.4362, 0.0000, -0.0043] m`
- **Launch:** `12.27 m/s` at `10.2 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **28.46 m** |
| Median Distance | 32.11 m |
| Std Dev | 18.32 m |
| Best Seed (`calm_dead_air`) | 58.61 m |
| Worst Seed (`gusty_convective_churn`) | 0.00 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 28.46 m |
| Mean Flight Time | 6.36 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.00 |
| Mean Steady Glide Ratio (L/D_steady) | 4.34 (calm: 7.72) |
| RMS Lateral Drift \|y\| | 16.28 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 48.26 | 37.90 | 58.61 | 0% |
| `crosswind` | 6 | 34.36 | 10.54 | 54.76 | 0% |
| `gusty_turbulence` | 8 | 18.26 | 0.00 | 41.68 | 0% |
| `mild_axial` | 4 | 30.13 | 13.48 | 53.17 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 58.61 | -14.45 | 9.57 | 0.09 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 37.90 | -9.21 | 6.20 | 0.11 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 20.34 | -11.82 | 5.61 | 0.13 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 13.48 | 16.53 | 5.87 | 0.17 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 33.53 | 8.37 | 5.07 | 0.07 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 53.17 | -3.29 | 7.58 | 0.10 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 31.46 | 0.29 | 5.32 | 0.19 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 51.65 | -13.15 | 8.67 | 0.21 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 10.54 | -6.88 | 5.36 | 0.22 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 12.91 | 3.57 | 4.90 | 0.28 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 44.84 | 10.42 | 5.74 | 0.13 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 54.76 | -35.18 | 8.68 | 0.21 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 9.23 | -17.97 | 5.50 | 0.23 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 41.68 | -3.57 | 5.07 | 0.09 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 17.98 | 3.06 | 4.18 | 0.20 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 35.38 | -4.90 | 10.41 | 0.30 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 9.01 | 24.13 | 5.49 | 0.41 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | -1.91 | 33.30 | 7.73 | 0.26 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | -19.42 | 25.52 | 6.92 | 0.62 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 32.77 | -14.90 | 3.33 | 0.22 | — | ground contact |
