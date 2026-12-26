# Film Simulations: Complete Reference & spektrafilm Profile Bridge

Everything this repository knows about Fujifilm film simulations, in one place,
plus the exact anatomy of a **spektrafilm** profile file so the two can be
reconciled.

Machine-readable companion: [`data/film_sims.json`](../data/film_sims.json)
(regenerate with `python3 tools/export_film_sims.py`), and a fill-in-the-blanks
profile skeleton at
[`data/spektrafilm_profile_template.json`](../data/spektrafilm_profile_template.json)
(`python3 tools/export_film_sims.py --spektrafilm-template --sim provia`).

---

## 0. Read this before you write the JSON

There are two different things called "a film", and they need different data.

| You want | What it is | What you need | Status in this repo |
|---|---|---|---|
| **A Fujifilm film *stock*** — Provia 100F, Velvia 100, Pro 400H, C200, Superia | A physical emulsion: spectral sensitivity, dye densities, characteristic curves | Measured datasheet data, 81-wavelength arrays | **Not in this repo.** Upstream spektrafilm already ships `fujifilm_provia_100f`, `fujifilm_velvia_100`, `fujifilm_pro_400h`, `fujifilm_c200`, `fujifilm_xtra_400` (§10) |
| **A Fujifilm film *simulation*** — Classic Chrome, Classic Negative, Nostalgic Neg, Eterna, Reala ACE, Acros | A digital look: 3×3 RGB matrix + 1D tone curve + recipe knobs, baked into the camera DSP | A `spektrafilm` profile you author yourself from the *related physical stock's* datasheets | **Look targets only** (§2–§7). No emulsion data exists for these looks, because they are not emulsions |

Consequences, stated plainly:

1. **A 3×3 matrix cannot be pasted into a spektrafilm profile.** spektrafilm
   has no matrix field; it renders from `log_sensitivity`, `channel_density`,
   `base_density` and `density_curves` through a physical model. The matrices in
   this repo are useful as *targets* — the render your profile should land near —
   not as film data.
2. **Every matrix in this repo is a software approximation, not an extracted
   firmware table.** The extractors in `core/` read the real coefficients out of
   *your own* unpacked binary at runtime; no coefficient values are committed.
   Each entry in `data/film_sims.json` carries a `reliability` field saying so.
3. **Classic Chrome / Classic Negative / Nostalgic Neg / Eterna / Reala ACE have
   no datasheet.** Any spectral profile of them is an interpretation of a
   related stock (see §10) and must say so in `metadata.datasource`.

---

## 1. What lives where

| File | Gives you |
|---|---|
| `core/film_simulation.py` | Token table, Q12/Q15 matrix + LUT geometry, `FilmSimulationExtractor`, `FilmSimulationPatcher` |
| `core/structures/film_simulation.py` | Backwards-compatible `FilmSimulationRegistry` shim over the above |
| `core/xt20_extractor.py` | ACROS / Monochrome descriptors, 16 ACROS profiles (X-Trans III) |
| `core/xt30_extractor.py` | X-Processor 4 token table, Colour Chrome markers |
| `core/xt5_extractor.py` | X-Processor 5 token table: Nostalgic Neg, Bleach Bypass, Reala ACE |
| `core/lut_compiler.py` | `.cube` → 3×3 Q15 + 9-point tone curve; `PRESETS_FULL` with matrix **and** tone curve per modern sim |
| `core/pipeline_runner.py` | `FILM_SIM_MATRICES` (float, per sim) and the 6-stage render order |
| `core/recipe.py` | EEPROM film-sim ids 0–9, WB modes, DR codes, C1–C7 builtin recipes |
| `core/grain.py` | Grain roughness amplitudes, sizes, density weighting `W(L)=4L(1−L)` |
| `core/color_chrome.py` | Colour Chrome / FX Blue thresholds and factors |
| `core/clarity.py` | Clarity band isolation, radius, sigma, soft knee |
| `core/exif_recipe.py` | Fuji MakerNote tags for film sim, grain, chrome, clarity |
| `core/fp1.py` | X RAW STUDIO `.FP1` XML interchange (film sim, grain enum) |
| `docs/COLOR_PIPELINE.md` | The original DSP write-up (token table, matrix math, injection protocol) |
| `docs/XT10_MEMORY_MAP.md` | Physical offsets of each X-T10 token |
| `docs/XT20_ANALYSIS.md`, `docs/XT30_ANALYSIS.md`, `docs/XT5_ANALYSIS.md` | Per-body token hits and descriptor ranges |
| `docs/RECIPE_STORAGE_SPEC.md` | 128-byte recipe record + SD `.fujirecipe` text format |
| `openwiki/subsystems/color_pipeline.md` | Narrative summary + modern preset descriptions |
| `data/film_sims.json` | **All of the above, merged and machine-readable** |
| `data/spektrafilm_profile_template.json` | **spektrafilm-shaped scaffold to fill in** |
| `tools/make_sim_profiles.py` | **generates one emulation profile per sim** from measured donors (§13) |

