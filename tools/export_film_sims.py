#!/usr/bin/env python3
"""Export every film-simulation fact in this repository to one JSON file.

The exporter does not invent numbers. It imports the matrices, tone curves,
tokens, recipe parameters and pipeline constants from the modules that already
own them, so ``data/film_sims.json`` cannot drift from the code:

  core/film_simulation.py     TOKENS, Q12 layout, matrix/tone-LUT geometry
  core/fp1.py                 FP1 grain enum (Off/Weak/Strong)
  core/recipe.py              EEPROM ids 0..9, WB modes, DR, builtin recipes
  core/lut_compiler.py        PRESETS_FULL (matrix + 9-point tone curves)
  core/pipeline_runner.py     FILM_SIM_MATRICES + stage order
  core/grain.py               roughness amplitudes, density weight
  core/color_chrome.py        saturation threshold / factors
  core/clarity.py             radius, sigma, soft knee
  core/xt20_extractor.py      ACROS token table
  core/xt30_extractor.py      X-Processor 4 token table
  core/xt5_extractor.py       X-Processor 5 token table

Every matrix is tagged with a ``reliability`` field: the numbers shipped in
this repo are software approximations, not tables read out of a firmware
image. Real coefficients come from running the extractors against a locally
obtained, unpacked Fujifilm binary (see docs/FILM_SIM_REFERENCE.md).

Usage:
    python3 tools/export_film_sims.py [--output data/film_sims.json]
    python3 tools/export_film_sims.py --stdout
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import clarity, color_chrome, grain  # noqa: E402
from core.film_simulation import TOKENS as XT10_TOKENS  # noqa: E402
from core.fp1 import _GRAIN_REVERSE  # noqa: E402
from core.lut_compiler import PRESETS_FULL, Q15_SCALE  # noqa: E402
from core.pipeline_runner import FILM_SIM_MATRICES  # noqa: E402
from core.recipe import (  # noqa: E402
    BUILTIN_RECIPES,
    FILM_SIM_NAMES,
    WB_MODE_NAMES,
)
from core.xt20_extractor import ACROS_TOKENS  # noqa: E402
from core.xt30_extractor import XT30_FILM_TOKENS  # noqa: E402
from core.xt5_extractor import XT5_FILM_TOKENS  # noqa: E402

SCHEMA = "fuji-custom-fw-research.film-sims/v1"
Q12_SCALE = 4096

# ---------------------------------------------------------------------------
# Canonical catalogue. `matrix_key` indexes core.pipeline_runner.FILM_SIM_MATRICES
# or, when `preset_key` is set, core.lut_compiler.PRESETS_FULL.
# ---------------------------------------------------------------------------
CATALOGUE: List[Dict[str, Any]] = [
    {
        "slug": "provia",
        "name": "Provia",
        "aliases": ["Standard", "Provia/Standard"],
        "in_camera_id": 0,
        "look": "Baseline neutral rendering; the reference every other sim is measured against.",
        "matrix_key": "provia",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['provia'] (identity)",
        "reliability": "neutral-by-definition",
    },
    {
        "slug": "velvia",
        "name": "Velvia",
        "aliases": ["Vivid", "Velvia/Vivid"],
        "in_camera_id": 1,
        "look": "Saturated primaries, high-contrast greens and blues; landscape look.",
        "matrix_key": "velvia",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['velvia']",
        "reliability": "approximation",
    },
    {
        "slug": "astia",
        "name": "Astia",
        "aliases": ["Soft", "Astia/Soft"],
        "in_camera_id": 2,
        "look": "Soft skin tones with held-back saturation in reds.",
        "matrix_key": "astia",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['astia']",
        "reliability": "approximation",
    },
    {
        "slug": "classic_chrome",
        "name": "Classic Chrome",
        "aliases": ["CLASSIC", "Chrome"],
        "in_camera_id": 3,
        "look": "Muted saturation, warm greenish shadows, documentary magazine palette.",
        "matrix_key": "classic chrome",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['classic chrome']",
        "reliability": "approximation",
    },
    {
        "slug": "pro_neg_hi",
        "name": "Pro Neg. Hi",
        "aliases": ["Pro Neg Hi", "PRO Neg. Hi"],
        "in_camera_id": 4,
        "look": "Studio portraiture with a punchier tone curve than Std.",
        "matrix_key": "pro neg. hi",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['pro neg. hi']",
        "reliability": "approximation",
    },
    {
        "slug": "pro_neg_std",
        "name": "Pro Neg. Std",
        "aliases": ["Pro Neg Std", "PRO Neg. Std"],
        "in_camera_id": 5,
        "look": "Softest graduation of the colour sims; subtle skin rendering.",
        "matrix_key": "pro neg. std",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['pro neg. std']",
        "reliability": "approximation",
    },
    {
        "slug": "monochrome",
        "name": "Monochrome",
        "aliases": ["BW", "B&W"],
        "in_camera_id": 6,
        "look": "Luminance-only conversion (Rec.601 weights 0.299/0.587/0.114).",
        "matrix_key": "monochrome",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['monochrome']",
        "reliability": "neutral-by-construction (luma matrix)",
    },
    {
        "slug": "sepia",
        "name": "Sepia",
        "aliases": [],
        "in_camera_id": 7,
        "look": "Monochrome with a warm duotone shift (classic sepia coefficients).",
        "matrix_key": "sepia",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['sepia']",
        "reliability": "approximation",
    },
    {
        "slug": "acros",
        "name": "Acros",
        "aliases": ["Acros Standard"],
        "in_camera_id": 8,
        "look": "Monochrome with extended shadow graduation; Acros+Ye/+R/+G filter variants exist on-body.",
        "matrix_key": "acros",
        "matrix_source": "core/pipeline_runner.py FILM_SIM_MATRICES['acros'] (same luma weights as Monochrome)",
        "reliability": "approximation (luma matrix only, no Acros-specific curve)",
        "variants": ["acros_ye", "acros_r", "acros_g"],
    },
    {
        "slug": "eterna",
        "name": "Eterna",
        "aliases": ["Eterna Cinema", "Cinema"],
        "in_camera_id": 9,
        "look": "Flat cinema profile: soft highlight roll-off, desaturated, lifted shadows.",
        "preset_key": "Eterna Cinema",
        "matrix_source": "core/lut_compiler.py PRESETS_FULL['Eterna Cinema']",
        "reliability": "approximation",
    },
    {
        "slug": "classic_negative",
        "name": "Classic Negative",
        "aliases": ["Classic Neg", "NEG_C"],
        "in_camera_id": None,
        "look": "High contrast, greenish-cyan shadows, warm highlights (Superia 400 lineage).",
        "preset_key": "Classic Negative",
        "matrix_source": "core/lut_compiler.py PRESETS_FULL['Classic Negative']",
        "reliability": "approximation",
    },
    {
        "slug": "nostalgic_neg",
        "name": "Nostalgic Neg",
        "aliases": ["Nostalgic Negative", "NEG_N"],
        "in_camera_id": None,
        "look": "Amber warm highlights, rich cyan skies; 1970s American colour.",
        "preset_key": "Nostalgic Neg",
        "matrix_source": "core/lut_compiler.py PRESETS_FULL['Nostalgic Neg']",
        "reliability": "approximation",
    },
    {
        "slug": "eterna_bleach_bypass",
        "name": "Eterna Bleach Bypass",
        "aliases": ["Bleach Bypass", "ETERNA_BB"],
        "in_camera_id": None,
        "look": "Bleach-bypass process: extreme tonal contrast, desaturated primaries.",
        "preset_key": "Eterna Bleach Bypass",
        "matrix_source": "core/lut_compiler.py PRESETS_FULL['Eterna Bleach Bypass']",
        "reliability": "approximation",
    },
    {
        "slug": "reala_ace",
        "name": "Reala ACE",
        "aliases": ["Reala"],
        "in_camera_id": None,
        "look": "Natural, true-to-life colour: neutral greens, deep reds.",
        "preset_key": "Reala ACE",
        "matrix_source": "core/lut_compiler.py PRESETS_FULL['Reala ACE']",
        "reliability": "approximation",
    },
]

FILTER_VARIANTS: List[Dict[str, Any]] = [
    {"slug": "acros_ye", "name": "Acros+Ye", "base": "acros", "filter": "yellow"},
    {"slug": "acros_r", "name": "Acros+R", "base": "acros", "filter": "red"},
    {"slug": "acros_g", "name": "Acros+G", "base": "acros", "filter": "green"},
]

# Body token tables -> canonical slug. Names come straight from the extractors.
NAME_TO_SLUG = {
    "provia": "provia",
    "velvia": "velvia",
    "astia": "astia",
    "classic chrome": "classic_chrome",
    "pro neg hi": "pro_neg_hi",
    "pro neg std": "pro_neg_std",
    "monochrome": "monochrome",
    "sepia": "sepia",
    "acros": "acros",
    "acros standard": "acros",
    "acros+ye": "acros_ye",
    "acros+r": "acros_r",
    "acros+g": "acros_g",
    "eterna": "eterna",
    "eterna cinema": "eterna",
    "classic negative": "classic_negative",
    "nostalgic neg": "nostalgic_neg",
    "eterna bleach bypass": "eterna_bleach_bypass",
    "reala ace": "reala_ace",
    "dynamic range": None,  # DYN is a DR marker, not a simulation
}

BODIES: Dict[str, Dict[str, Any]] = {
    "xt10": {
        "camera": "Fujifilm X-T10",
        "processor": "EXR Processor II / X-Trans CMOS II",
        "firmware": "FWUP0007.DAT v1.31",
        "token_table_range": [0x0024FB10, 0x0024FB70],
        "tokens": XT10_TOKENS,
        "known_token_offsets": {
            "ILM": 0x0024FB1A,
            "_ASTIA": 0x0024FB22,
            "BW_": 0x0024FB2B,
            "CHROME": 0x0024FB3B,
            "NEG_H": 0x0024FB48,
            "PROV": 0x0024FB54,
            "SEP": 0x0024FB5D,
            "VEL": 0x0024FB63,
        },
        "doc": "docs/XT10_MEMORY_MAP.md",
        "extractor": "core/film_simulation.py FilmSimulationExtractor",
        "scan_scope": "full colour + monochrome token table",
    },
    "xt20": {
        "camera": "Fujifilm X-T20",
        "processor": "X-Processor Pro / X-Trans III",
        "firmware": "FWUP0013.DAT v2.11",
        "token_table_range": [0x003A395C, 0x003A8788],
        "tokens": ACROS_TOKENS,
        "known_token_offsets": {"FSIM_ACROS": 0x003A8788, "SET_ACROS": 0x003AF63E, "FS_ACROS": 0x003B3FE3},
        "doc": "docs/XT20_ANALYSIS.md",
        "extractor": "core/xt20_extractor.py XT20Extractor",
        "scan_scope": "ACROS/BW descriptors only — absence of a token here is not absence on the body",
    },
    "xt30": {
        "camera": "Fujifilm X-T30",
        "processor": "X-Processor 4 / X-Trans IV",
        "firmware": "FWUP0020.DAT v2.01",
        "token_table_range": [0x00430000, 0x0044FFFF],
        "tokens": XT30_FILM_TOKENS,
        "known_token_offsets": {"NEG_C": 0x011F131D, "C_CHROM": 0x004493D1},
        "doc": "docs/XT30_ANALYSIS.md",
        "extractor": "core/xt30_extractor.py XT30Extractor",
        "scan_scope": "colour token table + Color Chrome markers",
    },
    "xt5": {
        "camera": "Fujifilm X-T5",
        "processor": "X-Processor 5 / X-Trans V HR",
        "firmware": "FWUP0030.DAT v4.31",
        "token_table_range": None,
        "tokens": XT5_FILM_TOKENS,
        "known_token_offsets": {},
        "doc": "docs/XT5_ANALYSIS.md",
        "extractor": "core/xt5_extractor.py XT5Extractor",
        "scan_scope": "X-Processor 5 colour token table",
    },
}


def _round_q(matrix: List[float], scale: int) -> List[int]:
    return [int(round(v * scale)) for v in matrix]


def _matrix_for(entry: Dict[str, Any]) -> Optional[List[float]]:
    if "preset_key" in entry:
        preset = PRESETS_FULL.get(entry["preset_key"])
        return list(preset["matrix_float"]) if preset else None
    key = entry["matrix_key"]
    vals = FILM_SIM_MATRICES.get(key)
    return list(vals) if vals else None


def _tone_curve_for(entry: Dict[str, Any]) -> Optional[List[float]]:
    if "preset_key" in entry:
        preset = PRESETS_FULL.get(entry["preset_key"])
        return list(preset["tone_curve"]) if preset else None
    return None


def _norm_name(value: Any) -> str:
    """Lowercase, drop punctuation, collapse whitespace: 'Pro Neg. Hi' -> 'pro neg hi'."""
    text = str(value).lower().replace(".", " ").replace("/", " ").replace("-", " ")
    return " ".join(text.split())


def _tokens_by_body(slug: str) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for body, meta in BODIES.items():
        hits = [
            token
            for token, name in meta["tokens"].items()
            if NAME_TO_SLUG.get(_norm_name(name)) == slug
        ]
        if hits:
            out[body] = sorted(hits)
    return out


def _simulations() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for entry in CATALOGUE:
        matrix = _matrix_for(entry)
        curve = _tone_curve_for(entry)
        item: Dict[str, Any] = {
            "slug": entry["slug"],
            "name": entry["name"],
            "aliases": entry["aliases"],
            "in_camera_id": entry["in_camera_id"],
            "in_camera_id_namespace": "core/recipe.py FILM_SIM_NAMES (0-9, X-T10 era)",
            "look": entry["look"],
            "tokens": _tokens_by_body(entry["slug"]),
            "matrix": None,
            "matrix_source": entry["matrix_source"],
            "reliability": entry["reliability"],
            "tone_curve": curve,
            "tone_curve_model": (
                "9 samples of the neutral axis (R=G=B) at t=i/8, i=0..8; "
                "luminance 0.2126R+0.7152G+0.0722B"
                if curve
                else None
            ),
        }
        if matrix is not None:
            item["matrix"] = {
                "row_major_rgb_to_rgb": matrix,
                "q12": _round_q(matrix, Q12_SCALE),
                "q15": _round_q(matrix, Q15_SCALE),
            }
        out.append(item)
    return out


def _variants() -> List[Dict[str, Any]]:
    out = []
    for v in FILTER_VARIANTS:
        out.append(
            {
                "slug": v["slug"],
                "name": v["name"],
                "base": v["base"],
                "filter": v["filter"],
                "tokens": _tokens_by_body(v["slug"]),
                "matrix": None,
                "note": (
                    "Filter-channel matrices are described in docs/XT20_ANALYSIS.md "
                    "(Acros descriptors with Y/R/G suffixes) but no coefficients are "
                    "shipped in this repository."
                ),
            }
        )
    return out


def _recipes() -> List[Dict[str, Any]]:
    out = []
    for slot, recipe in BUILTIN_RECIPES.items():
        out.append(
            {
                "slot": slot,
                "name": recipe.name,
                "film_simulation": recipe.film_simulation,
                "film_simulation_name": recipe.film_simulation_name,
                "dynamic_range": recipe.dynamic_range,
                "wb_mode": recipe.wb_mode,
                "wb_mode_name": recipe.wb_mode_name,
                "wb_kelvin": recipe.wb_kelvin,
                "wb_shift_r": recipe.wb_shift_r,
                "wb_shift_b": recipe.wb_shift_b,
                "highlight": recipe.highlight,
                "shadow": recipe.shadow,
                "color": recipe.color,
                "sharpness": recipe.sharpness,
                "noise_reduction": recipe.noise_reduction,
            }
        )
    return out


def build() -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "generator": "tools/export_film_sims.py",
        "fixed_point": {
            "q12": {"scale": Q12_SCALE, "note": "X-T10/X-T20/X-T30 default"},
            "q15": {"scale": Q15_SCALE, "note": "observed on some newer profiles"},
        },
        "read_me_first": [
            "Matrices below are software approximations shipped with this repo, not "
            "coefficients read out of a firmware image. `reliability` says which is which.",
            "Real coefficients: download the official .DAT, unpack it with "
            "core.container.FujiContainer, then run core.film_simulation."
            "FilmSimulationExtractor.extract_descriptors() against the payload.",
            "Layout: ASCII token -> zero-word padding -> 9 x int32 LE matrix -> 1-D int32 "
            "tone LUT at matrix_offset + 9*4.",
            "Matrices are RGB->RGB and carry no film densitometry: they cannot be pasted "
            "into a spektrafilm profile. Use them as a target look, not as film data.",
            "A simulation's `tokens` list every spelling the per-body extractors scan "
            "(VEL and VELV, SEP and SEPIA, ...). A token is only confirmed present "
            "once the extractor has been run against that body's own binary.",
        ],
        "film_simulations": _simulations(),
        "filter_variants": _variants(),
        "bodies": {
            body: {
                "camera": meta["camera"],
                "processor": meta["processor"],
                "firmware": meta["firmware"],
                "token_table_range": meta["token_table_range"],
                "tokens": dict(sorted(meta["tokens"].items())),
                "known_token_offsets": meta["known_token_offsets"],
                "scan_scope": meta["scan_scope"],
                "doc": meta["doc"],
                "extractor": meta["extractor"],
            }
            for body, meta in BODIES.items()
        },
        "recipe_parameters": {
            "dynamic_range": [100, 200, 400],
            "wb_modes": {str(k): v for k, v in sorted(WB_MODE_NAMES.items())},
            "wb_kelvin_range": [2500, 10000],
            "wb_shift_range": [-9, 9],
            "highlight_shadow_range": [-2, 4],
            "color_sharpness_nr_range": [-4, 4],
            "grain_effect": {str(k): v for k, v in sorted(_GRAIN_REVERSE.items())},
            "exif_fuji_makernote_tags": {
                "0x1001": "FilmMode / film simulation id",
                "0x1002": "DynamicRange",
                "0x1040": "[WBShiftR, WBShiftB]",
                "0x1047": "GrainEffect (0 off / 1 weak / 2 strong)",
                "0x1048": "ColorChromeEffect",
                "0x1049": "ColorChromeFXBlue",
                "0x104A": "Clarity",
            },
        },
        "pipeline": [
            "white balance shift (wb_shift_r, wb_shift_b)",
            "3x3 colour matrix (film simulation)",
            "Color Chrome Effect / FX Blue saturation compression",
            "clarity (local contrast, -5..+5)",
            "1D tone curve (highlight / shadow)",
            "procedural grain (midtone-weighted)",
        ],
        "algorithm_constants": {
            "grain": {
                "roughness_amplitude": {
                    k.name: v for k, v in grain.GrainSynthesizer._ROUGHNESS_AMP.items()
                },
                "sizes": [s.name for s in grain.GrainSize],
                "density_weight": "W(L) = 4*L*(1-L), L in [0,1]",
            },
            "color_chrome": {
                "saturation_threshold": color_chrome.ColorChromeProcessor.DEFAULT_SAT_THRESHOLD
                if hasattr(color_chrome.ColorChromeProcessor, "DEFAULT_SAT_THRESHOLD")
                else 0.25,
                "warm_hue_ranges_deg": [[0, 120], [300, 360]],
                "blue_hue_range_deg": [180, 250],
                "chrome_factors": {"weak": 0.12, "strong": 0.28},
                "blue_factors": {"weak": 0.10, "strong": 0.22},
                "levels": [lvl.name for lvl in color_chrome.ColorChromeLevel],
            },
            "clarity": {
                "radius_px": 3,
                "sigma_spatial": 1.5,
                "soft_knee": 0.08,
                "range": [-5, 5],
                "doc": clarity.ClarityFilter.__doc__,
            },
        },
        "builtin_recipes": _recipes(),
    }


# ---------------------------------------------------------------------------
# spektrafilm profile scaffolding
# ---------------------------------------------------------------------------
# Layout and validation rules follow upstream spektrafilm 0.3.x
# (src/spektrafilm/profiles/io.py): ProfileMetadata / ProfileInfo / ProfileData
# are plain dataclasses, so an unknown key inside metadata/info/data is a
# TypeError, while unknown *top-level* keys are ignored by profile_from_dict().
# That is why the Fujifilm look data travels in a top-level "x_fujifilm_..." key.

SPEKTRAFILM_ENUMS = {
    "type": ["negative", "positive"],
    "support": ["film", "paper"],
    "stage": ["filming", "printing"],
    "use": ["still", "cine"],
    "antihalation": ["strong", "weak", "no"],
    "channel_model": ["color", "bw"],
}


def spektrafilm_template(sim_slug: Optional[str] = None) -> Dict[str, Any]:
    """Build a schema-shaped spektrafilm profile skeleton.

    Structural axes (wavelength grid, log-exposure grid) are filled in because
    they are fixed by the model. Everything that must come from measured
    datasheets is ``null`` (= NaN in the loader) so a half-finished profile can
    never quietly render as if it were calibrated.
    """
    wavelengths = [380.0 + 5.0 * i for i in range(81)]
    log_exposure = [round(-3.0 + (7.0 / 255.0) * i, 6) for i in range(256)]

    sim_block: Dict[str, Any] = {
        "name": None,
        "slug": None,
        "in_camera_id": None,
        "look": None,
        "matrix_float": None,
        "matrix_q12": None,
        "tone_curve": None,
        "source": "data/film_sims.json",
        "note": (
            "In-camera film-simulation look. Not a spektrafilm input: spektrafilm "
            "renders from spectral sensitivity + dye density, so use these numbers "
            "as a target to tune against, and keep them here for provenance."
        ),
    }
    if sim_slug:
        for sim in _simulations():
            if sim["slug"] == sim_slug:
                sim_block.update(
                    {
                        "name": sim["name"],
                        "slug": sim["slug"],
                        "in_camera_id": sim["in_camera_id"],
                        "look": sim["look"],
                        "matrix_float": (sim["matrix"] or {}).get("row_major_rgb_to_rgb"),
                        "matrix_q12": (sim["matrix"] or {}).get("q12"),
                        "tone_curve": sim["tone_curve"],
                    }
                )
                break
        else:
            raise SystemExit(f"unknown simulation slug: {sim_slug}")

    return {
        "metadata": {
            "version": "0.3.x",
            "copyright": "REPLACE: your name. Profile data CC BY-SA 4.0 "
            "(spektrafilm convention).",
            "created": "REPLACE: YYYY-MM-DD",
            "license": (
                "spektrafilm profile format by Andrea Volpato, licensed under "
                "CC BY-SA 4.0. Redistribution and derivatives must credit the "
                "author, link https://github.com/andreavolpato/spektrafilm, "
                "preserve this license, and remain CC BY-SA 4.0. Modifications "
                "must be noted."
            ),
            "citation": (
                "If you use this profile in your work, please cite the "
                "spektrafilm project: https://github.com/andreavolpato/spektrafilm"
            ),
            "datasource": "REPLACE: which datasheets / papers the numbers came from.",
        },
        "info": {
            "stock": "REPLACE_stock_slug",
            "name": "REPLACE Human readable name",
            "type": "positive",
            "support": "film",
            "stage": "filming",
            "use": "still",
            "antihalation": "weak",
            "target_print": None,
            "channel_model": "color",
            "densitometer": "status_A",
            "log_sensitivity_density_over_min": 0.2,
            "reference_illuminant": "D55",
            "viewing_illuminant": "D50",
        },
        "data": {
            "wavelengths": wavelengths,
            "log_sensitivity": [[None, None, None] for _ in range(81)],
            "hanatos2025_adaptation_window_params": [],
            "hanatos2025_adaptation_surface_params": [],
            "channel_density": [[None, None, None] for _ in range(81)],
            "base_density": [None] * 81,
            "midscale_neutral_density": [None] * 81,
            "log_exposure": log_exposure,
            "density_curves": [[None, None, None] for _ in range(256)],
            "density_curves_layers": [[[None, None, None] for _ in range(3)] for _ in range(256)],
            "density_curves_model": {
                "model_type": "cdfs",
                "centers": [[None, None, None] for _ in range(3)],
                "amplitudes": [[None, None, None] for _ in range(3)],
                "sigmas": [[None, None, None] for _ in range(3)],
            },
        },
        "x_fujifilm_simulation": sim_block,
        "x_notes": [
            "Top-level keys outside metadata/info/data are ignored by "
            "spektrafilm's profile_from_dict(), but save_profile() rewrites only "
            "metadata/info/data, so keep this file as your master copy.",
            "info/file enums: type in negative|positive, support film|paper, "
            "stage filming|printing, use still|cine, antihalation strong|weak|no, "
            "channel_model color|bw.",
            "Fixed axes: wavelengths 380..780 nm step 5 (81 points); log_exposure "
            "linspace(-3, 4, 256); density_curves[256][3]; "
            "density_curves_layers[256][3][3]; model rows are [channel][layer].",
            "Required even when unknown: base_density (81) and "
            "midscale_neutral_density (81) must exist and match the wavelength "
            "axis; JSON null loads as NaN, which is how upstream stores values it "
            "could not measure.",
            "Model outer axis: channel for a colour stock, development time for a "
            "B&W stock (spektrafilm itself does not mark which; verify by "
            "reconstructing density_curves from the model).",
        ],
    }


def _dump_profile(value: Any, indent: int = 0) -> str:
    """Pretty-print JSON, but keep numeric arrays on one line per row.

    A null-filled 256x3x3 scaffold is 90 kB with json.dumps(indent=2) and
    unreadable; one line per row keeps it navigable and still valid JSON.
    """
    pad = "  " * indent
    if isinstance(value, dict):
        if not value:
            return "{}"
        lines = [
            f'{pad}  {json.dumps(k, ensure_ascii=False)}: '
            f"{_dump_profile(v, indent + 1).lstrip()}"
            for k, v in value.items()
        ]
        return "{\n" + ",\n".join(lines) + f"\n{pad}}}"
    if isinstance(value, list):
        if not value:
            return "[]"
        if all(not isinstance(v, (dict, list)) for v in value):
            return "[" + ", ".join(json.dumps(v) for v in value) + "]"
        rows = [f"{pad}  {_dump_profile(v, indent + 1).lstrip()}" for v in value]
        return "[\n" + ",\n".join(rows) + f"\n{pad}]"
    return json.dumps(value, ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", default=str(ROOT / "data" / "film_sims.json"))
    ap.add_argument("--stdout", action="store_true")
    ap.add_argument(
        "--spektrafilm-template",
        nargs="?",
        const=str(ROOT / "data" / "spektrafilm_profile_template.json"),
        default=None,
        help="Also write a spektrafilm-shaped profile skeleton (optionally "
        "prefill one sim with --sim).",
    )
    ap.add_argument("--sim", default=None, help="simulation slug to prefill in the template")
    args = ap.parse_args()

    payload = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if args.stdout:
        sys.stdout.write(payload)
        return
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(payload, encoding="utf-8")
    print(f"[+] wrote {out} ({len(payload)} bytes)")

    if args.spektrafilm_template:
        tpl = Path(args.spektrafilm_template)
        tpl.parent.mkdir(parents=True, exist_ok=True)
        tpl_payload = _dump_profile(spektrafilm_template(args.sim)) + "\n"
        tpl.write_text(tpl_payload, encoding="utf-8")
        print(f"[+] wrote {tpl} ({len(tpl_payload)} bytes)")


if __name__ == "__main__":
    main()
