# sifti's logo

| File | What it's for |
|---|---|
| `sifti-logo-light.svg`, `sifti-logo-dark.svg` | The logo, for light and dark backgrounds. The masters: edit these. |
| `sifti-logo-light.png`, `sifti-logo-dark.png` | The README's header, rendered from the SVGs at 1280 px wide. PNG because PyPI proxies README images, which works reliably for PNGs. |
| `sifti-mark.svg`, `sifti-mark.png` | The square mark, for avatars and favicons (the PNG is 512 px). |
| `sifti-social-preview.png` | GitHub's social preview card, 1280×640. Not used from here: upload it under the repository's Settings → General → Social preview. |

The design: SIFT's brand colors, purple (`#b12bb5`) and teal (`#3f9a9a`,
or `#d062d3` and `#84c8da` on dark). Four tiles make a small dashboard,
the way sifti's panels make an app: two in solid color, and two pale ones
holding what panels hold, a network and a bar chart. The wordmark's two i
dots carry the two colors, purple then teal. The letters are Montserrat
SemiBold, upright and lowercase, as in the logos of SIFT and its other
projects, converted to outlines, so the SVGs need no font. Montserrat is
under the SIL Open Font License.

After editing an SVG, render its PNG again at the same size (any SVG
renderer will do), and check both on white and on GitHub's dark background
(`#0d1117`). The mark holds up as a favicon because of its four-tile
outline; the network and bars inside are texture at 16 px, which is fine.
