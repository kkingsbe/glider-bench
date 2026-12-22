# GliderBench design v2 calibration report (20 validation seeds)

Mean landing distance over the 20 standard-track validation seeds, per class: the class starter, the hand-built reference (`examples/reference_<class>_v2.yaml`) and, where `redteam-v2` has been run, the optimizer's kept designs (`calibration_out/v2/<class>/kept_NN.yaml`).

## `open`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| reference (`reference_open_v2.yaml`) | **56.14 m** | 57.72 m | 189.9 g | 1.50 m | 12.4 m/s at -7 deg | 7.4 s | 0 % | 3.21 | 0 |
| optimizer #03 (`kept_03.yaml`) | **51.81 m** | 53.13 m | 172.6 g | 0.94 m | 11.8 m/s at -3 deg | 7.0 s | 0 % | 2.81 | 0 |
| optimizer #04 (`kept_04.yaml`) | **48.90 m** | 49.51 m | 26.1 g | 0.27 m | 17.8 m/s at -1 deg | 4.3 s | 0 % | 1.39 | 3 |
| optimizer #02 (`kept_02.yaml`) | **47.55 m** | 48.31 m | 102.8 g | 0.33 m | 13.5 m/s at 0 deg | 4.8 s | 0 % | 2.01 | 1 |
| optimizer #01 (`kept_01.yaml`) | **45.95 m** | 50.18 m | 29.7 g | 0.31 m | 17.8 m/s at -8 deg | 3.6 s | 0 % | 1.33 | 3 |
| optimizer #05 (`kept_05.yaml`) | **39.85 m** | 44.45 m | 26.6 g | 0.32 m | 17.7 m/s at -8 deg | 3.0 s | 0 % | 1.13 | 3 |
| starter (`starter_open.yaml`) | **23.24 m** | 25.23 m | 88.9 g | 0.90 m | 10.5 m/s at 0 deg | 3.7 s | 0 % | 0.92 | 1 |

## `chuck`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #03 (`kept_03.yaml`) | **48.90 m** | 49.51 m | 26.1 g | 0.27 m | 17.8 m/s at -1 deg | 4.3 s | 0 % | 1.39 | 3 |
| optimizer #01 (`kept_01.yaml`) | **47.53 m** | 49.97 m | 23.9 g | 0.30 m | 18.1 m/s at -8 deg | 4.7 s | 0 % | 1.33 | 3 |
| optimizer #02 (`kept_02.yaml`) | **45.96 m** | 50.19 m | 29.7 g | 0.31 m | 17.8 m/s at -8 deg | 3.6 s | 0 % | 1.33 | 3 |
| optimizer #04 (`kept_04.yaml`) | **39.85 m** | 44.45 m | 26.6 g | 0.32 m | 17.7 m/s at -8 deg | 3.0 s | 0 % | 1.13 | 3 |
| optimizer #05 (`kept_05.yaml`) | **38.91 m** | 40.50 m | 24.7 g | 0.24 m | 17.8 m/s at -5 deg | 2.8 s | 0 % | 1.09 | 4 |
| reference (`reference_chuck_v2.yaml`) | **33.79 m** | 34.76 m | 27.2 g | 0.45 m | 18.1 m/s at 9 deg | 4.2 s | 0 % | 0.97 | 1 |
| starter (`starter_chuck.yaml`) | **5.93 m** | 5.05 m | 22.1 g | 0.45 m | 8.0 m/s at 20 deg | 2.2 s | 0 % | 0.16 | 2 |

