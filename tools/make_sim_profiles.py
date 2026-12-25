#!/usr/bin/env python3
"""Generate spektrafilm profiles that emulate Fujifilm's in-camera film sims.

Same idea as the ``fujifilm_classic_neg.json`` reference recipe (the file this
tool was written for): take a *measured* spektrafilm profile for a real stock —
the donor — keep its measured spectral data, grain layers, halation and DIR
couplers untouched, and reshape only the characteristic curves until the render
sits where the film simulation sits.

Reshaping happens on the parametric curve model (``density_curves_model``), and
the sampled curves are regenerated from it, so both of spektrafilm's code paths
agree: ``runtime/stages/filming.py`` develops from ``density_curves`` /
``density_curves_layers``, while ``runtime/stages/printing.py`` and the
print-curve morph read ``density_curves_model``. A profile that reshapes only
the samples renders, but breaks as a paper and fails the model<->samples check
(upstream's own samples reproduce their model to ~1e-3, so regenerating them is
faithful).

Three knobs act on the model:

  * ``k`` (contrast)   narrows the CDF width: S'[c][l] = S[c][l] / (1 + k)
  * ``s`` (chroma)     pulls each layer's amplitude towards the channel mean:
                       A'[c][l] = meanA[l] + s * (A[c][l] - meanA[l])
  * ``r`` (range)      scales every amplitude: A'' = r * A'
  * ``neutralize``     also averages the CDF centres and widths per layer, so
                       all three channels share one curve (monochrome)
  * ``tint``           optional per-channel amplitude multiplier (sepia tone)

The knobs are set by hand per simulation, exactly like the attached reference
file ("saturation x0.85, contrast k=+0.35, density range x0.92"). They are
aesthetic choices, not measurements — so every profile also records what the
reshape *measured* (mid-scale slope, midtone chroma, Dmax) next to the donor's
own numbers, and both travel in the file under ``x_spektrafilm_emulation``.
Note that the knobs do not act independently: steepening the curves (``k``)
widens channel spread, so "chroma x0.85" plus "contrast +0.35" can still end up
more chromatic than the donor. The measured block is the honest answer.

Donors are NOT shipped here: upstream profile data is CC BY-SA 4.0 and this repo
is MIT. Fetch them once:

    git clone --depth 1 https://github.com/andreavolpato/spektrafilm /tmp/spk
    cp /tmp/spk/src/spektrafilm/data/profiles/*.json data/spektrafilm_donors/

Usage:
    python3 tools/make_sim_profiles.py --list
    python3 tools/make_sim_profiles.py                      # all sims
    python3 tools/make_sim_profiles.py --sim classic_neg
    python3 tools/make_sim_profiles.py --verify             # donor model fit check
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.export_film_sims import _dump_profile, build as build_filmsim_export  # noqa: E402

DONOR_DIR = ROOT / "data" / "spektrafilm_donors"
OUT_DIR = ROOT / "data" / "sim_profiles"
TODAY = "2026-12-25"

LICENSE_TEXT = (
    "spektrafilm profile by Andrea Volpato, licensed under CC BY-SA 4.0. "
    "Redistribution and derivatives must credit the author, link the project "
    "(https://github.com/andreavolpato/spektrafilm), preserve this license, and "
    "remain CC BY-SA 4.0. Modifications must be noted. Full text of the license "
    "and attribution requirements: "
    "https://github.com/andreavolpato/spektrafilm/blob/main/SPEKTRAFILM_LICENSE.txt."
)

# ---------------------------------------------------------------------------
# Per-simulation recipes.
#
#   params.s  chroma: layer amplitudes pulled towards the channel mean
#   params.k  contrast: CDF width divided by (1 + k)
#   params.r  density range multiplier
#   neutralize  share one curve across channels (monochrome)
#   tint        per-channel amplitude multiplier (duotone)
#
# The tool records what each reshape actually measured against the donor:
#   slope  = mid-scale gradient, (D(x75) - D(x25)) / (x75 - x25), mean of channels
#   chroma = midtone channel spread, mean over x in the middle 40-60% band
#   dmax   = maximum density
# ---------------------------------------------------------------------------
RECIPES: List[Dict[str, Any]] = [
    {
        "slug": "provia",
        "stock": "fujifilm_provia",
        "name": "Fujifilm Provia",
        "donor": "fujifilm_provia_100f",
        "params": {"s": 1.00, "k": 0.00, "r": 1.00},
        "look": "Baseline neutral. Stock data untouched — this is the donor itself, "
        "renamed for the simulation menu entry.",
    },
    {
        "slug": "velvia",
        "stock": "fujifilm_velvia",
        "name": "Fujifilm Velvia",
        "donor": "fujifilm_velvia_100",
        "params": {"s": 1.42, "k": 0.20, "r": 1.00},
        "look": "Saturated primaries, harder green/blue separation, slightly "
        "steeper curves.",
    },
    {
        "slug": "astia",
        "stock": "fujifilm_astia",
        "name": "Fujifilm Astia",
        "donor": "fujifilm_provia_100f",
        "params": {"s": 0.80, "k": -0.12, "r": 0.97},
        "look": "Softer than Provia: gentler curves and a desaturated dye response.",
    },
    {
        "slug": "classic_chrome",
        "stock": "fujifilm_classic_chrome",
        "name": "Fujifilm Classic Chrome",
        "donor": "kodak_kodachrome_64",
        "params": {"s": 0.78, "k": 0.15, "r": 0.95},
        "look": "Muted documentary reversal palette; Kodachrome 64 is the closest "
        "measured stock to what the sim quotes.",
    },
    {
        "slug": "pro_neg_hi",
        "stock": "fujifilm_pro_neg_hi",
        "name": "Fujifilm Pro Neg Hi",
        "donor": "fujifilm_pro_400h",
        "params": {"s": 1.01, "k": 0.25, "r": 1.00},
        "look": "Portrait stock with a punchier curve than Std, same spectral data.",
    },
    {
        "slug": "pro_neg_std",
        "stock": "fujifilm_pro_neg_std",
        "name": "Fujifilm Pro Neg Std",
        "donor": "fujifilm_pro_400h",
        "params": {"s": 0.88, "k": -0.25, "r": 0.98},
        "look": "Softest graduation of the colour sims: flatter slope, gentler "
        "chroma.",
    },
    {
        "slug": "monochrome",
        "stock": "fujifilm_monochrome",
        "name": "Fujifilm Monochrome",
        "donor": "fujifilm_pro_400h",
        "params": {"s": 0.00, "k": 0.15, "r": 1.00},
        "look": "Neutral monochrome: one shared curve for all three channels, so the "
        "render integrates to grey. See the mono caveat in the note.",
    },
    {
        "slug": "sepia",
        "stock": "fujifilm_sepia",
        "name": "Fujifilm Sepia",
        "donor": "fujifilm_pro_400h",
        "params": {"s": 0.00, "k": 0.10, "r": 0.98},
        "tint": [1.06, 1.00, 0.88],
        "look": "Monochrome plus a warm duotone tilt on the layer amplitudes.",
    },
    {
        "slug": "acros",
        "stock": "fujifilm_acros",
        "name": "Fujifilm Acros",
        "donor": "fujifilm_pro_400h",
        "params": {"s": 0.00, "k": -0.05, "r": 1.00},
        "look": "Monochrome with a softer slope, standing in for Acros' extended "
        "shadow graduation.",
    },
    {
        "slug": "eterna",
        "stock": "fujifilm_eterna",
        "name": "Fujifilm Eterna",
        "donor": "kodak_vision3_250d",
        "params": {"s": 0.79, "k": -0.40, "r": 0.95},
        "look": "Flat cinema profile: much gentler slope, desaturated layers; "
        "Vision3 250D supplies the cine-stock spectral data.",
    },
    {
        "slug": "classic_negative",
        "aliases": ["classic_neg"],
        "stock": "fujifilm_classic_neg",
        "name": "Fujifilm Classic Neg",
        "donor": "fujifilm_xtra_400",
        "params": {"s": 0.92, "k": 0.35, "r": 0.92},
        "look": "The attached reference recipe, expressed as measurements: X-TRA 400 "
        "spectral data, punchier midtones, slightly matte density range.",
    },
    {
        "slug": "nostalgic_neg",
        "stock": "fujifilm_nostalgic_neg",
        "name": "Fujifilm Nostalgic Neg",
        "donor": "kodak_gold_200",
        "params": {"s": 1.10, "k": 0.20, "r": 0.96},
        "look": "1970s American colour: Gold 200's warm dye set with a little more "
        "separation and a tighter density range.",
    },
    {
        "slug": "eterna_bleach_bypass",
        "stock": "fujifilm_eterna_bleach_bypass",
        "name": "Fujifilm Eterna Bleach Bypass",
        "donor": "kodak_vision3_250d",
        "params": {"s": 0.39, "k": 0.60, "r": 0.90},
        "look": "Bleach-bypass process: steep curves, strongly desaturated layers, "
        "compressed density range.",
    },
    {
        "slug": "reala_ace",
        "stock": "fujifilm_reala_ace",
        "name": "Fujifilm Reala ACE",
        "donor": "fujifilm_c200",
        "params": {"s": 1.00, "k": 0.00, "r": 1.00},
        "look": "Natural rendering: C200's spectral data with the curves left alone.",
    },
]

MONO_SLUGS = {"monochrome", "sepia", "acros"}


# ---------------------------------------------------------------------------
# model <-> curves
# ---------------------------------------------------------------------------
def _phi(z: float) -> float:
    """Standard normal CDF (upstream fits `model_type='cdfs'`)."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _curve_from_model(model: Dict[str, Any], log_exposure: Sequence[float],
                      channel: int, falling: bool = False) -> List[float]:
    """Rebuild one channel's density curve from the model.

    Negatives accumulate density with exposure (rising CDF). Positives are the
    other way round: upstream's slides store the same cdf parameters but the
    curve *falls* with log exposure — rebuilding a Provia with a rising CDF is
    off by ~2 density units.
    """
    centers = model["centers"][channel]
    amps = model["amplitudes"][channel]
    sigmas = model["sigmas"][channel]
    out = []
    for x in log_exposure:
        total = 0.0
        for a, c, s in zip(amps, centers, sigmas):
            s = s if s > 1e-6 else 1e-6
            z = (x - c) / s
            total += a * ((1.0 - _phi(z)) if falling else _phi(z))
        out.append(total)
    return out