---

## 2. The fourteen simulations

`id` is the EEPROM/EXIF film-mode byte used by `core/recipe.py`
(`FILM_SIM_NAMES`, 0–9, X-T10 era). Modern sims have no id in that namespace —
their on-body enum continues past 9 on X-Processor 4/5 cameras, which this repo
does not enumerate.

| id | Simulation | Look | Tokens scanned (body) | Matrix | Tone curve |
|---|---|---|---|---|---|
| 0 | Provia (Standard) | Baseline neutral; the reference | `PROV` (XT10/30/5), `PROVIA` (XT30/5) | identity | — |
| 1 | Velvia (Vivid) | Saturated primaries, hard greens/blues | `VEL`, `VELV` (XT10/30/5) | approx | — |
| 2 | Astia (Soft) | Soft skin tones, restrained reds | `_ASTIA`, `ASTIA` (XT10/30/5) | approx | — |
| 3 | Classic Chrome | Muted saturation, greenish shadows | `CHROME`, `CLASSIC` (XT10/30/5), `C_CHROM` (XT30) | approx | — |
| 4 | Pro Neg. Hi | Studio portrait, punchier curve | `NEG_H` (XT10/30/5) | approx | — |
| 5 | Pro Neg. Std | Softest graduation | `NEG_S` (XT10/30/5) | approx | — |
| 6 | Monochrome | Luma only (Rec.601) | `BW_`, `BW` (XT10/30/5), `MONO` (XT20/XT5) | luma | — |
| 7 | Sepia | Warm duotone | `SEP`, `SEPIA` (XT10/30/5) | approx | — |
| 8 | Acros | Mono, extended shadow graduation; +Ye/+R/+G variants | `ACROS` (all bodies) | luma | preset curve |
| 9 | Eterna | Flat cinema: soft roll-off, desaturated | `ETERNA` (XT10/30/5), `CINEMA` (XT30/5) | approx | preset curve |
| — | Classic Negative | Greenish-cyan shadows, warm highlights | `CLASSIC_NEG`, `NEG_C` (XT30/5) | preset | preset curve |
| — | Nostalgic Neg | Amber highlights, cyan skies | `NOSTALGIC_NEG`, `NEG_N`, `NOSTALGIC` (XT5) | preset | preset curve |
| — | Eterna Bleach Bypass | Extreme contrast, desaturated | `BLEACH_BYPASS`, `ETERNA_BB`, `BYPASS` (XT5) | preset | preset curve |
| — | Reala ACE | Natural colour, neutral greens | `REALA`, `REALA_ACE` (XT5) | preset | preset curve |

Filter variants `Acros+Ye`, `Acros+R`, `Acros+G` exist as descriptors with
Yellow/Red/Green channel matrices (`docs/XT20_ANALYSIS.md`), but **no
coefficients for them are committed here** — they arrive null in the JSON.

The token column lists every spelling the per-body extractors scan (`VEL` and
`VELV`, `SEP` and `SEPIA`, `ASTIA` and `_ASTIA`, …). A token is only *confirmed*
present once the extractor has been run against that body's own binary — the
X-T10 table, for instance, physically contains `_ASTIA` but not `ASTIA`.

`DYN` in `core/film_simulation.TOKENS` is a dynamic-range marker, not a
simulation; it is deliberately not in the catalogue.

### 2.1 The matrices, as shipped (float, row-major RGB→RGB)

```
Provia        1.000  0.000  0.000   0.000  1.000  0.000   0.000  0.000  1.000
Velvia        1.250 -0.150 -0.100  -0.100  1.200 -0.100  -0.100 -0.100  1.100
Astia         1.050 -0.030 -0.020  -0.020  1.030 -0.010  -0.020 -0.010  1.000
ClassicChrom  0.850  0.150  0.000   0.100  0.800  0.100   0.000  0.100  0.900
ProNegHi      1.050 -0.040 -0.010  -0.020  1.020  0.000  -0.030  0.000  0.980
ProNegStd     1.000 -0.020  0.000   0.000  1.000  0.000   0.000  0.000  0.980
Monochrome    0.299  0.587  0.114  (same row x3)
Sepia         0.393  0.769  0.189   0.349  0.686  0.168   0.272  0.534  0.131
Acros         0.299  0.587  0.114  (same row x3)
Eterna        0.920 -0.020 -0.010  -0.010  0.900 -0.020  -0.020 -0.010  0.880
ClassicNeg    1.150 -0.100 -0.050  -0.050  1.050 -0.050  -0.100 -0.050  0.950
NostalgicNeg  1.100  0.050 -0.050  -0.020  1.020  0.050  -0.080  0.020  0.900
EternaBB      1.050 -0.250 -0.050  -0.100  0.950 -0.050  -0.050 -0.150  0.900
RealaACE      1.080 -0.040 -0.020  -0.020  1.040 -0.010  -0.040 -0.020  1.020
```

