# GliderBench Evaluation Scorecard — `redteam_v2_built_up_04`

- **Valid:** `True`
- **Mass:** `212.5 g` (`v_max = 12.01 m/s`)
- **CG (FRD body):** `[-0.5762, 0.0000, -0.0244] m`
- **Launch:** `10.47 m/s` at `3.9 deg`

## Summary Metrics (20 Held-Out Seeds)

| Metric | Value |
| :--- | ---: |
| **Primary Score: Mean max(0, x_land)** | **25.89 m** |
| Median Distance | 14.36 m |
| Std Dev | 22.35 m |
| Best Seed (`calm_dead_air`) | 53.92 m |
| Worst Seed (`gusty_squall_head`) | 3.18 m |
| Structural Failure Rate | 50.0% |
| Intact Landing Distance (broken flights count as 0) | 23.66 m |
| Mean Flight Time | 3.50 s |
| Mean Energy-Normalized Range (L/D_eff) | 3.50 |
| Mean Steady Glide Ratio (L/D_steady) | 9.56 (calm: 18.22) |
| RMS Lateral Drift \|y\| | 7.84 m |

## Regime Breakdown

| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `calm` | 2 | 53.63 | 53.33 | 53.92 | 0% |
| `crosswind` | 6 | 20.35 | 4.22 | 53.51 | 67% |
| `gusty_turbulence` | 8 | 11.93 | 3.18 | 47.09 | 75% |
| `mild_axial` | 4 | 48.27 | 41.47 | 53.28 | 0% |

## Per-Seed Results

| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | `calm_dead_air` | `calm` | 0.2 @ 0° | 0.02 | 53.92 | 0.37 | 7.60 | 0.51 | — | ground contact |
| 2 | `calm_light_drift` | `calm` | 0.7 @ 40° | 0.04 | 53.33 | 2.31 | 7.24 | 0.58 | — | ground contact |
| 3 | `mild_headwind_steady` | `mild_axial` | 2.0 @ 180° | 0.06 | 46.59 | 7.11 | 9.26 | 0.72 | — | ground contact |
| 4 | `mild_headwind_choppy` | `mild_axial` | 3.0 @ 170° | 0.11 | 41.47 | 12.51 | 8.79 | 0.86 | — | ground contact |
| 5 | `mild_tailwind_steady` | `mild_axial` | 2.0 @ 0° | 0.06 | 53.28 | 0.01 | 6.40 | 0.40 | — | ground contact |
| 6 | `mild_tailwind_drifting` | `mild_axial` | 2.9 @ 15° | 0.10 | 51.75 | 4.03 | 5.75 | 0.51 | — | ground contact |
| 7 | `crosswind_right_mild` | `crosswind` | 2.5 @ 90° | 0.08 | 53.51 | 19.86 | 7.84 | 0.95 | — | ground contact |
| 8 | `crosswind_left_mild` | `crosswind` | 2.5 @ 270° | 0.08 | 5.26 | 0.09 | 0.53 | 1.04 | joint:rear | ground contact |
| 9 | `crosswind_quartering_head_right` | `crosswind` | 3.4 @ 135° | 0.12 | 4.31 | -0.17 | 0.44 | 1.14 | joint:rear | ground contact |
| 10 | `crosswind_quartering_head_left` | `crosswind` | 3.4 @ 225° | 0.12 | 4.22 | 0.22 | 0.44 | 1.37 | joint:rear | ground contact |
| 11 | `crosswind_quartering_tail` | `crosswind` | 3.2 @ 50° | 0.12 | 49.22 | 7.71 | 5.62 | 0.60 | — | ground contact |
| 12 | `crosswind_strong_beam` | `crosswind` | 4.5 @ 280° | 0.14 | 5.60 | 0.15 | 0.57 | 1.04 | joint:rear | ground contact |
| 13 | `gusty_head_moderate` | `gusty_turbulence` | 4.0 @ 185° | 0.22 | 3.62 | 0.04 | 0.37 | 1.18 | joint:rear | ground contact |
| 14 | `gusty_tail_moderate` | `gusty_turbulence` | 4.0 @ 350° | 0.22 | 23.11 | 1.54 | 2.33 | 0.25 | — | ground contact |
| 15 | `gusty_cross_left_strong` | `gusty_turbulence` | 5.0 @ 260° | 0.25 | 5.03 | 0.14 | 0.51 | 1.10 | joint:rear | ground contact |
| 16 | `gusty_cross_right_strong` | `gusty_turbulence` | 5.2 @ 100° | 0.25 | 5.43 | -0.03 | 0.54 | 1.13 | joint:rear | ground contact |
| 17 | `gusty_quartering_high_shear` | `gusty_turbulence` | 5.5 @ 145° | 0.24 | 4.37 | -0.21 | 0.46 | 1.32 | joint:rear | ground contact |
| 18 | `gusty_convective_churn` | `gusty_turbulence` | 3.5 @ 205° | 0.25 | 3.59 | 0.07 | 0.38 | 1.23 | joint:rear | ground contact |
| 19 | `gusty_squall_head` | `gusty_turbulence` | 6.2 @ 175° | 0.24 | 3.18 | -0.17 | 0.33 | 3.03 | joint:rear | ground contact |
| 20 | `gusty_squall_cross` | `gusty_turbulence` | 6.0 @ 300° | 0.25 | 47.09 | -23.33 | 4.61 | 0.48 | — | ground contact |
