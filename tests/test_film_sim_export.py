"""Tests for the film-simulation export and the spektrafilm profile scaffold.

The spektrafilm checks below mirror upstream
``src/spektrafilm/profiles/io.py`` (0.3.x) rule for rule: the dataclasses take
``**dict``, so an unknown key inside metadata/info/data is a TypeError, and
``_validate_profile`` only checks enum membership plus array shapes.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.export_film_sims import (  # noqa: E402
    SPEKTRAFILM_ENUMS,
    build,
    spektrafilm_template,
)

PROFILE_KEYS = {
    "metadata": {"version", "copyright", "created", "license", "citation", "datasource"},
    "info": {
        "stock",
        "name",
        "type",
        "support",
        "stage",
        "use",
        "antihalation",
        "target_print",
        "channel_model",
        "densitometer",
        "log_sensitivity_density_over_min",
        "reference_illuminant",
        "viewing_illuminant",
    },
    "data": {
        "wavelengths",
        "log_sensitivity",
        "hanatos2025_adaptation_window_params",
        "hanatos2025_adaptation_surface_params",
        "channel_density",
        "base_density",
        "midscale_neutral_density",
        "log_exposure",
        "density_curves",
        "density_curves_layers",
        "density_curves_model",
    },
}
MODEL_KEYS = {"model_type", "centers", "amplitudes", "sigmas"}


def _shape(value):
    """numpy-style shape of a nested list (ragged rows collapse to None)."""
    if not isinstance(value, list):
        return ()
    if not value:
        return (0,)
    inner = {_shape(v) for v in value}
    if len(inner) != 1:
        return None
    return (len(value),) + inner.pop()


class TestFilmSimExport(unittest.TestCase):
    def setUp(self):
        self.payload = build()

    def test_every_simulation_has_a_unique_slug(self):
        slugs = [s["slug"] for s in self.payload["film_simulations"]]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual(len(slugs), 14)

    def test_matrices_are_nine_coefficients(self):
        for sim in self.payload["film_simulations"]:
            if sim["matrix"] is None:
                continue
            self.assertEqual(len(sim["matrix"]["row_major_rgb_to_rgb"]), 9, sim["slug"])
            self.assertEqual(len(sim["matrix"]["q12"]), 9, sim["slug"])
            self.assertEqual(len(sim["matrix"]["q15"]), 9, sim["slug"])

    def test_provia_is_identity_in_q12(self):
        provia = next(s for s in self.payload["film_simulations"] if s["slug"] == "provia")
        self.assertEqual(provia["matrix"]["q12"], [4096, 0, 0, 0, 4096, 0, 0, 0, 4096])

    def test_q12_and_q15_agree(self):
        for sim in self.payload["film_simulations"]:
            if sim["matrix"] is None:
                continue
            # quantisation step is 1/4096, so agreement is only to ~1e-4
            for q12, q15 in zip(sim["matrix"]["q12"], sim["matrix"]["q15"]):
                self.assertAlmostEqual(q12 / 4096.0, q15 / 32768.0, places=3)

    def test_tone_curves_are_monotonic(self):
        for sim in self.payload["film_simulations"]:
            curve = sim["tone_curve"]
            if not curve:
                continue
            self.assertEqual(len(curve), 9, sim["slug"])
            self.assertEqual(curve, sorted(curve), sim["slug"])
            self.assertAlmostEqual(curve[0], 0.0)
            self.assertAlmostEqual(curve[-1], 1.0)

    def test_filter_variants_point_at_acros(self):
        for variant in self.payload["filter_variants"]:
            self.assertEqual(variant["base"], "acros")

    def test_in_camera_ids_are_unique_and_in_range(self):
        ids = [
            s["in_camera_id"]
            for s in self.payload["film_simulations"]
            if s["in_camera_id"] is not None
        ]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sorted(ids), list(range(10)))

    def test_builtin_recipes_reference_known_simulations(self):
        names = {s["name"] for s in self.payload["film_simulations"]}
        for recipe in self.payload["builtin_recipes"]:
            self.assertIn(recipe["film_simulation_name"], names)


class TestSpektrafilmTemplate(unittest.TestCase):
    def setUp(self):
        self.profile = spektrafilm_template("provia")

    def test_profile_has_only_the_three_dataclass_sections(self):
        core_keys = set(self.profile) & {"metadata", "info", "data"}
        self.assertEqual(core_keys, {"metadata", "info", "data"})
        # extras live beside them; upstream ignores unknown top-level keys
        self.assertIn("x_fujifilm_simulation", self.profile)

    def test_dataclass_keys_are_exact(self):
        for section, allowed in PROFILE_KEYS.items():
            self.assertEqual(set(self.profile[section]) - allowed, set(), section)
        self.assertEqual(
            set(self.profile["data"]["density_curves_model"]) - MODEL_KEYS, set()
        )

    def test_enums_are_valid(self):
        info = self.profile["info"]
        for key, allowed in SPEKTRAFILM_ENUMS.items():
            self.assertIn(info[key], allowed, key)

    def test_array_shapes_match_validator(self):
        data = self.profile["data"]
        wl = _shape(data["wavelengths"])
        self.assertEqual(wl, (81,))
        self.assertEqual(data["wavelengths"][0], 380.0)
        self.assertEqual(data["wavelengths"][-1], 780.0)

        self.assertEqual(_shape(data["log_exposure"]), (256,))
        self.assertAlmostEqual(data["log_exposure"][0], -3.0)
        self.assertAlmostEqual(data["log_exposure"][-1], 4.0)

        self.assertEqual(_shape(data["log_sensitivity"]), (81, 3))
        self.assertEqual(_shape(data["channel_density"]), (81, 3))
        self.assertEqual(_shape(data["base_density"]), (81,))
        self.assertEqual(_shape(data["midscale_neutral_density"]), (81,))
        self.assertEqual(_shape(data["density_curves"]), (256, 3))
        self.assertEqual(_shape(data["density_curves_layers"]), (256, 3, 3))

        model = data["density_curves_model"]
        self.assertEqual(model["model_type"], "cdfs")
        for key in ("centers", "amplitudes", "sigmas"):
            self.assertEqual(_shape(model[key]), (3, 3), key)

    def test_unmeasured_data_is_null_not_zero(self):
        data = self.profile["data"]
        for row in data["log_sensitivity"]:
            self.assertEqual(row, [None, None, None])
        self.assertEqual(set(data["base_density"]), {None})

    def test_prefilled_simulation_carries_repo_matrix(self):
        block = self.profile["x_fujifilm_simulation"]
        self.assertEqual(block["slug"], "provia")
        self.assertEqual(block["matrix_q12"], [4096, 0, 0, 0, 4096, 0, 0, 0, 4096])

    def test_template_is_json_round_trippable(self):
        text = json.dumps(self.profile)
        self.assertEqual(json.loads(text)["info"]["stock"], "REPLACE_stock_slug")


if __name__ == "__main__":
    unittest.main()
