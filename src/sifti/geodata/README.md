# Country boundaries

From [Natural Earth](https://www.naturalearthdata.com/) (Admin 0, Countries,
version 5.1), which is in the public domain. Prepared by
`tools/natural_earth.py` in sifti's repository:

- `countries.geojson`: the 1:50m scale, 240 countries, small states included.
- `countries-coarse.geojson`: the 1:110m scale, 177 countries, for overviews.

Each feature's `ISO3166-1-Alpha-3` property is its ISO code (France and
Norway, which Natural Earth marks "-99", from its corrected code), or, where
there's none (Kosovo, Somaliland, Northern Cyprus, Siachen Glacier),
Natural Earth's own (`KOS`, `SOL`, `CYN`, `KAS`). Features sharing a code are
merged (Australia with its territories). Each also has `ISO3166-1-Alpha-2`,
`ADM0_A3` (Natural Earth's code), and `name`. Coordinates are rounded to 3
decimal places (about 110 meters).
