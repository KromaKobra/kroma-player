# Offscreen measurements

Each cell gives the median and [minimum, maximum] across five processes. The p95 rows summarize five separate within-run percentiles. See [method and limitations](README.md) and [individual runs](runs.json).

| Measurement | Cold QML cache | Warm QML cache |
|---|---:|---:|
| Launch ms | 761.2 [721.5, 781.2] | 618.5 [591.7, 637.6] |
| launch RSS MiB | 361.5 [359.7, 362.3] | 358.2 [358.0, 360.4] |
| idle CPU % | 0.28 [0.27, 0.33] | 0.28 [0.27, 0.31] |
| idle swaps | 14 [13, 14] | 14 [13, 14] |
| idle RSS MiB | 368.1 [367.6, 371.1] | 366.3 [366.0, 366.4] |
| playing CPU % | 1.93 [1.71, 2.03] | 1.85 [1.8, 1.9] |
| playing swaps | 40 [40, 40] | 40 [40, 40] |
| playing RSS MiB | 378.0 [377.5, 379.1] | 376.2 [375.9, 376.4] |
| Playback advance s | 2.0 [1.96, 2.0] | 2.0 [1.98, 2.0] |
| tracks swaps | 67 [67, 68] | 68 [66, 69] |
| tracks median ms | 16.51 [16.37, 16.59] | 16.58 [16.36, 16.6] |
| tracks p95 ms | 26.73 [26.45, 27.17] | 26.88 [26.73, 26.92] |
| tracks gaps above 25 ms | 6 [6, 9] | 9 [5, 9] |
| tracks child additions | 14 [14, 14] | 14 [14, 14] |
| tracks cover calls | 29 [27, 34] | 29 [27, 35] |
| albums swaps | 69 [64, 74] | 68 [66, 75] |
| albums median ms | 16.29 [16.05, 16.47] | 16.16 [15.84, 16.37] |
| albums p95 ms | 27.02 [17.7, 27.38] | 27.12 [18.1, 27.28] |
| albums gaps above 25 ms | 9 [2, 13] | 5 [3, 9] |
| albums child additions | 14 [14, 14] | 14 [14, 14] |
| albums cover calls | 16 [15, 16] | 16 [16, 16] |
| drag swaps | 92 [90, 93] | 91 [89, 93] |
| drag median ms | 10.84 [10.54, 10.96] | 10.8 [10.75, 10.92] |
| drag p95 ms | 21.61 [21.51, 21.69] | 21.56 [20.64, 22.83] |
| drag gaps above 25 ms | 1 [0, 1] | 1 [1, 3] |
| drag child additions | 0 [0, 0] | 0 [0, 0] |
| drag cover calls | 0 [0, 0] | 0 [0, 0] |
| Column changes during drag | 1 [1, 1] | 1 [1, 1] |
| Column changes after release | 0 [0, 0] | 0 [0, 0] |
| Details RSS cycle 1 MiB | 481.4 [480.6, 482.4] | 479.9 [478.5, 480.9] |
| Details RSS cycle 10 − cycle 1 KiB | 8 [-4, 276] | 4 [-52, 264] |
| Details instances after | 1 [1, 1] | 1 [1, 1] |
| Details instances change | 0 [0, 0] | 0 [0, 0] |
| Details objects after | 127 [127, 127] | 127 [127, 127] |
| Details objects change | 0 [0, 0] | 0 [0, 0] |
| Details running after | 0 [0, 0] | 0 [0, 0] |
| Details running change | 0 [0, 0] | 0 [0, 0] |
| Details connections after | 0 [0, 0] | 0 [0, 0] |
| Details connections change | 0 [0, 0] | 0 [0, 0] |
