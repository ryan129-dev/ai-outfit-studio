"""Exercise queue durability and image ownership using temp files and fake renderers."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch
import uuid

if __package__:
    from . import jobs
else:
    import jobs


_PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
_URI = 'data:image/png;base64,' + base64.b64encode(_PNG).decode()
_RESULT = dict(image=_URI, model='fixture-images')
_PORTRAIT = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xffmock\xff\xd9').decode()


def payload(**changes):
    return dict({'requestId': str(uuid.uuid4()), 'garmentId': 'coat', 'personId': 'model',
                 'params': ['自然站立', '梧桐树下', '自然手机感', '全身'], 'extra': '抬起右手'}, **changes)


class QueueTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'data'
        self.entries = {
            'items': [{'id': 'coat', 'name': '浅灰大衣', 'text': '翻领，袖口有搭扣', 'src': '/coat'}],
            'people': [{'id': 'model', 'name': '肖像模特', 'text': '', 'src': '/model'},
                       {'id': 'word', 'name': '小白', 'text': '银色卷发', 'src': '/icon', 'textOnly': True}],
        }
        self.images = {'coat': (_PNG, 'image/png'), 'model': (b'\xff\xd8\xffmock\xff\xd9', 'image/jpeg')}
        self.status = self._patch(jobs.provider, 'status', return_value={'connected': True, 'installed': True})
        self.render = self._patch(jobs.provider, 'render', return_value=_RESULT)
        self.catalog = self._patch(jobs.catalog, 'list_items', return_value=self.entries)
        self._patch(jobs.catalog, 'image', side_effect=lambda root, key: self.images[key])
        self.q = jobs.Queue(self.root)
        self.addCleanup(self._end)
        self.render.assert_not_called()
        self.status.assert_not_called()

    def _end(self):
        self.q.close()
        self.q._pool.shutdown(wait=True)

    def _patch(self, target, name, **opts):
        p = patch.object(target, name, **opts)
        self.addCleanup(p.stop)
        return p.start()

    def _done(self, request):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            row = self.q.get(request['requestId'])
            if row['status'] not in ('queued', 'running'):
                return row
            time.sleep(.01)
        self.fail('worker did not finish')

    def _submit(self, **changes):
        p = payload(**changes)
        self.q.submit(p)
        return self._done(p)

    def test_try_on_saves_once_with_metadata_and_correct_reference_order(self):
        case = payload()
        self.q.submit(case)
        receipt = self._done(case)
        self.assertEqual(receipt['status'], 'succeeded')
        self.assertEqual(self.q.list(), [receipt])
        self.render.assert_called_once()
        prompt, refs = self.render.call_args.args
        self.assertEqual(refs, [_URI, _PORTRAIT])
        for word in ('梧桐树下', '抬起右手', '图片2仅用于人物身份', '9:16', '袖口有搭扣', '自然站立'):
            self.assertIn(word, prompt)
        for detail in jobs._STYLES['自然手机感'].values():
            self.assertIn(detail, prompt)
        row, = jobs.library.list_items(self.root)
        self.assertEqual(row['id'], receipt['resultId'])
        self.assertEqual(row['title'], receipt['title'])
        self.assertEqual(row['model'], 'fixture-images')
        self.assertEqual(row['prompt'], prompt)
        self.assertEqual(jobs.library.image_bytes(self.root, row['id']), (_PNG, 'image/png'))
        sidecar, = (self.root / '衣见与穿搭' / '新成片').glob('*.json')
        raw = sidecar.read_text('utf-8')
        meta = json.loads(raw)
        self.assertNotIn('data:image/', raw)
        for field, val in case.items():
            self.assertEqual(meta[field], val)
        self.assertNotIn('data:image/', json.dumps(receipt))

    def test_model_without_image_never_sends_its_avatar(self):
        self.assertEqual(self._submit(personId='word')['status'], 'succeeded')
        prompt, refs = self.render.call_args.args
        self.assertEqual(refs, [_URI])
        self.assertIn('银色卷发', prompt)
        self.assertNotIn('图片2', prompt)
        with self.assertRaises(jobs.JobError):
            self.q.submit(payload(personId='word', mode='replace'))
        self.render.assert_called_once()

    def test_replace_and_views_do_not_override_source_with_photo_settings(self):
        for mode, directive in [('replace', '图片2为底图'), ('views', '正面、标准侧面、背面')]:
            self.assertEqual(self._submit(mode=mode)['status'], 'succeeded')
            prompt, refs = self.render.call_args.args
            self.assertEqual(refs, [_URI, _PORTRAIT])
            self.assertIn(directive, prompt)
            self.assertNotIn('梧桐树下', prompt)
            self.assertNotIn('9:16', prompt)
            self.assertIn('抬起右手', prompt)

    def test_invalid_payloads_and_missing_assets_block_dispatch(self):
        for change in ({'requestId': '../file'}, {'personId': 'x/y'}, {'garmentId': 'unknown'},
                       {'personId': 'missing'}, {'refs': [_URI]}, {'personId': []}, {'mode': []},
                       {'params': {}}, {'params': ['x'] * 3}, {'params': [' '] * 4},
                       {'extra': 'x' * 1501}, {'params': ['\ud800'] * 4}, {'extra': None}):
            with self.subTest(change=change), self.assertRaises(jobs.JobError):
                self.q.submit(payload(**change))
        self.images['coat'] = (b'', 'image/png')
        with self.assertRaises(jobs.JobError):
            self.q.submit(payload())
        self.status.assert_not_called()
        self.render.assert_not_called()
        self.assertEqual(self.q.list(), [])

    def test_login_required_and_missing_provider(self):
        for installed, code in [(False, 503), (True, 401)]:
            self.status.return_value = dict(installed=installed, connected=False)
            with self.assertRaises(jobs.JobError) as fail:
                self.q.submit(payload())
            self.assertEqual(fail.exception.status, code)
        self.render.assert_not_called()
        self.assertEqual(self.q.list(), [])

    def test_same_id_concurrency_and_restart_never_resubmit(self):
        case = payload()
        with ThreadPoolExecutor(8) as pool:
            submitted = list(pool.map(self.q.submit, [case] * 8))
        self.assertTrue(all(row['id'] == case['requestId'] for row in submitted))
        first = self._done(case)
        self.assertEqual(first['status'], 'succeeded')
        self.assertEqual(len(jobs.library.list_items(self.root)), 1)
        self.assertEqual(len(self.q.list()), 1)
        self._end()
        self.q = jobs.Queue(self.root)
        self.status.reset_mock()
        self.catalog.reset_mock()
        self.assertEqual(self.q.submit(case), first)
        with self.assertRaises(jobs.JobError) as conflict:
            self.q.submit(dict(case, mode='views'))
        self.assertEqual(conflict.exception.status, 409)
        self.status.assert_not_called()
        self.catalog.assert_not_called()
        self.render.assert_called_once()

    def test_two_workers_cancellation_and_reference_change(self):
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        lock = threading.Lock()
        active = []

        def hold(*_):
            with lock:
                active.append(True)
                if len(active) == 2:
                    ready.set()
            release.wait(5)
            return _RESULT
        self.render.side_effect = hold
        first, second, cancel, changed = (payload() for _ in range(4))
        self.q.submit(first)
        self.q.submit(second)
        self.assertTrue(ready.wait(3))
        with self.assertRaises(jobs.JobError) as running:
            self.q.cancel(first['requestId'])
        self.assertEqual(running.exception.status, 409)
        self.assertEqual(self.q.submit(cancel)['status'], 'queued')
        self.assertEqual(self.q.submit(changed)['status'], 'queued')
        self.assertEqual(self.q.cancel(cancel['requestId'])['status'], 'cancelled')
        self.assertEqual(self.q.submit(cancel)['status'], 'cancelled')
        self.images['model'] = (b'new reference', 'image/jpeg')
        release.set()
        self.assertEqual(self._done(first)['status'], 'succeeded')
        self.assertEqual(self._done(second)['status'], 'succeeded')
        self.assertEqual(self._done(changed)['status'], 'failed')
        self.assertEqual(self.render.call_count, 2)
        self.assertEqual(len(jobs.library.list_items(self.root)), 2)

    def test_uncertain_outcomes_never_auto_retry_or_leak_logs(self):
        case = payload()
        self.render.side_effect = OSError('private log line')
        self.q.submit(case)
        info = self._done(case)
        self.assertEqual(info['status'], 'unknown')
        self.assertNotIn('private log line', info['error'])
        self.assertEqual(info, self.q.submit(case))
        self.render.assert_called_once()
        self.assertEqual(jobs.library.list_items(self.root), [])

    def test_provider_distinguishes_rejection_from_interruption(self):
        for outcome in ('failed', 'unknown'):
            with self.subTest(outcome=outcome):
                self.render.side_effect = jobs.provider.ProviderError(502, '测试错误', 'TEST', outcome)
                case = payload()
                self.q.submit(case)
                receipt = self._done(case)
                self.assertEqual(receipt['status'], outcome)
                self.assertEqual(receipt['error'], '测试错误')
                self.assertEqual(self.q.submit(case), receipt)
        self.assertEqual(self.render.call_count, 2)

    def test_storage_failure_is_not_reported_as_a_success(self):
        self._patch(jobs.library, 'save_generated_result', return_value={'saveError': 'fixture'})
        job = self._submit()
        self.assertEqual(job['status'], 'unknown')
        self.assertFalse(job['resultId'])
        self.render.assert_called_once()
        self.assertIn('try-on-recovery', job['error'])
        location = self.root / 'try-on-recovery' / job['id']
        self.assertEqual((location / 'image.png').read_bytes(), _PNG)
        meta = json.loads((location / 'image.json').read_text('utf-8'))
        self.assertEqual(meta['requestId'], job['id'])
        self.assertEqual(meta['prompt'], self.render.call_args.args[0])

    def test_malformed_output_is_not_written_to_recovery(self):
        self.render.return_value = {'image': 'data:image/png;base64,bm90YXBuZw==', 'model': 'fixture'}
        self.assertEqual(self._submit()['status'], 'unknown')
        self.assertFalse((self.root / 'try-on-recovery').exists())
        self.assertEqual(jobs.library.list_items(self.root), [])

    def test_unfinished_jobs_are_marked_unknown_at_startup(self):
        first, second = payload(), payload()
        with self.q._db() as db:
            for case, status in [(first, 'queued'), (second, 'running')]:
                key, spec = jobs._normalize(case)
                db.execute('INSERT INTO jobs(id,spec,title,created,status) VALUES(?,?,?,?,?)',
                           (key, json.dumps(spec, ensure_ascii=False), 't', 'time', status))
        # Simulate a crash without the normal close() cancelling queued entries.
        self.q._pool.shutdown()
        self.q = jobs.Queue(self.root)
        for case in (first, second):
            self.assertEqual(self.q.submit(case)['status'], 'unknown')
        self.render.assert_not_called()
        self.status.assert_not_called()

    def test_symlinked_database_is_not_opened(self):
        other = self.root / 'other'
        other.mkdir()
        plain = self.root / 'untouched'
        plain.write_text('untouched')
        try:
            (other / self.q.path.name).symlink_to(plain)
        except OSError:
            self.skipTest('symlinks unavailable')
        with self.assertRaises(jobs.JobError):
            jobs.Queue(other)
        self.assertEqual(plain.read_text(), 'untouched')
