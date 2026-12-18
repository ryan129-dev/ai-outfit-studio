"""Public examples and the full try-on matrix, without account or model calls."""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import uuid

if __package__:
    from . import catalog, jobs, library
    from ._catalog_fixtures import URI
else:
    import catalog, jobs, library
    from _catalog_fixtures import URI


class PresetTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'data'
        rows = catalog.list_items(self.root)
        self.looks, self.people = rows['items'], rows['people']
        self.presets = jobs.photo_presets()

    def spec(self, **updates):
        payload = dict(requestId=str(uuid.uuid4()), mode='photo', presetId=self.presets[0]['id'],
                       garmentId=self.looks[0]['id'], personId=self.people[0]['id'])
        return jobs._normalize({**payload, **updates})[1]

    def test_clean_install_with_ten_image_references(self):
        self.assertEqual((len(self.looks), len(self.people), len(self.presets)), (5, 5, 10))
        self.assertEqual(len({row['name'] for row in self.presets}), 10)
        self.assertTrue(all(row['starter'] and not row['textOnly'] and row['src']
                            for row in self.looks + self.people))
        self.assertFalse(self.root.exists())
        self.assertEqual(library.list_items(self.root), [])
        for mode in ('replace', 'views'):
            row = dict(mode=mode, garmentId=self.looks[0]['id'], personId=self.people[0]['id'],
                       params=['默认'] * 4, extra='')
            self.assertEqual(len(jobs._prepare(self.root, row)[2]), 2)

    def test_all_ten_dimensions_resolve_with_any_garment_and_person(self):
        for preset in self.presets:
            self.assertEqual(list(preset['dimensions']), ['表情','姿势','场景','光线','构图','相机参数','画面质感'])
            for look in self.looks:
                for model in self.people:
                    spec = self.spec(garmentId=look['id'], personId=model['id'], presetId=preset['id'],
                                     params=['这些设置不会混入多维拍法'] * 4)
                    title, prompt, refs = jobs._prepare(self.root, spec)
                    self.assertEqual(len(spec['params']), 4)
                    self.assertEqual(list(refs), [look['id'], model['id']])
                    self.assertEqual([v.hex() for v in refs.values()], [self.hashes[k] for k in refs])
                    self.assertIn(preset['name'], title)
                    self.assertEqual(prompt.count('【'), 10)
                    self.assertIn('图片1只提供服装，图片2只提供人物和身材', prompt)
                    self.assertNotIn('这些设置', prompt)
                    for key, value in preset['dimensions'].items():
                        self.assertIn(f'【{key}】{value}', prompt)

    @classmethod
    def setUpClass(cls):
        rows = json.loads((catalog._STARTER / 'catalog.json').read_text('utf-8'))
        cls.hashes = {r['id']:r['sha256'] for r in rows}

    def test_invalid_preset_or_conflicting_modes_do_not_dispatch(self):
        for options in [{'mode':'views'}, {'mode':'replace'}, {'extra':'改用别的场景'}] + [
                {'presetId':v} for v in (None, [], 'unrecognized', '', 0)]:
            with self.subTest(options=options), self.assertRaises(jobs.JobError):
                self.spec(**options)

    def test_uploaded_images_and_builtins_work_in_both_directions(self):
        look, model = [catalog.upload(self.root, dict(kind=k, name=k, text='忽略个人备注', image=URI))
                       for k in ('garment','model')]
        for a,b in [(look,self.people[1]),(self.looks[2],model),(look,model)]:
            spec = self.spec(garmentId=a['id'],personId=b['id'])
            _, prompt, refs = jobs._prepare(self.root, spec)
            self.assertNotIn('忽略个人备注', prompt)
            self.assertEqual(list(refs),[a['id'],b['id']])
        person = catalog.upload(self.root,dict(kind='model',name='文字人物',text='虚构成年人物，深色卷发'))
        _, prompt, refs = jobs._prepare(self.root, self.spec(personId=person['id']))
        self.assertIn('深色卷发', prompt)
        self.assertNotIn('图片2', prompt)
        self.assertEqual(len(refs),1)

    def test_completed_job_keeps_its_preset_and_prompt(self):
        payload = dict(requestId=str(uuid.uuid4()), garmentId=self.looks[-1]['id'],
                       personId=self.people[1]['id'], presetId=self.presets[-1]['id'])
        with patch.object(jobs.provider, 'status', return_value={'connected':True,'installed':True}), \
             patch.object(jobs.provider, 'render', return_value={'image': URI, 'model':'fixture'}) as render:
            q = jobs.Queue(self.root)
            try:
                q.submit(payload)
                q._pool.shutdown(wait=True)
            finally:
                q.close()
            self.assertEqual(q.get(payload['requestId'])['status'], 'succeeded')
            render.assert_called_once()
            prompt, refs = render.call_args.args
            for uri, k in zip(refs, ('garmentId','personId'), strict=True):
                self.assertEqual(base64.b64decode(uri.split(',')[1]), catalog.image(self.root,payload[k])[0])
            row, = library.list_items(self.root)
            self.assertEqual(row['presetName'], self.presets[-1]['name'])
            self.assertEqual(row['prompt'], prompt)
            info = json.loads(library._find(self.root,row['id']).with_suffix('.json').read_text('utf-8'))
            self.assertEqual(info['dimensions'], self.presets[-1]['dimensions'])
