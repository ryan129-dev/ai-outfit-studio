"""Output-only auto-save regression checks; no model calls or user-folder writes."""
import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import library

PNG = b'\x89PNG\r\n\x1a\n' + b'fixture-payload'
RESULT = {'image': 'data:image/png;base64,' + base64.b64encode(PNG).decode()}


class SaveOutputTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name).resolve() / 'outputs'

    def test_mobile_never_writes_on_host(self):
        self.assertEqual(library.save_generated_result(RESULT, 'mobile', self.out), RESULT)
        self.assertFalse(self.out.exists())

    def test_concurrent_outputs_are_exact_unique_and_contained(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: library.save_generated_result(
                RESULT, 'desktop-local', self.out, '../../试穿'), range(2)))
        paths = [Path(r['savedTo']) for r in results]
        self.assertNotEqual(*paths)
        for path in paths:
            self.assertEqual(path.parent, self.out)
            self.assertEqual(path.read_bytes(), PNG)
        self.assertEqual(len(list(self.out.iterdir())), 2)

    def test_collision_does_not_overwrite_or_remove_existing_file(self):
        with patch.object(library.secrets, 'token_hex', return_value='same'), patch.object(library.time, 'strftime', return_value='fixed'):
            first = library.save_generated_result(RESULT, 'desktop-local', self.out)
            second = library.save_generated_result(RESULT, 'desktop-local', self.out)
            self.assertIn('saveError', second)
            self.assertEqual(Path(first['savedTo']).read_bytes(), PNG)
            self.assertEqual(second['image'], RESULT['image'])

    def test_write_failure_preserves_generated_image(self):
        self.out.write_text('existing')
        output = library.save_generated_result(RESULT, 'desktop-local', self.out)
        self.assertIn('saveError', output)
        self.assertEqual(output['image'], RESULT['image'])
        self.assertEqual(self.out.read_text(), 'existing')

    def test_invalid_output_is_not_saved(self):
        output = library.save_generated_result({'image': 'data:image/png;base64,YmFk'}, 'desktop-local', self.out)
        self.assertIn('saveError', output)
        self.assertFalse(self.out.exists())
