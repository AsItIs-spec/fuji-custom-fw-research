"""Tests for the film-simulation -> spektrafilm profile generator.

A synthetic donor profile is built in-memory, so these tests do not need
upstream spektrafilm data (which is CC BY-SA 4.0 and not shipped here).
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.export_film_sims import build as build_filmsim_export, _dump_profile  # noqa: E402
from tools.make_sim_profiles import (  # noqa: E402
    RECIPES,
    _curve_from_model,
    curves_from_model,
    generate,
    metrics,
    reshape_model,
    validate,
)


def synthetic_donor(falling: bool = False) -> dict:
    """A small but structurally valid negative-stock donor profile."""
    wavelengths = [380.0 + 5.0 * i for i in range(81)]
    log_exposure = [-3.0 + (7.0 / 255.0) * i for i in range(256)]
    model = {
        "model_type": "cdfs",
        "centers": [[-1.0, -0.6, 0.1], [-0.8, -0.7, 0.2], [-1.1, -0.5, 0.0]],
        "amplitudes": [[0.9, 0.8, 0.7], [0.85, 0.82, 0.66], [0.7, 0.7, 0.6]],
        "sigmas": [[0.4, 0.4, 0.37], [0.42, 0.4, 0.38], [0.39, 0.41, 0.36]],
    }
    curves = curves_from_model(model, log_exposure, falling)
    layers = [
        [[curves[i][c] / 3.0 for _ in range(3)] for c in range(3)]
        for i in range(len(log_exposure))
    ]
    return {
        "metadata": {
            "version": "0.3.2",
            "copyright": "Copyright (c) 2026 Andrea Volpato. Licensed under CC BY-SA 4.0.",
            "created": "2026-05-28",
            "license": "CC BY-SA 4.0",
            "citation": "cite spektrafilm",
            "datasource": "synthetic test donor",
        },
        "info": {
            "stock": "synthetic_donor",
            "name": "Synthetic Donor 400",
            "type": "positive" if falling else "negative",
            "support": "film",
            "stage": "filming",
            "use": "still",
            "antihalation": "weak",
            "target_print": None,
            "channel_model": "color",
            "densitometer": "status_A" if falling else "status_M",
            "log_sensitivity_density_over_min": 0.2,
            "reference_illuminant": "D55",
            "viewing_illuminant": "D50",
        },
        "data": {
            "wavelengths": wavelengths,
            "log_sensitivity": [[-2.0, -1.5, -1.0] for _ in range(81)],
            "hanatos2025_adaptation_window_params": [400.0, 30.0, 600.0, 40.0],
            "hanatos2025_adaptation_surface_params": [[0.0] * 15 for _ in range(3)],
            "channel_density": [[0.1, 0.2, 0.3] for _ in range(81)],
            "base_density": [0.09] * 81,
            "midscale_neutral_density": [0.6] * 81,
            "log_exposure": log_exposure,
            "density_curves": curves,
            "density_curves_layers": layers,
            "density_curves_model": model,
        },
    }


def recipe(slug):
    return next(r for r in RECIPES if r["slug"] == slug)


class TestGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.export = build_filmsim_export()
        cls.donor = synthetic_donor()

    def make(self, slug, donor=None):
        return generate(donor or self.donor, recipe(slug), self.export)

    # ---------------------------------------------------------------- structure
    def test_every_profile_passes_validation(self):
        for r in RECIPES:
            with self.subTest(sim=r["slug"]):
                self.assertEqual(validate(self.make(r["slug"])), [])

    def test_every_sim_in_the_catalogue_has_a_recipe(self):
        slugs = {s["slug"] for s in self.export["film_simulations"]}
        self.assertEqual({r["slug"] for r in RECIPES}, slugs)

    def test_stock_names_are_unique(self):
        stocks = [r["stock"] for r in RECIPES]
        self.assertEqual(len(stocks), len(set(stocks)))

    # --------------------------------------------------------------- spectral
    def test_measured_spectral_data_is_untouched(self):
        prof = self.make("eterna")
        for key in ("wavelengths", "log_sensitivity", "channel_density",
                    "base_density", "midscale_neutral_density",
                    "hanatos2025_adaptation_window_params",
                    "hanatos2025_adaptation_surface_params", "log_exposure"):
            self.assertEqual(prof["data"][key], self.donor["data"][key], key)

    def test_sampled_curves_follow_the_model(self):
        prof = self.make("classic_negative")
        falling = prof["info"]["type"] == "positive"
        rebuilt = curves_from_model(prof["data"]["density_curves_model"],
                                    prof["data"]["log_exposure"], falling)
        for got, want in zip(prof["data"]["density_curves"], rebuilt):
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=9)

    def test_layer_tensor_tracks_the_total(self):
        prof = self.make("classic_chrome")
        curves = prof["data"]["density_curves"]
        layers = prof["data"]["density_curves_layers"]
        self.assertEqual(len(layers), len(curves))
        # every layer curve must have the same monotonicity as the total
        rising = prof["info"]["type"] == "negative"
        for i in range(1, len(layers)):
            for c in range(3):
                d = layers[i][c][0] - layers[i - 1][c][0]
                self.assertGreaterEqual(d, -1e-5) if rising else self.assertLessEqual(d, 1e-5)

    # -------------------------------------------------------------- behaviour
    def test_monochrome_has_one_shared_curve(self):
        prof = self.make("monochrome")
        for row in prof["data"]["density_curves"]:
            self.assertAlmostEqual(row[0], row[1], places=12)
            self.assertAlmostEqual(row[1], row[2], places=12)

    def test_sepia_is_a_warm_duotone(self):
        prof = self.make("sepia")
        top = prof["data"]["density_curves"][-1]
        self.assertGreater(top[0], top[1])
        self.assertGreater(top[1], top[2])

    def test_velvia_is_more_chromatic_and_eterna_less(self):
        xs = self.donor["data"]["log_exposure"]
        base = metrics(curves_from_model(self.donor["data"]["density_curves_model"], xs, False), xs)

        def ratio(slug):
            prof = self.make(slug)
            m = metrics(prof["data"]["density_curves"], xs)
            return m["chroma"] / base["chroma"]

        self.assertGreater(ratio("velvia"), ratio("provia"))
        self.assertLess(ratio("eterna"), ratio("provia"))
        self.assertLess(ratio("eterna_bleach_bypass"), ratio("eterna"))

    def test_contrast_knob_changes_slope_monotonically(self):
        xs = self.donor["data"]["log_exposure"]
        model = self.donor["data"]["density_curves_model"]
        slopes = []
        for k in (-0.3, 0.0, 0.3):
            m = reshape_model(model, k=k, s=1.0, r=1.0)
            slopes.append(metrics(curves_from_model(m, xs, False), xs)["slope"])
        self.assertEqual(slopes, sorted(slopes))

    def test_chroma_zero_collapses_channels_at_model_level(self):
        xs = self.donor["data"]["log_exposure"]
        m = reshape_model(self.donor["data"]["density_curves_model"], k=0.0, s=0.0, r=1.0)
        for c in range(3):
            self.assertEqual(m["centers"][c], m["centers"][0])
            self.assertEqual(m["amps" if False else "amplitudes"][c], m["amplitudes"][0])

    def test_positive_donor_also_works(self):
        donor = synthetic_donor(falling=True)
        prof = self.make("classic_chrome", donor)
        self.assertEqual(prof["info"]["type"], "positive")
        self.assertEqual(validate(prof), [])
        self.assertGreater(prof["data"]["density_curves"][0][0],
                           prof["data"]["density_curves"][-1][0])

    # ------------------------------------------------------------ provenance
    def test_notes_and_provenance_are_present(self):
        prof = self.make("classic_negative")
        self.assertIn("Not measured data", prof["unspektrawesome_note"])
        self.assertIn("Synthetic Donor 400", prof["unspektrawesome_note"])
        block = prof["x_spektrafilm_emulation"]
        self.assertEqual(block["donor_profile"], "fujifilm_xtra_400")
        self.assertIn("slope_ratio", block["measured"])
        self.assertIn("CC BY-SA 4.0", prof["metadata"]["license"])

    def test_dump_round_trips_and_stays_json_valid(self):
        prof = self.make("reala_ace")
        text = _dump_profile(prof)
        again = json.loads(text)
        self.assertEqual(again["info"]["stock"], "fujifilm_reala_ace")
        self.assertEqual(len(again["data"]["density_curves"]), 256)

    # ----------------------------------------------------- validator strictness
    def test_unknown_metadata_key_is_rejected(self):
        """The reference file ships metadata.unspektrawesome_note, which upstream
        builds with ProfileMetadata(**dict) and therefore cannot load."""
        prof = self.make("classic_negative")
        prof["metadata"]["unspektrawesome_note"] = "boom"
        errs = validate(prof)
        self.assertTrue(any("metadata has unknown key" in e for e in errs), errs)

    def test_missing_model_would_be_caught_by_shape_checks(self):
        prof = self.make("classic_negative")
        del prof["data"]["density_curves_model"]
        self.assertTrue(validate(prof))


if __name__ == "__main__":
    unittest.main()