def curves_from_model(model: Dict[str, Any], log_exposure: Sequence[float],
                      falling: bool) -> List[List[float]]:
    return [[_curve_from_model(model, log_exposure, c, falling)[i]
             for c in range(3)] for i in range(len(log_exposure))]


def reshape_model(model: Dict[str, Any], k: float, s: float, r: float,
                  tint: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """Apply contrast / chroma / range (plus optional tint).

    ``s`` is *chroma retention relative to neutral*: 0 collapses all three
    channels onto one shared curve (monochrome), 1 keeps the donor's channel
    structure, >1 exaggerates it.

    Blending in model space — amplitudes, CDF centres and widths together — is
    what makes that true. Blending amplitudes alone does not: a measured donor's
    per-channel amplitudes partly compensate its per-channel centre/width
    offsets, so "pull amplitudes to the mean" can *raise* midtone chroma. That
    is exactly what happens on X-TRA 400.
    """
    if k <= -0.95:
        raise ValueError("contrast k must be > -0.95")
    amps = [list(row) for row in model["amplitudes"]]
    centers = [list(row) for row in model["centers"]]
    sigmas = [list(row) for row in model["sigmas"]]
    n_layers = len(amps[0])

    if r != 1.0:
        for c in range(3):
            for l in range(n_layers):
                amps[c][l] *= r

    if s != 1.0:
        for l in range(n_layers):
            n_amp = sum(amps[c][l] for c in range(3)) / 3.0
            n_center = sum(centers[c][l] for c in range(3)) / 3.0
            n_sigma = sum(sigmas[c][l] for c in range(3)) / 3.0
            for c in range(3):
                amps[c][l] = n_amp + s * (amps[c][l] - n_amp)
                centers[c][l] = n_center + s * (centers[c][l] - n_center)
                sigmas[c][l] = n_sigma + s * (sigmas[c][l] - n_sigma)

    if k != 0.0:
        for c in range(3):
            for l in range(n_layers):
                sigmas[c][l] = sigmas[c][l] / (1.0 + k)

    if tint:
        for c in range(3):
            for l in range(n_layers):
                amps[c][l] *= float(tint[c])

    return {
        "model_type": model.get("model_type", "cdfs"),
        "centers": centers,
        "amplitudes": amps,
        "sigmas": sigmas,
    }


# ---------------------------------------------------------------------------
# measurements
# ---------------------------------------------------------------------------
def metrics(curves: List[List[float]], log_exposure: Sequence[float]) -> Dict[str, float]:
    """Mid-scale slope and midtone chroma of a density-curve set."""
    n = len(curves)
    i25, i75 = int(n * 0.25), int(n * 0.75)
    dx = log_exposure[i75] - log_exposure[i25]
    slope = 0.0
    for c in range(3):
        slope += abs(curves[i75][c] - curves[i25][c]) / dx
    slope /= 3.0

    lo, hi = int(n * 0.40), int(n * 0.60)
    chroma = 0.0
    for i in range(lo, hi):
        chroma += max(curves[i]) - min(curves[i])
    chroma /= max(1, hi - lo)
    dmax = max(max(row) for row in curves)
    return {"slope": slope, "chroma": chroma, "dmax": dmax}


def _bisect(f, lo: float, hi: float, target: float, iters: int = 48) -> float:
    """Solve f(x) = target for monotone increasing f on [lo, hi]."""
    flo, fhi = f(lo), f(hi)
    if target <= flo:
        return lo
    if target >= fhi:
        return hi
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ---------------------------------------------------------------------------
# profile construction
# ---------------------------------------------------------------------------
def generate(donor: Dict[str, Any], recipe: Dict[str, Any],
             sim_export: Dict[str, Any]) -> Dict[str, Any]:
    src = donor["data"]
    falling = donor["info"].get("type") == "positive"
    xs = list(src["log_exposure"])
    model_old = src["density_curves_model"]

    params = {
        "k": float(recipe["params"].get("k", 0.0)),
        "s": float(recipe["params"].get("s", 1.0)),
        "r": float(recipe["params"].get("r", 1.0)),
        "tint": recipe.get("tint"),
    }
    model_new = reshape_model(
        model_old,
        k=params["k"],
        s=params["s"],
        r=params["r"],
        tint=params["tint"],
    )

    old_curves = [_curve_from_model(model_old, xs, c, falling) for c in range(3)]
    new_curves = [_curve_from_model(model_new, xs, c, falling) for c in range(3)]
    density_curves = [[new_curves[c][i] for c in range(3)] for i in range(len(xs))]

    # layer decomposition: rescale each exposure's layers to the new total
    layers_new: List[List[List[float]]] = []
    for i, row in enumerate(src["density_curves_layers"]):
        new_row = []
        for c in range(3):
            old_total = old_curves[c][i]
            ratio = (new_curves[c][i] / old_total) if abs(old_total) > 1e-6 else 1.0
            new_row.append([v * ratio for v in row[c]])
        layers_new.append(new_row)

    donor_base = metrics(curves_from_model(model_old, xs, falling), xs)
    achieved = metrics(curves_from_model(model_new, xs, falling), xs)

    sym = next((x for x in sim_export["film_simulations"] if x["slug"] == recipe["slug"]), None)
    sim_name = sym["name"] if sym else recipe["name"]
    note = (
        f"Custom Unspektrawesome recipe emulating the Fujifilm {sim_name} film "
        f"simulation. Derived from the original-repo {donor['info']['name']} profile "
        f"({recipe['donor']}): measured spectral data, grain layers, halation and DIR "
        f"couplers are unchanged; only the characteristic curves are reshaped "
        f"(contrast k={params['k']:+.3f} -> mid-slope "
        f"x{achieved['slope'] / max(1e-9, donor_base['slope']):.2f}, "
        f"chroma s={params['s']:.3f} -> midtone chroma "
        f"x{(achieved['chroma'] / donor_base['chroma']) if donor_base['chroma'] else 0.0:.3f}, "
        f"density range x{params['r']:.2f}"
        + (f", tint {params['tint']}" if params["tint"] else "")
        + "). Look intent: "
        + recipe["look"].rstrip(".")
        + ". Not measured data of the digital simulation."
    )
    if recipe["slug"] in MONO_SLUGS:
        note += (
            " Monochrome emulation: the three channels share one curve, but the "
            "donor's colour dye spectra are kept, so a slight residual cast can "
            "remain — a true B&W profile needs a B&W donor, which upstream does "
            "not ship."
        )

    info = dict(donor["info"])
    info["stock"] = recipe["stock"]
    info["name"] = recipe["name"]

    profile: Dict[str, Any] = {
        "metadata": {
            "version": donor["metadata"].get("version", "0.3.x"),
            "copyright": "Copyright (c) 2026 Andrea Volpato. Licensed under CC BY-SA 4.0.",
            "created": TODAY,
            "license": LICENSE_TEXT,
            "citation": donor["metadata"].get(
                "citation",
                "If you use this profile in your work, please cite the spektrafilm "
                "project: https://github.com/andreavolpato/spektrafilm",
            ),
            "datasource": (
                (donor["metadata"].get("datasource") or "spektrafilm upstream profile.").strip()
                + "\n\nMODIFIED: characteristic curves reshaped (contrast / chroma / "
                "density range) by tools/make_sim_profiles.py; spectral data unchanged. "
                f"Donor: {recipe['donor']}."
            ),
        },
        "info": info,
        "data": {
            "wavelengths": src["wavelengths"],
            "log_sensitivity": src["log_sensitivity"],
            "hanatos2025_adaptation_window_params": src["hanatos2025_adaptation_window_params"],
            "hanatos2025_adaptation_surface_params": src["hanatos2025_adaptation_surface_params"],
            "channel_density": src["channel_density"],
            "base_density": src["base_density"],
            "midscale_neutral_density": src["midscale_neutral_density"],
            "log_exposure": xs,
            "density_curves": density_curves,
            "density_curves_layers": layers_new,
            "density_curves_model": model_new,
        },
        # top-level extras: ignored by spektrafilm.profiles.io.profile_from_dict()
        "unspektrawesome_note": note,
        "x_spektrafilm_emulation": {
            "film_simulation": sim_name,
            "donor_profile": recipe["donor"],
            "donor_name": donor["info"]["name"],
            "model_params": {
                "contrast_k": round(params["k"], 6),
                "chroma_s": round(params["s"], 6),
                "range_r": params["r"],
                "tint": params["tint"],
            },
            "measured": {
                "donor": {k: round(v, 6) for k, v in donor_base.items()},
                "result": {k: round(v, 6) for k, v in achieved.items()},
                "slope_ratio": round(achieved["slope"] / donor_base["slope"], 4),
                "chroma_ratio": round(achieved["chroma"] / donor_base["chroma"], 4)
                if donor_base["chroma"]
                else None,
            },
            "look": recipe["look"],
            "target_matrix_float": (sym or {}).get("matrix", {}).get("row_major_rgb_to_rgb")
            if sym and sym.get("matrix") else None,
            "target_tone_curve": (sym or {}).get("tone_curve"),
            "caveat": "Look recipe, not measured data of the digital simulation. The "
            "camera matrices in data/film_sims.json are the tuning target, not an "
            "input to spektrafilm.",
        },
    }
    return profile


# ---------------------------------------------------------------------------
# validation (mirrors spektrafilm.profiles.io._validate_profile)
# ---------------------------------------------------------------------------
PROFILE_TYPES = {"negative", "positive"}
PROFILE_SUPPORTS = {"film", "paper"}
PROFILE_STAGES = {"filming", "printing"}
PROFILE_USES = {"still", "cine"}
PROFILE_ANTIHALATION = {"strong", "weak", "no"}
PROFILE_CHANNEL_MODELS = {"color", "bw"}

# upstream builds each section with **dict, so an unknown key is a TypeError
ALLOWED_KEYS = {
    "metadata": {"version", "copyright", "created", "license", "citation", "datasource"},
    "info": {
        "stock", "name", "type", "support", "stage", "use", "antihalation",
        "target_print", "channel_model", "densitometer",
        "log_sensitivity_density_over_min", "reference_illuminant",
        "viewing_illuminant",
    },
    "data": {
        "wavelengths", "log_sensitivity", "hanatos2025_adaptation_window_params",
        "hanatos2025_adaptation_surface_params", "channel_density", "base_density",
        "midscale_neutral_density", "log_exposure", "density_curves",
        "density_curves_layers", "density_curves_model",
    },
}
ALLOWED_MODEL_KEYS = {"model_type", "centers", "amplitudes", "sigmas"}


def _shape(v: Any) -> Any:
    if not isinstance(v, list):
        return ()
    if not v:
        return (0,)
    inner = {_shape(x) for x in v}
    return None if len(inner) != 1 else (len(v),) + inner.pop()


def validate(profile: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    info = profile["info"]
    for key, allowed in (
        ("type", PROFILE_TYPES),
        ("support", PROFILE_SUPPORTS),
        ("stage", PROFILE_STAGES),
        ("use", PROFILE_USES),
        ("antihalation", PROFILE_ANTIHALATION),
        ("channel_model", PROFILE_CHANNEL_MODELS),
    ):
        if info.get(key) not in allowed:
            errs.append(f"info.{key}={info.get(key)!r} not in {sorted(allowed)}")
    d = profile["data"]
    checks = [
        ("wavelengths", _shape(d["wavelengths"]), (81,)),
        ("log_sensitivity", _shape(d["log_sensitivity"]), (81, 3)),
        ("channel_density", _shape(d["channel_density"]), (81, 3)),
        ("base_density", _shape(d["base_density"]), (81,)),
        ("midscale_neutral_density", _shape(d["midscale_neutral_density"]), (81,)),
        ("log_exposure", _shape(d["log_exposure"]), (256,)),
        ("density_curves", _shape(d["density_curves"]), (256, 3)),
        ("density_curves_layers", _shape(d["density_curves_layers"]), (256, 3, 3)),
    ]
    for name, got, want in checks:
        if got != want:
            errs.append(f"data.{name} shape {got} != {want}")
    model = d.get("density_curves_model")
    if not isinstance(model, dict):
        errs.append("missing data.density_curves_model (upstream renders from it)")
    else:
        for key in ("centers", "amplitudes", "sigmas"):
            if _shape(model.get(key)) != (3, 3):
                errs.append(f"model.{key} shape {_shape(model.get(key))} != (3, 3)")
        if model.get("model_type") != "cdfs":
            errs.append(f"model_type {model.get('model_type')!r} != 'cdfs'")
    for key in ("metadata", "info", "data"):
        if not isinstance(profile.get(key), dict):
            errs.append(f"missing section {key}")
            continue
        extra = set(profile[key]) - ALLOWED_KEYS[key]
        if extra:
            errs.append(f"{key} has unknown key(s) {sorted(extra)} (upstream raises TypeError)")
    if isinstance(model, dict):
        extra_model = set(model) - ALLOWED_MODEL_KEYS
        if extra_model:
            errs.append(f"density_curves_model has unknown key(s) {sorted(extra_model)}")
    return errs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donors", default=str(DONOR_DIR))
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--sim", action="append", default=None, help="only these sim slugs")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify", action="store_true",
                    help="report how well each donor's model reproduces its sampled curves")
    args = ap.parse_args()

    if args.list:
        print(f"{'sim':<22} {'donor':<24} {'s':>5} {'k':>6} {'r':>5}  mono")
        for r in RECIPES:
            pa = r["params"]
            print(f"{r['slug']:<22} {r['donor']:<24} {pa.get('s', 1.0):>5.2f} "
                  f"{pa.get('k', 0.0):>+6.2f} {pa.get('r', 1.0):>5.2f}  "
                  f"{'yes' if r['params'].get('s', 1.0) == 0.0 else ''}")
        return

    donors_dir = Path(args.donors)
    out_dir = Path(args.out)
    sim_export = build_filmsim_export()

    def matches(recipe: Dict[str, Any], wanted: set) -> bool:
        names = {recipe["slug"], recipe["stock"], *recipe.get("aliases", [])}
        return bool(names & wanted)

    wanted = set(args.sim) if args.sim else None
    if wanted:
        known = set()
        for r in RECIPES:
            known |= {r["slug"], r["stock"], *r.get("aliases", [])}
        unknown = wanted - known
        if unknown:
            raise SystemExit(f"unknown sim slug(s): {sorted(unknown)}")

    written = 0
    failures = 0
    for recipe in RECIPES:
        if wanted and not matches(recipe, wanted):
            continue
        donor_path = donors_dir / f"{recipe['donor']}.json"
        if not donor_path.exists():
            print(f"[!] {recipe['slug']}: donor missing {donor_path}")
            failures += 1
            continue
        donor = json.loads(donor_path.read_text(encoding="utf-8"))
        falling = donor["info"].get("type") == "positive"

        if args.verify:
            old = [_curve_from_model(donor["data"]["density_curves_model"],
                                     donor["data"]["log_exposure"], c, falling)
                   for c in range(3)]
            obs = donor["data"]["density_curves"]
            n = len(obs) * 3
            rms = math.sqrt(sum((old[c][i] - obs[i][c]) ** 2
                                for i in range(len(obs)) for c in range(3)) / n)
            print(f"[verify] {recipe['donor']:<24} model->samples rms {rms:.4f}")
            continue

        profile = generate(donor, recipe, sim_export)
        errs = validate(profile)
        if errs:
            print(f"[!] {recipe['slug']}: {'; '.join(errs)}")
            failures += 1
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{recipe['stock']}.json"
        out_path.write_text(_dump_profile(profile) + "\n", encoding="utf-8")
        m = profile["x_spektrafilm_emulation"]["measured"]
        p = profile["x_spektrafilm_emulation"]["model_params"]
        print(f"[+] {recipe['stock']:<32} <- {recipe['donor']:<24} "
              f"k={p['contrast_k']:+.2f} s={p['chroma_s']:.2f} r={p['range_r']:.2f} "
              f"| slope x{m['slope_ratio']:.2f} chroma x{(m['chroma_ratio'] or 0):.2f} "
              f"Dmax {m['result']['dmax']:.2f}")
        written += 1

    if not args.verify:
        print(f"\n{written} profile(s) written to {out_dir}"
              + (f", {failures} skipped/failed" if failures else ""))
        if failures:
            sys.exit(1)


if __name__ == "__main__":
    main()
