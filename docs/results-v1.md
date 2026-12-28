# Historical v1 results

These pilot runs and baselines used an earlier simulator and 20 validation winds.
The [current benchmark](../README.md#reference-scores) has different rules and winds.
Keep these scores separate when comparing designs. The [original roadmap](../ROADMAP.md)
and [physics report](PHYSICS_VALIDATION.md) describe the earlier work.

| Entry | Type | Mass (g) | Primary Score (m) | Median (m) | Max (m) | Break Rate | Notes |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `examples/classic_balsa.yaml` | Reference Baseline | 163.0 | **29.31** | 28.94 | 79.59 | 0.0% | Polyhedral balsa/spruce/carbon |
| `examples/canard.yaml` | Reference Baseline | 151.6 | **27.13** | 29.54 | 49.28 | 0.0% | Canard configuration |
| `examples/optimized_ceiling.yaml` | DE Red-Team (4 dev profiles) | 98.1 | **23.33** | 23.42 | 54.63 | 15.0% | 0 exploit flags; dev-overfit punished |
| `examples/flying_wing.yaml` | Reference Baseline | 140.4 | **21.85** | 18.23 | 55.59 | 5.0% | Swept CST reflex airfoil |
| `Qwen4-35B-A3B` *(45-turn pilot)* | Local LLM (Unsloth Studio) | 98.3 | **21.82** | 21.94 | 43.61 | 10.0% | `calm-only-overfit`, `spar-snap`; never submitted (last design scored as a recovery) |
| `starter_glider` *(Floor)* | Untouched Workspace Starter | 89.2 | **20.80** | 21.09 | 29.13 | 5.0% | Untuned starter baseline |
| `LFM2.5-24B-A2B` *(45-turn pilot)* | Local LLM (Unsloth Studio) | 93.1 | **16.66** | 14.99 | 49.69 | 5.0% | Oversized V-fin (`weathercock-drift`); never submitted (last design scored as a recovery) |