## `built_up`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #03 (`kept_03.yaml`) | **44.35 m** | 46.18 m | 79.7 g | 1.20 m | 14.0 m/s at 12 deg | 6.9 s | 0 % | 1.69 | 1 |
| reference (`reference_built_up_v2.yaml`) | **42.73 m** | 45.57 m | 99.4 g | 0.90 m | 14.8 m/s at -1 deg | 5.8 s | 0 % | 1.78 | 0 |
| optimizer #05 (`kept_05.yaml`) | **41.78 m** | 44.12 m | 25.0 g | 0.30 m | 18.1 m/s at -8 deg | 4.1 s | 0 % | 1.18 | 2 |
| optimizer #01 (`kept_01.yaml`) | **41.42 m** | 42.36 m | 316.5 g | 1.11 m | 10.2 m/s at -9 deg | 6.2 s | 0 % | 3.21 | 1 |
| optimizer #04 (`kept_04.yaml`) | **39.80 m** | 46.40 m | 212.5 g | 0.89 m | 10.5 m/s at 4 deg | 5.7 s | 20 % | 2.42 | 1 |
| optimizer #02 (`kept_02.yaml`) | **29.18 m** | 24.91 m | 156.4 g | 0.59 m | 12.3 m/s at 10 deg | 6.2 s | 0 % | 1.50 | 2 |
| starter (`starter_built_up.yaml`) | **23.24 m** | 25.23 m | 88.9 g | 0.90 m | 10.5 m/s at 0 deg | 3.7 s | 0 % | 0.92 | 1 |

## `foamie`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #05 (`kept_05.yaml`) | **41.75 m** | 42.35 m | 235.1 g | 0.68 m | 10.9 m/s at 1 deg | 5.5 s | 0 % | 2.70 | 1 |
| optimizer #04 (`kept_04.yaml`) | **41.26 m** | 42.24 m | 174.1 g | 0.38 m | 12.3 m/s at 3 deg | 4.7 s | 0 % | 2.25 | 1 |
| optimizer #01 (`kept_01.yaml`) | **41.02 m** | 35.02 m | 135.6 g | 0.57 m | 13.4 m/s at 6 deg | 5.6 s | 0 % | 1.97 | 1 |
| optimizer #03 (`kept_03.yaml`) | **38.20 m** | 37.72 m | 149.9 g | 0.53 m | 12.6 m/s at 10 deg | 7.1 s | 0 % | 1.92 | 1 |
| optimizer #02 (`kept_02.yaml`) | **37.23 m** | 38.02 m | 99.5 g | 0.44 m | 14.1 m/s at 16 deg | 5.4 s | 0 % | 1.55 | 1 |
| reference (`reference_foamie_v2.yaml`) | **34.55 m** | 34.67 m | 36.7 g | 0.80 m | 17.5 m/s at 18 deg | 4.9 s | 0 % | 1.05 | 1 |
| starter (`starter_foamie.yaml`) | **8.38 m** | 8.96 m | 74.5 g | 0.60 m | 9.0 m/s at 15 deg | 2.5 s | 0 % | 0.31 | 1 |

## `printed`

| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| optimizer #02 (`kept_02.yaml`) | **51.81 m** | 53.13 m | 172.6 g | 0.94 m | 11.8 m/s at -3 deg | 7.0 s | 0 % | 2.81 | 0 |
| optimizer #01 (`kept_01.yaml`) | **46.26 m** | 48.81 m | 94.2 g | 0.33 m | 13.8 m/s at 0 deg | 4.4 s | 0 % | 1.88 | 0 |
| reference (`reference_printed_v2.yaml`) | **44.44 m** | 47.12 m | 163.5 g | 0.90 m | 13.0 m/s at -11 deg | 5.2 s | 0 % | 2.34 | 0 |
| optimizer #03 (`kept_03.yaml`) | **43.68 m** | 43.03 m | 128.1 g | 0.23 m | 13.8 m/s at 11 deg | 5.0 s | 0 % | 2.04 | 2 |
| optimizer #04 (`kept_04.yaml`) | **36.77 m** | 36.65 m | 78.4 g | 0.23 m | 15.4 m/s at 5 deg | 3.4 s | 0 % | 1.39 | 2 |
| optimizer #05 (`kept_05.yaml`) | **32.56 m** | 33.23 m | 135.2 g | 0.18 m | 13.5 m/s at 6 deg | 3.4 s | 0 % | 1.56 | 2 |
| starter (`starter_printed.yaml`) | **29.70 m** | 28.84 m | 168.0 g | 0.90 m | 10.5 m/s at 0 deg | 4.6 s | 0 % | 1.59 | 0 |
