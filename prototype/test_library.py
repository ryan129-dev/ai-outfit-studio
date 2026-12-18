"""Offline checks with synthetic photos and metadata in temporary directories."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if __package__:
    from . import library
else:
    import library


PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
OLD_ID = '2788f19a-9cb6-4d13-958e-f337e3cab439'


class LibraryTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / 'data'
        self.base = self.root / '衣见与穿搭'
        self.manifest = self.root / 'library.json'

    def photo(self, relative, raw=PNG):
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return path

    def catalog(self, items):
        self.manifest.write_text(json.dumps({'version': 1, 'items': items}, ensure_ascii=False),
                                 encoding='utf-8')

    def fake_trash(self, args, **kwargs):
        self.assertEqual(args[:2], ['/usr/bin/trash', '-s'])
        self.assertTrue(kwargs['check'])
        bundle = Path(args[2])
        self.assertEqual(bundle.parent, self.base.resolve())
        trash = self.root.parent / 'FakeTrash'
        trash.mkdir(exist_ok=True)
        bundle.rename(trash / bundle.name)

    @patch.object(library.sys, 'platform', 'darwin')
    def test_recoverable_photo_bundles_keep_historical_index_and_favorites(self):
        image = self.photo('历史成片/相册/a.png')
        note = image.with_suffix('.json')
        prompt = image.with_suffix('.txt')
        note.write_text('{"tags":["test"]}', encoding='utf-8')
        prompt.write_text('穿搭要求', encoding='utf-8')
        self.catalog({'历史成片/相册/a.png': {'id': OLD_ID}})
        library.set_favorite(self.root, OLD_ID, True)
        index = self.manifest.read_bytes()
        favorites = (self.root / 'library-favorites.json').read_bytes()
        with patch.object(library.subprocess, 'run', side_effect=self.fake_trash) as trash:
            result = library.delete_items(self.root, [OLD_ID, 'missing'])
        trash.assert_called_once()
        self.assertEqual(result['deleted'], [OLD_ID])
        self.assertEqual([row['id'] for row in result['failed']], ['missing'])
        self.assertEqual(library.list_items(self.root), [])
        self.assertEqual(index, self.manifest.read_bytes())
        self.assertEqual(favorites, (self.root / 'library-favorites.json').read_bytes())
        bundle, = (self.root.parent / 'FakeTrash').iterdir()
        for path in (image, note, prompt):
            self.assertFalse(path.exists())
            (bundle / path.relative_to(self.base)).rename(path)
        self.assertEqual(library.image_bytes(self.root, OLD_ID), (PNG, 'image/png'))
        self.assertTrue(library.list_items(self.root)[0]['favorite'])
        self.assertEqual(prompt.read_text(encoding='utf-8'), '穿搭要求')

    @patch.object(library.sys, 'platform', 'darwin')
    def test_trash_rolls_back_one_failure_and_keeps_shared_sidecars(self):
        skipped = self.photo('新成片/keep.png')
        kept_note = skipped.with_suffix('.json')
        kept_note.write_text('{}')
        self.photo('新成片/same.png')
        another = self.photo('新成片/same.jpg')
        shared = another.with_suffix('.json')
        shared.write_text('{}')
        self.photo('新成片/index.png')
        index = self.base / '新成片' / 'index.json'
        index.write_text('{}')
        self.catalog({f'新成片/{stem}.png': {'id': stem} for stem in ('keep', 'same', 'index')})

        def partial(args, **kwargs):
            if (Path(args[2]) / '新成片/keep.png').exists():
                raise OSError('system trash is unavailable')
            self.fake_trash(args, **kwargs)

        with patch.object(library.subprocess, 'run', side_effect=partial):
            result = library.delete_items(self.root, ['keep', 'same', 'index'])
        self.assertEqual(result['deleted'], ['same', 'index'])
        self.assertEqual([row['id'] for row in result['failed']], ['keep'])
        self.assertEqual(skipped.read_bytes(), PNG)
        self.assertEqual(kept_note.read_text(), '{}')
        self.assertEqual(shared.read_text(), '{}')
        self.assertEqual(index.read_text(), '{}')
        self.assertTrue(another.exists())
        self.assertEqual([p.name for p in self.base.iterdir()], ['新成片'])

    def test_local_trash_keeps_original_layout_metadata_and_separate_versions(self):
        for platform in ('linux', 'win32'):
            with (self.subTest(platform=platform),
                  patch.object(library.sys, 'platform', platform),
                  patch.object(library.subprocess, 'run') as command):
                image = self.photo('新成片/周末/外套.png')
                image.with_suffix('.json').write_text('{"title":"外套"}', encoding='utf-8')
                image.with_suffix('.txt').write_text(platform)
                row, = library.list_items(self.root)
                result = library.delete_items(self.root, [row['id']])
                self.assertEqual(result, {'deleted': [row['id']], 'failed': []})
                self.assertEqual(library.list_items(self.root), [])
                command.assert_not_called()
        bundles = list((self.root / 'library-trash').glob('衣见-*'))
        self.assertEqual(len(bundles), 2)
        recovered = [folder / '新成片/周末/外套.png' for folder in bundles]
        self.assertEqual({p.with_suffix('.txt').read_text() for p in recovered}, {'linux', 'win32'})
        for photo in recovered:
            self.assertEqual(photo.read_bytes(), PNG)
            self.assertEqual(json.loads(photo.with_suffix('.json').read_text('utf-8')), {'title': '外套'})
        self.assertEqual([p.name for p in self.base.iterdir()], ['新成片'])

    @patch.object(library.sys, 'platform', 'win32')
    def test_local_trash_without_directory_descriptors_rolls_back_if_blocked(self):
        photo = self.photo('历史成片/试穿.png')
        note = photo.with_suffix('.txt')
        note.write_text('details')
        key = library.list_items(self.root)[0]['id']
        blocker = self.root / 'library-trash'
        blocker.write_bytes(b'keep')
        with (patch.object(library.os, 'O_DIRECTORY', None, create=True),
              patch.object(library.os, 'O_NOFOLLOW', None, create=True),
              patch.object(library.subprocess, 'run') as command):
            result = library.delete_items(self.root, [key])
        command.assert_not_called()
        self.assertEqual(result['deleted'], [])
        self.assertIn('data/library-trash', result['failed'][0]['error'])
        self.assertEqual(photo.read_bytes(), PNG)
        self.assertEqual(note.read_text(), 'details')
        self.assertEqual(blocker.read_bytes(), b'keep')
        self.assertFalse(list(self.base.glob('衣见-*')))

    @patch.object(library.sys, 'platform', 'linux')
    @unittest.skipIf(os.name == 'nt', 'Creating Windows symlinks can require developer mode')
    def test_local_trash_rejects_redirect_and_rolls_back_photo(self):
        photo = self.photo('历史成片/原图.png')
        key = library.list_items(self.root)[0]['id']
        outside = self.root.parent / 'outside'
        outside.mkdir()
        (self.root / 'library-trash').symlink_to(outside, target_is_directory=True)
        result = library.delete_items(self.root, [key])
        self.assertEqual(result['deleted'], [])
        self.assertEqual(result['failed'][0]['id'], key)
        self.assertEqual(photo.read_bytes(), PNG)
        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipIf(os.name == 'nt', 'Creating Windows symlinks can require developer mode')
    def test_trash_rejects_symbolic_links_including_sidecars(self):
        external = self.photo('其他/other.png')
        original = self.photo('新成片/sidecar.png')
        original.with_suffix('.json').symlink_to(external)
        original.with_name('alias.png').symlink_to(external)
        self.catalog({f'新成片/{name}.png': {'id': name} for name in ['alias', 'sidecar']})
        with patch.object(library, '_trash') as trash:
            result = library.delete_items(self.root, ['alias', 'sidecar'])
        self.assertEqual(result['deleted'], [])
        self.assertEqual(len(result['failed']), 2)
        self.assertEqual(external.read_bytes(), PNG)
        self.assertEqual(original.read_bytes(), PNG)
        trash.assert_not_called()

    def test_trash_rejects_paths_duplicates_links_invalid_files_and_ambiguous_ids(self):
        self.photo('新成片/a.png')
        self.photo('新成片/b.png')
        self.photo('新成片/invalid.png', b'not an image')
        external = self.photo('其他/other.png')
        (self.base / '新成片' / 'hardlink.png').hardlink_to(external)
        self.catalog({f'新成片/{name}.png': {'id': 'collision' if name in ('a', 'b') else name}
                      for name in ['a', 'b', 'hardlink', 'invalid']})
        with patch.object(library, '_trash') as trash:
            for bad in ([], 'a', ['a', 'a'], ['../other'], ['a', ''], [1], [None], ['a'] * 1001):
                with self.assertRaises(ValueError):
                    library.delete_items(self.root, bad)
            result = library.delete_items(self.root, ['collision', 'hardlink', 'invalid'])
            self.assertEqual(result['deleted'], [])
            self.assertEqual(len(result['failed']), 3)
            self.assertEqual(external.read_bytes(), PNG)
            trash.assert_not_called()

    @patch.object(library.sys, 'platform', 'darwin')
    def test_trash_stage_failure_does_not_discard_original(self):
        photo = self.photo('夏日OOTD/x.png')
        note = photo.with_suffix('.json')
        note.write_text('{}')
        key = library.list_items(self.root)[0]['id']
        rename = os.rename

        def fail_note(name, *args, **kwargs):
            if Path(name).name == note.name:
                raise OSError('cannot move note')
            return rename(name, *args, **kwargs)

        with patch.object(library.os, 'rename', side_effect=fail_note), patch.object(library.subprocess, 'run') as trash:
            result = library.delete_items(self.root, [key])
            self.assertEqual(result['failed'][0]['id'], key)
            self.assertEqual(photo.read_bytes(), PNG)
            self.assertEqual(note.read_text(), '{}')
            trash.assert_not_called()
        with patch.object(library.subprocess, 'run'):  # A success exit code without a move is not deletion.
            result = library.delete_items(self.root, [key])
            self.assertEqual(result['deleted'], [])
            self.assertEqual(photo.read_bytes(), PNG)
            self.assertEqual(note.read_text(), '{}')

    def test_rollback_conflict_preserves_both_versions(self):
        photo = self.photo('新成片/x.png')
        note = photo.with_suffix('.json')
        note.write_text('{}')
        key = library.list_items(self.root)[0]['id']

        def conflict(bundle):
            photo.write_bytes(PNG + b'replacement')
            raise OSError('trash not available')

        with patch.object(library, '_trash', side_effect=conflict):
            result = library.delete_items(self.root, [key])
        self.assertEqual(result['deleted'], [])
        bundle, = self.base.glob('衣见-*')
        self.assertIn(bundle.name, result['failed'][0]['error'])
        self.assertEqual(photo.read_bytes(), PNG + b'replacement')
        self.assertEqual((bundle / '新成片/x.png').read_bytes(), PNG)
        self.assertEqual((bundle / '新成片/x.json').read_text(), '{}')

    @patch.object(library.sys, 'platform', 'win32')
    def test_windows_publishes_complete_pair_without_hard_links_and_preserves_collision(self):
        data = {'image': 'data:image/png;base64,' + base64.b64encode(PNG).decode()}
        target = self.base.resolve() / '新成片'
        rename = os.rename

        def windows_rename(source, destination):
            # Emulate Windows rename semantics on the Unix test host.
            if Path(destination).exists():
                raise FileExistsError
            rename(source, destination)

        with (patch.object(library.os, 'link', side_effect=AssertionError('unsupported volume')),
              patch.object(library.os, 'rename', side_effect=windows_rename),
              patch.object(library.secrets, 'token_hex', return_value='same'),
              patch.object(library.time, 'strftime', return_value='fixed')):
            first = library.save_generated_result(data, 'desktop-local', target, metadata={'style': '直闪摄影'})
            image = Path(first['savedTo'])
            note = image.with_suffix('.json')
            self.assertEqual(image.read_bytes(), PNG)
            self.assertEqual(json.loads(note.read_text('utf-8'))['style'], '直闪摄影')
            note.unlink()
            second = library.save_generated_result(data, 'desktop-local', target, metadata={'style': '干净影棚'})
            self.assertIn('saveError', second)
            self.assertEqual(image.read_bytes(), PNG)
            self.assertEqual(list(target.iterdir()), [image])

    def test_empty_is_read_only(self):
        self.assertEqual(library.list_items(self.root), [])
        with self.assertRaises(FileNotFoundError):
            library.image_bytes(self.root, OLD_ID)
        self.assertFalse(self.root.exists())

    def test_history_and_new_photos_by_modification_time(self):
        old = self.photo('历史成片/old.PNG')
        os.utime(old, (10, 10))
        self.catalog({'历史成片/old.PNG': {
            'id': OLD_ID, 'title': '街拍', 'tags': ['春日'], 'prompt': '原文\n保留', 'favorite': True}})
        relative = '新成片/周末/露台.jpg'
        new = self.photo(relative, b'\xff\xd8test')
        new.with_suffix('.json').write_text(
            '{"title":"露台一角","prompt":"短袖","tags":["夏日", 1],"id":"ignored"}', encoding='utf-8')
        new_id = hashlib.sha256(relative.encode('utf-8')).hexdigest()
        self.assertEqual(library.list_items(self.root), [
            {'id': new_id, 'title': '露台一角', 'group': '新成片', 'tags': ['夏日'],
             'ext': 'jpeg', 'url': '/api/library/image/' + new_id, 'prompt': '短袖', 'favorite': False},
            {'id': OLD_ID, 'title': '街拍', 'group': '历史成片', 'tags': ['春日'],
             'ext': 'png', 'url': '/api/library/image/' + OLD_ID, 'prompt': '原文\n保留', 'favorite': True},
        ])
        self.assertEqual(library.image_bytes(self.root, new_id), (new.read_bytes(), 'image/jpeg'))
        self.assertEqual(library.image_bytes(self.root, OLD_ID), (PNG, 'image/png'))

    def test_scope_and_untrusted_manifest(self):
        for name in ('其他/不收录.png', '历史成片/.hidden.png', '夏日OOTD/.dir/pic.png',
                     '新成片/not.txt', '新成片/x.svg', 'pic.png'):
            self.photo(name)
        self.photo('新成片/伪装.png', b'not a photo')
        self.photo('夏日OOTD/夏天.webp', b'RIFF0000WEBP')
        self.photo('穿搭图册/衣服.png').with_suffix('.json').write_text('{', encoding='utf-8')
        self.catalog({'../x.png': {'id': OLD_ID}, '其他/不收录.png': {'id': 'forbidden'}})
        rows = library.list_items(self.root)
        self.assertEqual({row['title'] for row in rows}, {'衣服', '夏天'})
        for key in (OLD_ID, 'forbidden'):
            with self.assertRaises(FileNotFoundError):
                library.image_bytes(self.root, key)
        for key in ('', '..', '../x', '/x', 'x/y', 'x\\y', '%2F', None, 0):
            with self.assertRaises(ValueError):
                library.image_bytes(self.root, key)

    @unittest.skipIf(os.name == 'nt', 'Creating Windows symlinks can require developer mode')
    def test_no_symlinks_or_escape_even_after_listing(self):
        photo = self.photo('新成片/照片.png')
        hidden = self.photo('私人/不收录.png')
        (self.base / '历史成片').symlink_to(hidden.parent)
        photo.with_name('链接.png').symlink_to(hidden)
        photo.with_name('链接目录').symlink_to(hidden.parent)
        outside = self.root.parent / 'outside.json'
        outside.write_text('{"prompt":"unrelated"}', encoding='utf-8')
        photo.with_suffix('.json').symlink_to(outside)
        self.manifest.symlink_to(outside)
        (self.root / 'library-favorites.json').symlink_to(outside)
        row, = library.list_items(self.root)
        self.assertEqual(row['prompt'], '')
        with self.assertRaises(ValueError):
            library.set_favorite(self.root, row['id'], True)
        self.assertEqual(outside.read_text(encoding='utf-8'), '{"prompt":"unrelated"}')
        photo.unlink()
        photo.symlink_to(hidden)
        self.assertEqual(library.list_items(self.root), [])
        with self.assertRaises(FileNotFoundError):
            library.image_bytes(self.root, row['id'], thumb=True)
        self.base.rename(self.root / 'old')
        self.base.symlink_to(self.root / 'old')
        self.assertEqual(library.list_items(self.root), [])

    def test_favorites_are_separate_atomic_overrides(self):
        self.photo('历史成片/原图.png')
        self.catalog({'历史成片/原图.png': {'id': OLD_ID, 'favorite': True}})
        original = self.manifest.read_bytes()
        self.assertEqual(library.set_favorite(self.root, OLD_ID, False),
                         {'id': OLD_ID, 'favorite': False})
        self.assertFalse(library.list_items(self.root)[0]['favorite'])
        before = set(self.root.iterdir())
        with patch.object(library.os, 'replace', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                library.set_favorite(self.root, OLD_ID, True)
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertFalse(library.list_items(self.root)[0]['favorite'])
        self.assertEqual(self.manifest.read_bytes(), original)
        with self.assertRaises(ValueError):
            library.set_favorite(self.root, OLD_ID, 'false')
        with self.assertRaises(FileNotFoundError):
            library.set_favorite(self.root, 'missing', True)

    def test_concurrent_favorites_are_not_lost(self):
        for i in range(16):
            self.photo(f'新成片/{i}.png')
        ids = [row['id'] for row in library.list_items(self.root)]
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda key: library.set_favorite(self.root, key, True), ids))
        self.assertEqual(len(ids), 16)
        self.assertTrue(all(row['favorite'] for row in library.list_items(self.root)))

    def test_thumbnail_never_changes_original(self):
        photo = self.photo('穿搭图册/pic.png')
        key = library.list_items(self.root)[0]['id']
        raw, mime = library.image_bytes(self.root, key, thumb=True)
        if mime == 'image/jpeg':
            self.assertTrue(raw.startswith(b'\xff\xd8'))
        else:
            self.assertEqual((raw, mime), (PNG, 'image/png'))
        self.assertEqual(photo.read_bytes(), PNG)
        self.assertEqual(list(photo.parent.iterdir()), [photo])
        photo.unlink()
        with self.assertRaises(FileNotFoundError):
            library.image_bytes(self.root, key, thumb=True)

    def test_thumbnail_without_helpers_uses_original(self):
        self.photo('新成片/pic.png')
        key = library.list_items(self.root)[0]['id']
        with patch.dict('sys.modules', {'PIL': None}), patch.object(library.sys, 'platform', 'linux'):
            self.assertEqual(library.image_bytes(self.root, key, thumb=True), (PNG, 'image/png'))


if __name__ == '__main__':
    unittest.main()