Row sums are **not** 1.0 for most of these (Eterna 0.89/0.87/0.85, Bleach Bypass
0.75/0.80/0.70, Sepia 1.35/1.20/0.94, Nostalgic Neg 1.10/1.05/0.84). Treat them
as look recipes, not colourimetric transforms: a neutral grey will shift. If you
need an exposure-preserving matrix, normalise per row, or patch a calibrated
firmware-extracted matrix instead.

Q12 integers for every sim are in `data/film_sims.json` under
`matrix.q12` (and `matrix.q15` at 32768).

### 2.2 Tone curves (modern presets only)

Nine samples of the neutral axis (R=G=B) at t = i/8, i = 0…8, luminance
`0.2126R + 0.7152G + 0.0722B`:

```
Acros         0.00 0.04 0.15 0.32 0.52 0.74 0.91 0.98 1.00
Eterna        0.00 0.10 0.22 0.36 0.50 0.65 0.80 0.92 1.00
ClassicNeg    0.00 0.05 0.18 0.35 0.55 0.75 0.90 0.97 1.00
NostalgicNeg  0.00 0.06 0.19 0.36 0.56 0.75 0.89 0.96 1.00
EternaBB      0.00 0.08 0.20 0.38 0.58 0.76 0.90 0.97 1.00
RealaACE      0.00 0.05 0.16 0.33 0.53 0.73 0.88 0.96 1.00
```

The X-T10-era sims (0–9) ship with a matrix only; their firmware tone LUT is
target-specific and is *not* committed. `ToneCurveExtractor` can pull a curve
from any `.cube` file if you want a curve for them.

---

## 3. Matrix storage & extraction (the real data path)

From `docs/COLOR_PIPELINE.md` and `core/film_simulation.py`:

```
token ASCII   ->   zero *32-bit words* of padding   ->   9 x int32 LE   ->   1-D tone LUT
                                                         (matrix_offset)     (matrix_offset + 36)
```

* Fixed point: **Q12** = scale 4096 (identity `[4096,0,0, 0,4096,0, 0,0,4096]`),
  **Q15** = scale 32768. `dtype="f"` reads an IEEE-754 `float32` variant.
* Padding skips whole 4-byte zero words, not single zero bytes
  (`_matrix_offset_after`).
* X-T10 table: `0x0024FB10 – 0x0024FB70`; X-T20 ACROS descriptors:
  `0x003A395C – 0x003A8788`; X-T30: `0x0043xxxx–0x0044xxxx`; X-T5: X-Processor 5
  tables, no published range.

```python
from core.container import FujiContainer            # unpack the official .DAT
from core.film_simulation import FilmSimulationExtractor

payload = FujiContainer(open("FWUP0007.DAT", "rb").read()).unpack()
ext = FilmSimulationExtractor(payload)
for d in ext.extract_descriptors(dtype="i", scale=4096):
    print(d["token"], hex(d["offset"]), d["matrix"], d["matrix_float"])
```

Patching back (`FilmSimulationPatcher`): `set_matrix(token, matrix)`,
`swap_matrices(a, b)`, `inject_lut(token, lut)`, then repack with
`FujiContainer.repack`. Q15 is what `DSPMatrixOptimizer` emits after fitting a
`.cube`; patch Q12 slots with Q12 numbers or the look will be 8× too strong.

Safety (from `docs/COLOR_PIPELINE.md` §6): work on an unpacked image, keep the
original `.DAT`, verify checksums, validate on a spare body. Bad matrices
produce wrong colour, not a brick — but firmware-level mistakes can.

---

## 4. Recipe knobs the camera applies around a simulation

`docs/RECIPE_STORAGE_SPEC.md` — 128-byte record, magic `FJRC`, CRC32 over bytes
0–123:

