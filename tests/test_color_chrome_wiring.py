"""Colour Chrome / Chrome FX Blue / grain / clarity travel recipe -> pipeline.

These tests pin the four links that used to drop the settings on the floor:

1. ``PipelineRunner(recipe=...)`` reads the look settings off the recipe.
2. ``Recipe`` stores them in both the binary and the text serialisation.
3. ``core.fp1`` emits and re-parses the modern tags.
4. ``render_file`` (and therefore ``fujitool render``) changes pixels.
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.fp1 import FP1Converter
from core.pipeline_runner import PipelineRunner
from core.recipe import Recipe, RecipeSerializer

# Saturated warm red: inside Colour Chrome's warm-hue window (hue 0), and well
# above the saturation threshold, so the processor darkens it measurably.
RED = bytes([220, 40, 40])
BLUE = bytes([40, 80, 220])


def flat(pixel, w=2, h=2):
    return pixel * (w * h)


class TestRecipeToRunner(unittest.TestCase):
    def test_recipe_supplies_chrome_level(self):
        runner = PipelineRunner(flat(RED), width=2, height=2,
                                recipe=Recipe(name="r", color_chrome_effect=2))
        self.assertEqual(runner.chrome_level, "STRONG")

    def test_recipe_supplies_all_look_settings(self):
        runner = PipelineRunner(
            flat(RED), width=2, height=2,
            recipe=Recipe(name="r", color_chrome_effect=1,
                          color_chrome_fx_blue=2, grain_effect=1, clarity=3),
        )
        self.assertEqual(runner.chrome_level, "WEAK")
        self.assertEqual(runner.chrome_blue_level, "STRONG")
        self.assertEqual(runner.grain, "WEAK")
        self.assertEqual(runner.clarity, 3)

    def test_explicit_kwargs_beat_recipe(self):
        runner = PipelineRunner(flat(RED), width=2, height=2,
                                recipe=Recipe(name="r", color_chrome_effect=2),
                                chrome_level="OFF")
        self.assertEqual(runner.chrome_level, "OFF")

    def test_recipe_without_settings_is_still_off(self):
        runner = PipelineRunner(flat(RED), width=2, height=2,
                                recipe=Recipe(name="r"))
        self.assertEqual(runner.chrome_level, "OFF")
        self.assertEqual(int(runner.clarity), 0)

    def test_chrome_changes_pixels(self):
        off = PipelineRunner(flat(RED), width=2, height=2,
                             recipe=Recipe(name="r")).run()
        strong = PipelineRunner(flat(RED), width=2, height=2,
                                recipe=Recipe(name="r", color_chrome_effect=2)).run()
        self.assertEqual(off[:3], RED)
        self.assertLess(strong[0], off[0] - 20)
        self.assertEqual(strong[1], off[1])  # only the red channel is pulled down

    def test_chrome_blue_changes_pixels(self):
        off = PipelineRunner(flat(BLUE), width=2, height=2,
                             recipe=Recipe(name="r")).run()
        strong = PipelineRunner(flat(BLUE), width=2, height=2,
                                recipe=Recipe(name="r", color_chrome_fx_blue=2)).run()
        self.assertLess(strong[2], off[2])
        self.assertLess(strong[0], off[0])


class TestRecipeSerialisation(unittest.TestCase):
    def test_binary_round_trip(self):
        rec = Recipe(name="RT", color_chrome_effect=2, color_chrome_fx_blue=1,
                     grain_effect=2, clarity=-3)
        blob = RecipeSerializer.to_bytes(rec)
        self.assertEqual(len(blob), 128)
        self.assertEqual(blob[19], 2)
        self.assertEqual(blob[52], 2)
        self.assertEqual(blob[53], 1)
        self.assertEqual(blob[54], 0xFD)  # int8 -3
        back = RecipeSerializer.from_bytes(blob)
        self.assertEqual(
            (back.grain_effect, back.color_chrome_effect,
             back.color_chrome_fx_blue, back.clarity),
            (2, 2, 1, -3),
        )
        self.assertEqual(back.name, "RT")

    def test_text_round_trip(self):
        rec = Recipe(name="RT", color_chrome_effect=1, color_chrome_fx_blue=2,
                     grain_effect=1, clarity=4)
        text = RecipeSerializer.to_text(rec)
        for line in ("color_chrome_effect = 1", "color_chrome_fx_blue = 2",
                     "grain_effect = 1", "clarity = 4"):
            self.assertIn(line, text)
        back = RecipeSerializer.from_text(text)
        self.assertEqual(
            (back.grain_effect, back.color_chrome_effect,
             back.color_chrome_fx_blue, back.clarity),
            (1, 1, 2, 4),
        )

    def test_text_accepts_aliases(self):
        text = "[Recipe]\nname = A\ngrain = 2\nchrome = 1\nchrome_blue = 1\n"
        back = RecipeSerializer.from_text(text)
        self.assertEqual((back.grain_effect, back.color_chrome_effect,
                          back.color_chrome_fx_blue), (2, 1, 1))

    def test_out_of_range_rejected(self):
        for kwargs in ({"color_chrome_effect": 9}, {"color_chrome_fx_blue": -1},
                       {"grain_effect": 3}, {"clarity": 6}, {"clarity": -6}):
            with self.assertRaises(ValueError):
                Recipe(name="A", **kwargs)


class TestFP1Tags(unittest.TestCase):
    def test_emit(self):
        rec = Recipe(name="FP1", film_simulation="Classic Chrome",
                     grain_effect=2, color_chrome_effect=1,
                     color_chrome_fx_blue=1, clarity=-2)
        xml = FP1Converter.from_recipe(rec)
        self.assertIn("<GrainEffect>Strong</GrainEffect>", xml)
        self.assertIn("<ColorChromeEffect>Weak</ColorChromeEffect>", xml)
        self.assertIn("<ColorChromeFXBlue>Weak</ColorChromeFXBlue>", xml)
        self.assertIn("<Clarity>-2</Clarity>", xml)

    def test_round_trip(self):
        rec = Recipe(name="FP1", film_simulation="Classic Chrome",
                     grain_effect=2, color_chrome_effect=1,
                     color_chrome_fx_blue=2, clarity=3)
        back = FP1Converter.to_recipe(FP1Converter.from_recipe(rec))
        self.assertEqual(
            (back.grain_effect, back.color_chrome_effect,
             back.color_chrome_fx_blue, back.clarity),
            (2, 1, 2, 3),
        )

    def test_numeric_values_parse(self):
        xml = ("<Profile><FilmSimulation>Provia</FilmSimulation>"
               "<ColorChromeEffect>2</ColorChromeEffect>"
               "<Clarity>4</Clarity></Profile>")
        back = FP1Converter.to_recipe(xml)
        self.assertEqual(back.color_chrome_effect, 2)
        self.assertEqual(back.clarity, 4)

    def test_out_of_range_tags_ignored(self):
        xml = ("<Profile><FilmSimulation>Provia</FilmSimulation>"
               "<ColorChromeEffect>7</ColorChromeEffect>"
               "<Clarity>42</Clarity></Profile>")
        back = FP1Converter.to_recipe(xml)
        self.assertEqual(back.color_chrome_effect, 0)
        self.assertEqual(back.clarity, 0)


class TestRenderFileEndToEnd(unittest.TestCase):
    def _render(self, recipe, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.ppm"
            dst = Path(tmp) / "out.ppm"
            PipelineRunner.write_ppm(src, 2, 2, flat(RED))
            out = PipelineRunner.render_file(src, dst, recipe=recipe, **kwargs)
            self.assertEqual(dst.read_bytes(), b"P6\n2 2\n255\n" + out)
            return out[:3]

    def test_recipe_color_chrome_reaches_output(self):
        plain = self._render(Recipe(name="A", film_simulation="Provia"))
        chromed = self._render(Recipe(name="A", film_simulation="Provia",
                                      color_chrome_effect=2))
        self.assertEqual(plain, RED)
        self.assertEqual(chromed[0], 170)  # matches ColorChromeProcessor STRONG

    def test_cli_style_kwarg_override(self):
        out = self._render(Recipe(name="A"), chrome_level="STRONG")
        self.assertEqual(out[0], 170)


if __name__ == "__main__":
    unittest.main()
