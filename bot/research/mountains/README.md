# The mountain pictures (#466)

`mountains.c` draws the homepage's mountains from scratch: no photo, no stock art, no AI image. Every summit in the wide
pictures is one age (35 to 85, every five years) and is exactly as tall as that age's share of the example plan. US stocks
are at the back, bonds in the middle, international stocks in front.

**Make them again if the plan rules (`mixFor`) change.** The app test fails and says so when a summit no longer matches.

1. Write `shares.txt`: 11 lines, one per age, `US stocks, bonds, international stocks` as whole percents, e.g. `60 10 30`.
2. `gcc -O3 -march=native -ffast-math -fopenmp mountains.c -o mountains -lm`
3. `./mountains 5120 2560 .735 12.4` (about 2 minutes on two cores) writes `dawn`, `day`, `gold`, `dusk` and `night` as `.ppm`, plus `peaks.txt`.
4. `./mountains 1600 1040 0 2.75 x solo` writes the single peaks `peak-us`, `peak-intl` and `peak-bond` as raw RGBA (1600 x 1040).
5. Halve the wide pictures to 2560 x 1280 and save them as `el-assets/mtn-<name>.webp` (quality about 74). Crop the single
   peaks to what isn't see-through, 760 wide, as `el-assets/peak-<name>.webp`.
6. Copy the summit positions from `peaks.txt` into `PEAKS` in `index.html` (`range number, age number, percent, across, down`)
   and the `S` lines' second number, times 1000, into `SKYLINE`.