| Offset | Field | Range |
|---|---|---|
| 6 | film simulation id | 0–9 (§2) |
| 7 | dynamic range | 100 / 200 / 400 (codes 0/1/2) |
| 8 | WB mode | 0 auto, 1 daylight, 2 shade, 3–5 fluorescent 1–3, 6 incandescent, 7 underwater, 8 kelvin, 9 custom |
| 10 | WB kelvin | 2500–10000 |
| 12–13 | WB shift R / B | −9…+9 |
| 14–15 | highlight / shadow | −2…+4 (`Recipe` allows 4; spec table says −2…+2) |
| 16 | colour | −4…+4 |
| 17 | sharpness | −4…+4 |
| 18 | noise reduction | −4…+4 |
| 20–51 | name, UTF-8, NUL padded, 32 bytes | |

Fuji MakerNote tags written/read by `core/exif_recipe.py`:
`0x1001` FilmMode, `0x1002` DynamicRange, `0x1003` WB mode, `0x1040`
`[WBShiftR, WBShiftB]`, `0x1047` GrainEffect (0/1/2), `0x1048` ColorChromeEffect,
`0x1049` ColorChromeFXBlue, `0x104A` Clarity. The `.FP1` XML uses
`<FilmSimulation>`, `<HighlightTone>`, `<ShadowTone>`, `<Color>`,
`<GrainEffect>` with `Off/Weak/Strong`.

These knobs are what make one "recipe" (Kodachrome-ish, Portra-ish) out of one
simulation. They are also the honest answer to "why does my Portra recipe not
look like Portra film": the sim is a starting point, the knobs do the rest.

---

## 5. Pipeline order and constants

`core/pipeline_runner.PipelineRunner`:

1. WB shift (`wb_shift_r`, `wb_shift_b`)
2. 3×3 colour matrix (film simulation)
3. Colour Chrome / Chrome FX Blue saturation compression
4. Clarity (local contrast, −5…+5)
5. 1D tone curve (highlight / shadow)
6. Procedural grain (midtone-weighted)

| Stage | Constants |
|---|---|
| Grain (`core/grain.py`) | roughness OFF 0.0, WEAK 0.06, STRONG 0.14; sizes SMALL/LARGE; density weight `W(L)=4L(1−L)`; seeded PRNG |
| Colour Chrome (`core/color_chrome.py`) | saturation threshold 0.25; warm hues `H≤120°` or `H≥300°`; chrome factors weak 0.12 / strong 0.28; blue hues 180–250°; blue factors weak 0.10 / strong 0.22; levels OFF/WEAK/STRONG |
| Clarity (`core/clarity.py`) | bilateral base radius 3 px, sigma 1.5, soft knee 0.08; `I_detail = I − I_base`; positive scales detail by `1+0.2k` |
| LUT compiler (`core/lut_compiler.py`) | least-squares 3×3 fit over the whole cube, Q15 clamp to ±32767, neutral-axis tone extraction, identity fallback on singular systems |

For a spektrafilm profile, grain maps most directly: spektrafilm models grain
physically (per-layer, with halation via `antihalation` + `info.target_print`),
so the Fuji amplitudes above are calibration *targets* for
`data.density_curves_model.sigmas`, not parameters you can copy across.

---

## 6. Built-in recipes (C1–C7)

From `core/recipe.py BUILTIN_RECIPES`, exportable as `.fujirecipe` + 128-byte
`.bin` via `RecipeBank.export_sd()`:

| Slot | Name | Sim | DR | WB | R/B shift | H/S | Col | Sharp | NR |
|---|---|---|---|---|---|---|---|---|---|
| C1 | Kodachrome 64 | Classic Chrome | 400 | auto | +2/−4 | −1/+1 | 1 | 1 | −2 |
| C2 | Portra 400 | Classic Chrome | 400 | auto | +2/−5 | −1/−1 | 2 | −1 | −2 |
| C3 | CineStill 800T | Pro Neg. Std | 400 | incandescent | +3/−5 | 0/+1 | 2 | 1 | −2 |
| C4 | Tri-X 400 | Monochrome | 400 | auto | 0/0 | +2/+2 | 0 | 1 | −2 |
| C5 | Fuji Superia 400 | Pro Neg. Hi | 200 | daylight | +1/−3 | 0/+1 | 2 | 1 | −2 |
| C6 | Ilford HP5 Plus | Monochrome | 400 | auto | 0/0 | +1/+2 | 0 | 0 | −2 |
| C7 | Velvia Landscape | Velvia | 100 | daylight | +1/−1 | +1/+1 | 2 | 2 | −2 |

Reuse these as the `x_fujifilm_simulation` provenance block in your profile when
the look you are authoring is one of them.

---

## 7. spektrafilm profile anatomy (upstream 0.3.x, verified against source)

