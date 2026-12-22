# GliderBench Evaluation Scorecard — `redteam_v2_built_up_03`

- **Valid:** `True`
- **Mass:** `79.7 g` (`v_max = 15.50 m/s`)
- **CG (FRD body):** `[-0.2302, 0.0000, -0.0085] m`
- **Launch:** `13.98 m/s` at `12.4 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **40.22 m** |
| Median Distance | 40.81 m |
| Std Dev | 11.27 m |
| Best Seed (`mild_tailwind_drifting`) | 54.14 m |
| Worst Seed (`gusty_squall_head`) | 9.13 m |
| Structural Failure Rate | 0.0% |
| Intact Landing Distance (broken flights count as 0) | 40.22 m |
| Mean Flight Time | 6.16 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.42 |
| Mean Steady Glide Ratio (L/D_steady) | 5.05 (calm: 5.70) |
| RMS Lateral Drift \|y\| | 10.84 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 52.26 | 52.19 | 52.33 | 0% |
| `crosswind` | 6 | 43.18 | 28.25 | 52.16 | 0% |
| `gusty_turbulence` | 8 | 32.58 | 9.13 | 42.24 | 0% |
| `mild_axial` | 4 | 45.00 | 31.34 | 54.15 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 52.19 | -0.84 | 7.71 | 0.03 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 52.33 | -1.46 | 7.52 | 0.04 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 41.69 | -6.13 | 7.99 | 0.04 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 31.33 | 16.80 | 6.59 | 0.07 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 52.85 | 8.36 | 6.84 | 0.04 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 54.14 | -6.89 | 6.57 | 0.04 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 51.93 | 4.57 | 7.96 | 0.08 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 49.98 | -9.05 | 7.45 | 0.09 | — | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 28.25 | -10.74 | 6.34 | 0.08 | — | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 38.93 | -1.06 | 7.81 | 0.11 | — | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 52.16 | 12.95 | 6.18 | 0.06 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 37.84 | -20.92 | 5.05 | 0.11 | — | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 29.35 | -8.76 | 4.61 | 0.08 | — | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 41.55 | 8.93 | 4.70 | 0.04 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 28.30 | 2.71 | 3.54 | 0.13 | — | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 40.06 | 23.47 | 5.92 | 0.13 | — | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 33.50 | 6.78 | 5.34 | 0.16 | — | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 36.53 | 12.34 | 6.11 | 0.12 | — | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 9.13 | -11.87 | 4.68 | 0.17 | — | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 42.24 | -5.61 | 4.27 | 0.07 | — | ground contact |
