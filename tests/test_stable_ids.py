"""A published id must not disappear: users' data points at it, and apps download catalogs at runtime."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from catalog import build
from catalog.build import BuildError, publish
from tests.fixtures import CAT, FAM, RECIPE, STYLE_B, minimal_catalog

T0 = datetime(2026, 9, 23, 10, 0, 0, tzinfo=timezone.utc)
OTHER_RECIPE = "66666666-6666-5666-8666-666666666666"
NEW_ID = "77777777-7777-5777-8777-777777777777"


def encode(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def two_recipes():
    taxonomy, recipes = minimal_catalog()
    second = json.loads(json.dumps(recipes[0]))
    second.update(id=OTHER_RECIPE, name="Old Fashioned")
    return taxonomy, recipes + [second]


class StableIdTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.site = Path(self._tmp.name) / "site" / "v1"
        self.hours = 0

    def tearDown(self):
        self._tmp.cleanup()

    def release(self, taxonomy, recipes, retired=None):
        self.hours += 1
        return publish(encode(taxonomy), encode(recipes), self.site, T0 + timedelta(hours=self.hours), retired)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in sorted(self.site.iterdir())}

    def assert_refused(self, taxonomy, recipes, *mentions, retired=None):
        before = self.snapshot()
        with self.assertRaises(BuildError) as raised:
            self.release(taxonomy, recipes, retired)
        for text in mentions:
            self.assertIn(text, str(raised.exception))
        self.assertEqual(self.snapshot(), before, "a refused build must leave site/ as it was")

    def test_a_recipe_id_that_disappears_is_refused(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        self.assert_refused(taxonomy, recipes[:1], OTHER_RECIPE, "Old Fashioned", "retired.json")

    def test_a_rename_that_changes_the_id_is_refused(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        recipes[1].update(id=NEW_ID, name="Rye Old Fashioned")
        self.assert_refused(taxonomy, recipes, OTHER_RECIPE, "KEPT_IDS")

    def test_a_rename_that_keeps_the_id_is_published(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        recipes[1]["name"] = "Rye Old Fashioned"
        self.assertTrue(self.release(taxonomy, recipes))

    def test_a_retired_id_may_go(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        self.assertTrue(self.release(taxonomy, recipes[:1], {OTHER_RECIPE: "duplicate of another recipe"}))

    def test_a_style_id_that_disappears_is_refused(self):
        taxonomy, recipes = minimal_catalog()
        self.release(taxonomy, recipes)
        del taxonomy[0]["families"][0]["styles"][1]
        self.assert_refused(taxonomy, recipes, STYLE_B, "Old Tom Gin")

    def test_family_and_category_ids_are_held_too(self):
        # The app's cabinet stores them beside the style id.
        for level, old in (("family", FAM), ("category", CAT)):
            with self.subTest(level):
                taxonomy, recipes = minimal_catalog()
                self.site = Path(self._tmp.name) / level / "v1"
                self.release(taxonomy, recipes)
                category = taxonomy[0]
                family = category["families"][0]
                if level == "family":
                    family["id"] = NEW_ID
                else:
                    category["id"] = family["categoryId"] = NEW_ID
                for style in family["styles"]:
                    style["familyId"], style["categoryId"] = family["id"], category["id"]
                self.assert_refused(taxonomy, recipes, old)

    def test_an_id_only_an_older_retained_version_has_is_still_held(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        reason = {OTHER_RECIPE: "dropped"}
        self.release(taxonomy, recipes[:1], reason)
        recipes[0]["name"] = "Gin Rickey II"
        self.assert_refused(taxonomy, recipes[:1], OTHER_RECIPE)

    def test_a_retired_id_that_is_still_shipped_is_refused_even_with_nothing_to_publish(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        self.assert_refused(taxonomy, recipes, OTHER_RECIPE, "still", retired={OTHER_RECIPE: "gone"})

    def test_a_published_file_that_cannot_be_read_stops_the_build(self):
        taxonomy, recipes = two_recipes()
        self.release(taxonomy, recipes)
        published = next(self.site.glob("recipes.*.json"))
        for damage in (lambda: published.write_bytes(b"<html>"), published.unlink):
            damage()
            self.assert_refused(taxonomy, recipes, "cannot check ids")

    def test_an_interrupted_publish_leaves_every_listed_file_in_place(self):
        taxonomy, recipes = minimal_catalog()
        for i in range(3):
            recipes[0]["name"] = f"Gin Rickey {i}"
            self.release(taxonomy, recipes)
        recipes[0]["name"] = "Gin Rickey 3"
        with mock.patch.object(build, "_write_json", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.release(taxonomy, recipes)
        for entry in json.loads((self.site / "history.json").read_text(encoding="utf-8")):
            for kind in ("taxonomy", "recipes"):
                self.assertTrue((self.site / entry[kind]["path"]).exists(), entry[kind]["path"])
        self.assertTrue(self.release(taxonomy, recipes), "the next run finishes the job")


class RetiredFileTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "retired.json"
            path.write_text(text, encoding="utf-8")
            return build.load_retired(path)

    def test_reads_ids_and_reasons(self):
        self.assertEqual(self.load(json.dumps([{"id": RECIPE, "reason": "why"}])), {RECIPE: "why"})

    def test_no_file_retires_nothing(self):
        self.assertEqual(build.load_retired(Path("does/not/exist.json")), {})

    def test_bad_entries_stop_the_build(self):
        for name, text in {
            "not json": "[",
            "not a list": "{}",
            "not an object": json.dumps([RECIPE]),
            "not an id": json.dumps([{"id": "Gin Rickey", "reason": "why"}]),
            "no reason": json.dumps([{"id": RECIPE}]),
            "blank reason": json.dumps([{"id": RECIPE, "reason": " "}]),
            "listed twice": json.dumps([{"id": RECIPE, "reason": "a"}, {"id": RECIPE, "reason": "b"}]),
        }.items():
            with self.subTest(name), self.assertRaises(BuildError):
                self.load(text)

    def test_the_command_reads_the_repo_s_retired_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "retired.json"
            broken.write_text("[", encoding="utf-8")
            with mock.patch.object(build, "RETIRED_FILE", broken):
                self.assertEqual(build.main(["--check"]), 1)


if __name__ == "__main__":
    unittest.main()