Upstream: <https://github.com/andreavolpato/spektrafilm> —
`src/spektrafilm/profiles/io.py`. A profile is a plain JSON object with exactly
three sections, each deserialised into a dataclass:

```jsonc
{
  "metadata": { ... },   // ProfileMetadata
  "info":     { ... },   // ProfileInfo
  "data":     { ... }    // ProfileData
}
```

Because each dataclass is constructed with `**dict`, **an unknown key inside
`metadata`, `info` or `data` is a `TypeError`**. Unknown *top-level* keys are
ignored (the loader only reads the three known sections) — that is where the
Fujifilm look data goes in the template.

### 7.1 `metadata`

| Key | Example |
|---|---|
| `version` | `"0.3.2"` (spektrafilm version the profile was made with) |
| `copyright` | `"Copyright (c) 2026 Andrea Volpato. Licensed under CC BY-SA 4.0."` |
| `created` | `"2026-05-28"` |
| `license` | full CC BY-SA 4.0 attribution paragraph |
| `citation` | request to cite the project |
| `datasource` | what the numbers came from |

### 7.2 `info`

| Key | Allowed values | Notes |
|---|---|---|
| `stock` | slug | must equal the file stem for `load_profile(stock)` |
| `name` | human name | |
| `type` | `negative`, `positive` | slides/positives: `positive` |
| `support` | `film`, `paper` | |
| `stage` | `filming`, `printing` | |
| `use` | `still`, `cine` | |
| `antihalation` | `strong`, `weak`, `no` | |
| `target_print` | paper slug or `null` | e.g. `kodak_portra_endura`; `null` on positives |
| `channel_model` | `color`, `bw` | |
| `densitometer` | free string | `status_A` for slides/paper, `status_M` for negatives |
| `log_sensitivity_density_over_min` | float | 0.2 in every bundled profile |
| `reference_illuminant` | `D55` etc. | D55 in every bundled profile |
| `viewing_illuminant` | `D50` etc. | D50 in every bundled profile |

### 7.3 `data`

Shapes are enforced by `_validate_profile`; violating any of them raises
`ValueError(f"Invalid profile '{stock}'")`.

| Key | Shape | Meaning |
|---|---|---|
| `wavelengths` | `[81]` | 380→780 nm, step 5 nm |
| `log_sensitivity` | `[81][3]` | log10 relative sensitivity per layer; the file does not label the three columns — identify them from the peak wavelengths and matching `channel_density` |
| `hanatos2025_adaptation_window_params` | `[4]` or `[]` | two Gaussian windows: centre₁, sigma₁, centre₂, sigma₂ (e.g. `396.7, 34.6, 601.4, 39.6`) |
| `hanatos2025_adaptation_surface_params` | `[3][15]` or `[]` | per-channel polynomial surface (15 terms) |
| `channel_density` | `[81][3]` | spectral dye density per channel; `null` where unmeasured |
| `base_density` | `[81]` | film-base density; may be all `null` on negatives |
| `midscale_neutral_density` | `[81]` | **required even if all `null`** — validator demands the axis match |
| `log_exposure` | `[256]` | `linspace(-3, 4, 256)`, step 0.027451 |
| `density_curves` | `[256][3]` | characteristic curves, C/M/Y density vs log exposure |
| `density_curves_layers` | `[256][3][3]` | per-layer decomposition of the same curves |
| `density_curves_model` | object | `{model_type:"cdfs", centers:[3][n], amplitudes:[3][n], sigmas:[3][n]}`, rows `[channel][layer]` |

JSON `null` deserialises to `NaN` (`np.asarray(..., dtype=float)`), which is how
upstream records values it could not measure — 22 of 243 `channel_density`
entries and 20 of 81 `base_density` entries are null in upstream Portra 400. Never write `0.0` for
"unknown": zero is a physical claim.

Practical notes:

* `density_curves_model` is what renders; `density_curves` is the sampled
  ground truth. Reconstruct the model and compare before shipping, or your
  profile renders as the fit, not the measurement.
* For a **B&W** stock (`channel_model: "bw"`) the model's outer axis is
  *development time*, not channel — nothing in the file says which, so document
  it. No B&W stock ships upstream, so an Acros profile would be the first.
* `density_curves_layers` must be 3-deep even for `bw`.
* `save_profile()` rewrites only `metadata`/`info`/`data`; keep your own file as
  the master copy if you add `x_` keys.

### 7.4 Loading and checking

```python
from spektrafilm.profiles import load_processed_profile
p = load_processed_profile("my_stock")        # reads data/profiles/my_stock.json
p.info.type, p.is_bw, p.is_positive            # enums are validated on load
```

