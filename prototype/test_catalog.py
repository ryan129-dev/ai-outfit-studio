from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import catalog
    from ._catalog_fixtures import PNG, URI, install_kit, isolate_catalog
else:
    import catalog
    from _catalog_fixtures import PNG, URI, install_kit, isolate_catalog


class CatalogTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "data"
        self.kit = isolate_catalog(self, catalog, self.root)
        self.garment = dict(kind="garment", name="试验款", text="白色短外套", image=URI)

    def test_ready_without_data_or_profile(self):
        self.assertEqual(catalog.list_items(self.root), {"items": [], "people": []})
        with self.assertRaises(FileNotFoundError):
            catalog.image(self.root, "starter-model-1")
        self.assertFalse(self.root.exists())
        self.assertFalse(self.kit.exists())

    def test_optional_kit_has_images_and_text_models_without_writing_a_profile(self):
        install_kit(self.kit)
        rows = catalog.list_items(self.root)
        self.assertEqual([len(rows[k]) for k in ["items", "people"]], [2, 1])
        seen = set()
        for key, values in rows.items():
            for item in values:
                self.assertEqual(item['textOnly'], key == "people")
                self.assertTrue(item['text'])
                self.assertTrue(item['starter'])
                self.assertEqual(item['src'], '/api/catalog/image/' + item['id'])
                self.assertNotIn(item['id'], seen)
                seen.add(item['id'])
                raw, mime = catalog.image(self.root, item['id'])
                self.assertEqual("image/png", mime)
                self.assertEqual(raw, PNG)
        self.assertFalse(self.root.exists())

    def test_partial_or_damaged_kit_does_not_hide_local_uploads(self):
        row = catalog.upload(self.root, self.garment)
        install_kit(self.kit)
        (self.kit / 'starter-coat.png').unlink()
        self.assertEqual([item['id'] for item in catalog.list_items(self.root)['items']],
                         [row['id'], 'starter-shirt'])
        with self.assertRaises(FileNotFoundError):
            catalog.image(self.root, 'starter-coat')
        (self.kit / 'catalog.json').write_text('{', encoding='utf-8')
        self.assertEqual(catalog.list_items(self.root), {'items': [row], 'people': []})
        self.assertEqual(catalog.image(self.root, row['id']), (PNG, 'image/png'))

    def test_edit_favorite_and_hide_kit_only_in_this_profile(self):
        install_kit(self.kit)
        name = catalog.list_items(self.root)['items'][0]['name']
        saved = catalog.update(self.root, dict(id="starter-coat", text="新描述", favorite=True))
        self.assertEqual(saved['name'], name)
        self.assertEqual(saved['text'], "新描述")
        self.assertTrue(catalog.list_items(self.root)['items'][0]['favorite'])
        self.assertEqual(catalog.image(self.root, "starter-coat")[0], PNG)
        self.assertEqual(len(catalog.list_items(self.root)['items']), 2)
        catalog.remove(self.root, "starter-coat")
        self.assertEqual(len(catalog.list_items(self.root)['items']), 1)
        with self.assertRaises(FileNotFoundError):
            catalog.image(self.root, "starter-coat")
        other = catalog.list_items(self.root.parent / "other")
        self.assertFalse(other['items'][0]['favorite'])
        self.assertEqual(len(other['items']), 2)
        self.assertNotEqual(other['items'][0]['text'], "新描述")

    def test_import_update_and_soft_delete(self):
        row = catalog.upload(self.root, self.garment)
        key = row['id']
        self.assertFalse(row['starter'])
        self.assertEqual(row, catalog.list_items(self.root)['items'][0])
        self.assertEqual(catalog.image(self.root, key)[0], PNG)
        new = catalog.update(self.root, dict(id=key, name="套装", tones=["#ffffff"], favorite=True))
        self.assertTrue(new["favorite"])
        self.assertEqual(new['text'], row['text'])
        self.assertEqual(new, catalog.list_items(self.root)['items'][0])
        self.assertTrue(catalog.remove(self.root, key)["removed"])
        trash = next((self.root / "catalog-trash").iterdir())
        self.assertTrue((trash / 'item.json').is_file())
        self.assertEqual((trash / "image.png").read_bytes(), PNG)
        with self.assertRaises(FileNotFoundError):
            catalog.update(self.root, dict(id=key, name="撤销"))

    def test_text_only_and_photo_models(self):
        for text in (None, "", "   "):
            with self.assertRaises(ValueError):
                catalog.upload(self.root, dict(kind="model", name="头像", text=text))
        first = catalog.upload(self.root, dict(kind="model", name="角色", text="一位 25 岁的成年模特。"))
        second = catalog.upload(self.root, dict(self.garment, kind="model", name="人像"))
        self.assertTrue(first["textOnly"])
        self.assertEqual(first["src"], "")
        with self.assertRaises(FileNotFoundError):
            catalog.image(self.root, first["id"])
        self.assertFalse(second["textOnly"])
        with self.assertRaises(ValueError):
            catalog.update(self.root, dict(id=first["id"], text=""))
        items = catalog.list_items(self.root)["people"]
        self.assertIn(first, items)
        self.assertIn(second, items)
        self.assertEqual(catalog.image(self.root, second["id"])[0], PNG)

    def test_invalid_input_does_not_create_a_row(self):
        for values in ({"kind": "unknown"}, {"id": "x"}, {"name": " "}, {"image": ""},
                       {"image": "data:image/png;base64,AAAA"}, {"image": "not-a-url"},
                       {"image": self.garment["image"].replace("image/png", "image/jpeg")},
                       {"src": "not-local"}, {"tones": ["invalid"]}, {"favorite": "true"},
                       {"group": "x" * 1000}, {"name": ["abc"]}):
            with self.subTest(keys=values.keys()), self.assertRaises(ValueError):
                catalog.upload(self.root, dict(self.garment, **values))
        self.assertFalse(self.root.exists())
        with patch.object(catalog, "_LIMIT", len(PNG) - 1):
            with self.assertRaises(ValueError):
                catalog.upload(self.root, self.garment)
        with self.assertRaises(ValueError):
            catalog.update(self.root, dict(id="starter-model-1", kind="garment"))

    def test_rejects_paths_and_links(self):
        for key in ("..", "../hidden", "a/b", None, "x" * 110):
            with self.assertRaises(ValueError):
                catalog.image(self.root, key)
            with self.assertRaises(ValueError):
                catalog.remove(self.root, key)
        row = catalog.upload(self.root, self.garment)
        base = self.root / "catalog"
        target = base / row["id"] / "image.png"
        other = self.root / "different.png"
        target.rename(other)
        try:
            target.symlink_to(other)
        except OSError:
            self.skipTest("This account cannot create symlinks")
        with self.assertRaises(OSError):
            catalog.image(self.root, row["id"])
        self.assertNotIn(row, catalog.list_items(self.root)["items"])
        shadow = self.root.parent / "symlink"
        shadow.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError):
            catalog.upload(shadow, self.garment)

    def test_ends_with_one_file_after_concurrent_edits(self):
        row = catalog.upload(self.root, self.garment)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda p: catalog.update(self.root, p), [
                dict(id=row["id"], name="新名称"), dict(id=row["id"], favorite=True)
            ]))
        updated = catalog.list_items(self.root)["items"][0]
        self.assertEqual(updated["name"], "新名称")
        self.assertTrue(updated["favorite"])
        self.assertEqual(len(list((self.root / "catalog" / row["id"]).iterdir())), 2)

    def test_incomplete_rows_and_unsafe_edits_do_not_affect_other_rows(self):
        row = catalog.upload(self.root, self.garment)
        broken = self.root / "catalog" / "unfinished"
        broken.mkdir()
        (broken / "item.json").write_text("{", encoding="utf8")
        with patch.object(catalog.os, "replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                catalog.update(self.root, dict(id=row["id"], name="新名称"))
            with self.assertRaises(OSError):
                catalog.upload(self.root, self.garment)
        rows = catalog.list_items(self.root)["items"]
        self.assertEqual(rows, [row])
        self.assertEqual(len(list(broken.parent.iterdir())), 2)

    def test_invalid_type_cannot_pass_avatar_as_a_reference(self):
        install_kit(self.kit)
        with self.assertRaises(ValueError):
            catalog.upload(self.root, dict(self.garment, kind="model", textOnly=True))
        with self.assertRaises(ValueError):
            catalog.update(self.root, dict(id="starter-model-1", textOnly=False))
        starter = catalog.list_items(self.root)["people"][0]
        self.assertTrue(starter["textOnly"])

    def test_sample_links_do_not_point_outside_library(self):
        row = catalog.upload(self.root, self.garment)
        path = self.root / "catalog" / row["id"] / "item.json"
        meta = json.loads(path.read_text(encoding="utf-8"))
        valid = dict(modelId="alpha", url="/api/library/image/a", title="示例",
                     params=["站立", "树下", "复古", "全身"])
        meta["samples"] = [valid, dict(valid, url="/api/library/image/../../etc"), dict(valid, url="//foo")]
        path.write_text(json.dumps(meta), encoding="utf8")
        updated = catalog.update(self.root, dict(id=row["id"], favorite=True))
        self.assertEqual(updated["samples"], [valid])


if __name__ == '__main__':
    unittest.main()
