"""Verify photography presets at the standalone studio's image generation boundary."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
import uuid

if __package__:
    from . import jobs
    from ._catalog_fixtures import URI, isolate_catalog
else:
    import jobs
    from _catalog_fixtures import URI, isolate_catalog


STYLES = json.loads(Path(__file__).with_name('photography_styles.json').read_text('utf-8'))


class PhotographyStylesTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve() / 'data'
        isolate_catalog(self, jobs.catalog, root)
        self.garment = jobs.catalog.upload(root, dict(kind='garment', name='测试服装', image=URI))
        self.person = jobs.catalog.upload(root, dict(kind='model', name='测试模特', image=URI))
        account = patch.object(jobs.provider, 'status', return_value={'installed': True, 'connected': True})
        renderer = patch.object(jobs.provider, 'render', return_value={'model': 'fixture-image', 'image': URI})
        self.account, self.render = account.start(), renderer.start()
        self.addCleanup(account.stop)
        self.addCleanup(renderer.stop)
        self.queue = jobs.Queue(root)
        self.addCleanup(self.queue._pool.shutdown, wait=True)
        self.addCleanup(self.queue.close)

    def submit(self, style, frame='全身', **fields):
        return self.queue.submit(dict({
            'requestId': str(uuid.uuid4()), 'garmentId': self.garment['id'], 'personId': self.person['id'],
            'params': ['坐在椅子上', '咖啡馆门外', style, frame], 'extra': '抬手整理衣领',
        }, **fields))

    def prompt(self, *args, **kwargs):
        self.render.reset_mock()
        job = self.submit(*args, **kwargs)
        end = time.monotonic() + 5
        while job['status'] in ('queued', 'running') and time.monotonic() < end:
            time.sleep(.01)
            job = self.queue.get(job['id'])
        self.assertEqual(job['status'], 'succeeded')
        self.render.assert_called_once()
        prompt, refs = self.render.call_args.args
        self.assertEqual(len(refs), 2)
        self.assertEqual(refs[1], URI)
        self.assertNotIn('图片3', prompt)
        return prompt

    def test_each_style_reaches_provider_with_detail_and_user_choices(self):
        self.assertEqual(jobs.styles(), list(STYLES))
        for name, sections in STYLES.items():
            with self.subTest(style=name):
                prompt = self.prompt(name)
                for key, text in sections.items():
                    self.assertIn(f'【{key}】{text}', prompt)
                for text in ('图片2仅用于人物身份', '坐在椅子上', '咖啡馆门外', '抬手整理衣领',
                             '9:16', '头顶与鞋底都完整入镜', '构图优先于摄影风格建议'):
                    self.assertIn(text, prompt)
                for other, other_sections in STYLES.items():
                    if other != name:
                        self.assertNotIn(other_sections['光线'], prompt)

    def test_tighter_framing_skips_full_length_shot_and_location_instructions(self):
        for name, sections in STYLES.items():
            with self.subTest(style=name):
                prompt = self.prompt(name, '半身')
                self.assertIn('构图：半身', prompt)
                self.assertNotIn('头顶与鞋底都完整入镜', prompt)
                for key in ('光线', '质感', '避免'):
                    self.assertIn(sections[key], prompt)
                for key in ('镜头', '环境'):
                    self.assertNotIn(sections[key], prompt)

    def test_style_aliases_select_their_own_presets(self):
        for alias, name in [('自然随拍', '自然手机感'), ('柔光写真', '干净影棚'), ('时装画报', '时尚杂志')]:
            with self.subTest(alias=alias):
                prompt = self.prompt(alias)
                self.assertIn('摄影风格：' + alias, prompt)
                for text in STYLES[name].values():
                    self.assertIn(text, prompt)

    def test_custom_style_does_not_inherit_a_preset(self):
        prompt = self.prompt('  暖调复古胶片  ')
        self.assertIn('摄影风格：暖调复古胶片。', prompt)
        for sections in STYLES.values():
            self.assertNotIn(sections['光线'], prompt)

    def test_invalid_styles_never_call_provider(self):
        for style in (None, False, {}, ['a'], ' ', '长' * 121, '\x00'):
            with self.subTest(style=style), self.assertRaisesRegex(jobs.JobError, '摄影风格'):
                self.submit(style)
        self.account.assert_not_called()
        self.render.assert_not_called()

    def test_pose_gallery_fields_and_third_image_are_rejected_before_dispatch(self):
        for fields in ({'poseId': 'P019'}, {'shotId': 'low'}, {'pose': '旧橱窗标签'},
                       {'hasPose': False}, {'hasPerson': True}, {'references': [URI] * 3}):
            with self.subTest(fields=fields), self.assertRaises(jobs.JobError):
                self.submit('直闪摄影', **fields)
        self.account.assert_not_called()
        self.render.assert_not_called()