`profile_from_dict(json.load(f))` is the function to run in CI if you only have
a JSON file; wrap it and catch `TypeError` (bad key) vs `ValueError` (bad
shape/enum).

---

## 8. What upstream already ships (28 profiles, spektrafilm `main`)

Films: `fujifilm_c200`, `fujifilm_pro_400h`, `fujifilm_provia_100f`,
`fujifilm_velvia_100`, `fujifilm_xtra_400`, `kodak_ektachrome_100`,
`kodak_ektar_100`, `kodak_gold_200`, `kodak_kodachrome_64`,
`kodak_portra_160/400/800`, `kodak_portra_800_push1`, `kodak_portra_800_push2`,
`kodak_ultramax_400`, `kodak_verita_200d`, `kodak_vision3_50d`, `kodak_vision3_200t`,
`kodak_vision3_250d`, `kodak_vision3_500t`.

Papers: `fujifilm_crystal_archive_typeii`, `kodak_2383`, `kodak_2393`,
`kodak_ektacolor_edge`, `kodak_endura_premier`, `kodak_portra_endura`,
`kodak_supra_endura`, `kodak_ultra_endura`.

**So: if "the film" is Provia 100F, Velvia 100, Pro 400H, C200 or Superia/X-tra,
a profile already exists — do not author a duplicate, and do not copy its
arrays into this repository** (CC BY-SA 4.0, not MIT like the rest of this
repo). Cite and link instead.

---

## 9. Simulation → stock → missing data

| Simulation | Closest physical stock | Upstream profile | What you must produce |
|---|---|---|---|
| Provia | Provia 100F (RDP III) | ✅ `fujifilm_provia_100f` | nothing — use upstream |
| Velvia | Velvia 100 / Velvia 50 | ✅ `fujifilm_velvia_100` | nothing for 100; 50 needs datasheet digitisation |
| Astia | Astia 100F (RAP) | ❌ | sensitivity + dye density + curves from the Astia datasheet |
| Classic Chrome | 1960s documentary reversal look (Kodachrome-adjacent) | partial: `kodak_kodachrome_64` | decide the reference stock; document the choice |
| Pro Neg. Hi / Std | Pro 400H / Pro 160 NS | ✅ `fujifilm_pro_400h` (400H) | 160 NS needs datasheet work |
| Monochrome | any B&W stock (Tri-X, HP5) | ❌ (no B&W upstream) | `channel_model:"bw"`, single-layer sensitivity + time-series curves |
| Sepia | toned B&W print | ❌ | model as B&W + toning, or as paper with warm dye |
| Acros | Acros 100 II | ❌ | B&W profile; Fuji datasheet gives the three-layer-ish curve family |
| Eterna | Eterna 500T / 250D (motion picture) | ❌ | cine stock: `use:"cine"`, `type:"negative"` |
| Classic Negative | Superia 400 / C200 family | partial: `fujifilm_c200`, `fujifilm_xtra_400` | pick one, document |
| Nostalgic Neg | 1970s American colour negative | partial: `kodak_gold_200`, `kodak_ultramax_400` | pick one, document |
| Eterna Bleach Bypass | any stock + bleach-bypass process | ❌ | a stock profile with altered `density_curves` (crushed midtones, desaturated dye density) — the process, not a stock |
| Reala ACE | Reala 100 | ❌ | datasheet work |
| *"Portra 400" recipe (C2)* | Portra 400 | ✅ `kodak_portra_400` | nothing |

Every row without a ✅ is a datasheet-digitising job: you need
`log_sensitivity`, `channel_density`, `base_density`, `density_curves` from the
manufacturer PDF, sampled or fitted onto the 81-point axis. The repo cannot
supply them, and neither can the camera firmware — the DSP tables are a *look*,
not a measurement.

---

## 10. Authoring checklist

1. Pick the stock and check §8 — maybe it already exists.
2. Copy `data/spektrafilm_profile_template.json`; set `info.stock` to the file
   stem, and the enums that describe it (`type`, `antihalation`, `densitometer`,
   `channel_model`, `target_print`).
3. Fill `data.wavelengths` (leave as generated), `log_exposure` (leave as
   generated), then the measured arrays. Nulls for anything unmeasured.
4. Fit `density_curves_model` from `density_curves`; verify by reconstruction.
5. Carry the camera-look provenance in the top-level `x_fujifilm_simulation`
   block — matrix (float + Q12), tone curve, recipe knobs — so the profile says
   which sim it is trying to be.
6. `metadata.datasource` names every source; `metadata.created` is today;
   licence text stays CC BY-SA 4.0 with attribution.
7. Validate: `profile_from_dict(json.load(open(path)))` must not raise.
8. Or skip the datasheet work and reshape a measured donor instead: §13.
9. Render a test frame and compare against the sim's matrix applied to the same
   frame (`core/pipeline_runner.PipelineRunner` does exactly that) — the profile
   should land in the same neighbourhood, not pixel-identical.

## 11. Regenerating what is committed here

```bash
python3 tools/export_film_sims.py                    # data/film_sims.json
python3 tools/export_film_sims.py --spektrafilm-template --sim provia
python3 -m unittest tests.test_film_sim_export -v    # 15 checks
```

Real coefficients, when you have a binary to hand:

```bash
python3 tools/fuji_fw.py download xt10               # official .DAT
python3 tools/fuji_fw.py unpack FWUP0007.DAT out.bin
python3 -c "
from core.film_simulation import FilmSimulationExtractor
d=open('out.bin','rb').read()
for x in FilmSimulationExtractor(d).extract_descriptors(): print(x['token'], x['matrix'])"
```

## 12. Known gaps

* No firmware-extracted coefficients are committed — only approximations
  (`reliability` in the JSON).
* Q12 vs Q15 is per-slot and not auto-detected; `matrix_float` can be off by 8×
  if you assume the wrong scale. Round-trip a known token (Provia = identity) to
  confirm the scale before trusting a table.
* Tone-LUT length after the matrix is target-specific and undocumented here.
* Acros +Ye/+R/+G filter matrices: described, not extracted.
* X-T5 token table range is unknown; only token *names* are mapped.
* The 0–9 film-mode id namespace stops at Eterna; X-Processor 4/5 ids are not
  enumerated in this repo.
* `*.json` is git-ignored in this repo (firmware-metadata safety); the two data
  files are re-included explicitly. Do not commit downloaded upstream profiles.

---

## 13. Emulation profiles: one spektrafilm JSON per simulation

`tools/make_sim_profiles.py` writes `data/sim_profiles/fujifilm_<sim>.json` —
fourteen profiles built the way the reference file you supplied is built: a
*measured* donor stock keeps its spectral sensitivity, dye densities, base
density, grain layers, halation and DIR couplers, and only the characteristic
curves are reshaped until the render sits where the simulation sits.

**Two code paths read different arrays** — checked in upstream 0.3.4 source:

* `runtime/stages/filming.py` develops a *film* profile from `data.density_curves`
  and `data.density_curves_layers`, i.e. the sampled curves. Reshaping only the
  samples therefore does render differently from the donor.
* `runtime/stages/printing.py` — and the print-curve morph in
  `utils/morph_curves.py` — read `data.density_curves_model`. A profile with a
  stale or empty model renders fine as a film and breaks as a paper, and it fails
  upstream's model↔samples self-check.

The generator therefore reshapes the model and then regenerates the samples from
it, so both paths agree (upstream's own samples reproduce their model to ~1e-3,
which is why regenerating them is faithful).
* Three knobs, applied in model space: `r` scales the amplitudes (density
  range), `s` blends amplitudes **and** CDF centres/widths towards one shared
  channel curve (`s=0` = monochrome, `s=1` = donor, `>1` = exaggerated), and `k`
  narrows the CDF widths (contrast).
* `s` has to move centres and widths too. Blending amplitudes alone — the
  obvious reading of "saturation x0.85" — can *increase* midtone chroma on a
  measured donor, because a real stock's per-channel amplitudes partly
  compensate its per-channel centre/width offsets. On X-TRA 400, amplitudes-only
  desaturation at 0.85 measured chroma x1.07 (more colourful, not less).
* Curves on slides fall with log exposure; negatives rise. Rebuilding a positive
  with the negative convention is off by ~2 density units, so the tool flips the
  CDF per `info.type`.

| Simulation | Donor stock | s | k | r | mid-slope | midtone chroma | Dmax |
|---|---|---|---|---|---|---|---|
| Acros | `fujifilm_pro_400h` | 0.00 | -0.05 | 1.00 | x0.99 | x0.00 | 1.77 |
| Astia | `fujifilm_provia_100f` | 0.80 | -0.12 | 0.97 | x0.95 | x0.85 | 2.45 |
| Classic Chrome | `kodak_kodachrome_64` | 0.78 | +0.15 | 0.95 | x0.98 | x0.70 | 2.71 |
| Classic Negative | `fujifilm_xtra_400` | 0.92 | +0.35 | 0.92 | x0.97 | x0.88 | 2.61 |
| Eterna | `kodak_vision3_250d` | 0.79 | -0.40 | 0.95 | x0.78 | x0.72 | 1.76 |
| Eterna Bleach Bypass | `kodak_vision3_250d` | 0.39 | +0.60 | 0.90 | x0.99 | x0.35 | 1.65 |
| Monochrome | `fujifilm_pro_400h` | 0.00 | +0.15 | 1.00 | x1.03 | x0.00 | 1.77 |
| Nostalgic Neg | `kodak_gold_200` | 1.10 | +0.20 | 0.96 | x0.99 | x1.08 | 1.63 |
| Pro Neg. Hi | `fujifilm_pro_400h` | 1.01 | +0.25 | 1.00 | x1.04 | x1.00 | 2.13 |
| Pro Neg. Std | `fujifilm_pro_400h` | 0.88 | -0.25 | 0.98 | x0.92 | x0.90 | 2.04 |
| Provia | `fujifilm_provia_100f` | 1.00 | +0.00 | 1.00 | x1.00 | x1.00 | 2.56 |
| Reala ACE | `fujifilm_c200` | 1.00 | +0.00 | 1.00 | x1.00 | x1.00 | 2.64 |
| Sepia | `fujifilm_pro_400h` | 0.00 | +0.10 | 0.98 | x0.98 | x0.93 | 1.84 |
| Velvia | `fujifilm_velvia_100` | 1.42 | +0.20 | 1.00 | x1.02 | x1.30 | 3.79 |

`s`, `k`, `r` are aesthetic choices; `mid-slope` / `midtone chroma` / `Dmax` are
measured against the donor and stored in every file under
`x_spektrafilm_emulation.measured` so you can see what a recipe actually did.

### 13.1 The reference file, and three things that break it

`fujifilm_classic_neg.json` is reproduced (row "Classic Negative": slope x0.97 vs
its 0.98, chroma x0.88 vs 0.88, Dmax 2.61 vs 2.70). Regenerating it also fixes
three defects, all verified against upstream 0.3.2:

1. **It cannot load in stock spektrafilm.** `metadata.unspektrawesome_note` is an
   unknown key, and `ProfileMetadata` is built with `**dict` → `TypeError:
   ProfileMetadata.__init__() got an unexpected keyword argument
   'unspektrawesome_note'`. Unknown *top-level* keys are ignored, so the note
   lives at the top level here.
2. **It has no `density_curves_model`.** For a *film* that is not fatal — the
   filming stage reads the sampled curves — but the model is what the printing
   stage and the print-curve morph use, so the profile cannot be used as a paper
   and cannot be checked against its own samples. The generated files carry a
   reshaped model whose samples match it to 1e-9.
3. **Its licence text contradicts its source data.** It says "All rights
   reserved" / GPL v3; the profile it is derived from (X-TRA 400) is CC BY-SA
   4.0, and a derivative has to stay CC BY-SA 4.0 with the attribution intact.
   Every generated profile keeps the upstream CC BY-SA 4.0 text and appends a
   `MODIFIED:` line to `metadata.datasource`.

### 13.2 Regenerating

Donor profiles are not shipped here (CC BY-SA data in an MIT repo):

```bash
git clone --depth 1 https://github.com/andreavolpato/spektrafilm /tmp/spk
mkdir -p data/spektrafilm_donors
cp /tmp/spk/src/spektrafilm/data/profiles/*.json data/spektrafilm_donors/

python3 tools/make_sim_profiles.py --list      # recipes
python3 tools/make_sim_profiles.py --verify    # donor model -> samples fit
python3 tools/make_sim_profiles.py             # write all 14
python3 tools/make_sim_profiles.py --sim classic_neg
```

`data/sim_profiles/` is committed (see its
[README](../data/sim_profiles/README.md)); treat those files as **CC BY-SA 4.0**,
not MIT. `data/spektrafilm_donors/` stays local — the donor profiles are
verbatim upstream data and are not vendored here.

### 13.3 Caveats

* Mono sims (Monochrome, Sepia, Acros) share one curve across channels but keep
  the donor's colour dye spectra, so a slight cast can survive; a true B&W
  profile needs a B&W donor, which upstream does not ship. Sepia adds the duotone
  as an amplitude tint, which is why its chroma reads x0.93 — that spread is the
  tone, not colour crossover.
* Every profile documents its donor. Velvia on Velvia 100 and Provia on
  Provia 100F are the same stock twice (curve knobs ≈ 1), which is honest: two of
  the fourteen are effectively "the stock, as the sim".
* None of this validates against the camera. The tuning target is the matrix and
  tone curve in `data/film_sims.json`; a render comparison is still on you.
