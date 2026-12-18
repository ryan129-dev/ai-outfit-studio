"""Real loopback requests against a clean studio with a synthetic account and PNG."""
import base64
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch
import uuid

if __package__:
    from . import server
    from ._catalog_fixtures import PNG, URI, install_kit, isolate_catalog
else:
    import server
    from _catalog_fixtures import PNG, URI, install_kit, isolate_catalog


RESULT = {'image': URI, 'model': 'fixture-image'}
DISCONNECTED = {'installed': True, 'connected': False, 'loginPending': False}
CONNECTED = {**DISCONNECTED, 'connected': True}


class LibraryHTTPTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'data'
        self.kit = isolate_catalog(self, server.catalog, self.root)
        self.imported = {}
        self.out = self.root / '衣见与穿搭' / '新成片'
        for method, value in [('status', CONNECTED), ('login', {**DISCONNECTED, 'loginPending': True}),
                              ('logout', DISCONNECTED), ('render', RESULT)]:
            fake = patch.object(server.provider, method, return_value=value)
            setattr(self, method, fake.start())
            self.addCleanup(fake.stop)
        self.httpd = server.OutfitServer(('127.0.0.1', 0), server.Handler, data_dir=self.root)
        self.port = self.httpd.server_port
        self.origin = f'http://127.0.0.1:{self.port}'
        thread = Thread(target=self.httpd.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(self.httpd.queue._pool.shutdown, wait=True)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def request(self, path, data=None, **headers):
        client = HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            if data is None:
                client.request('GET', path, headers=headers)
            else:
                headers.setdefault('Content-Type', 'application/json')
                headers.setdefault('Origin', self.origin)
                if headers['Origin'] is None:
                    del headers['Origin']
                raw = data if isinstance(data, bytes) else json.dumps(data).encode()
                client.request('POST', path, body=raw, headers=headers)
            response = client.getresponse()
            body = response.read()
            self.headers = response.headers
            if self.headers.get_content_type() == 'application/json':
                body = json.loads(body)
            return response.status, body
        finally:
            client.close()

    def ok(self, path, data=None):
        status, body = self.request(path, data)
        self.assertEqual(status, 200, path)
        return body

    def job(self, **overrides):
        for field, payload in (
            ('garmentId', dict(kind='garment', name='试验款', image=URI)),
            ('personId', dict(kind='model', name='文字模特', text='成年模特，深色卷发')),
        ):
            if field not in overrides and field not in self.imported:
                self.imported[field] = self.ok('/api/catalog/upload', payload)['id']
        return {'requestId': str(uuid.uuid4()), 'mode': 'photo', 'extra': '微微偏头',
                'params': ['自然站立', '梧桐树下', '自然手机感', '全身'], **self.imported, **overrides}

    def finished(self, request):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            row = self.ok('/api/jobs/' + request['requestId'])
            if row['status'] not in ('queued', 'running'):
                return row
            time.sleep(.01)
        self.fail('job did not finish')

    def assert_no_account_calls(self):
        for op in (self.status, self.login, self.logout, self.render):
            op.assert_not_called()

    def test_first_launch_without_any_assets_has_an_empty_closet_and_gallery(self):
        self.assertEqual(self.ok('/healthz'), server.SERVICE.encode())
        html = self.ok('/').decode()
        self.assertIn('试穿台', html)
        self.assertIn("script-src 'self'", self.headers['Content-Security-Policy'])
        self.assertEqual(self.headers['X-Frame-Options'], 'DENY')
        for path in ('/studio.js', '/studio.css'):
            self.assertIn(path, html)
            self.assertTrue(self.ok(path))
        self.assertEqual(self.ok('/api/library'), {'items': []})
        self.assertEqual(self.ok('/api/jobs'), {'items': []})
        index = self.ok('/api/catalog')
        self.assertIn('自然手机感', index['styles'])
        self.assertEqual(index['items'], [])
        self.assertEqual(index['people'], [])
        self.assertEqual(self.request('/api/catalog/image/starter-model-1')[0], 404)
        self.assertFalse(self.kit.exists())
        self.assert_no_account_calls()

    def test_optional_catalog_serves_only_local_sample_images(self):
        install_kit(self.kit)
        index = self.ok('/api/catalog')
        self.assertTrue(index['items'])
        self.assertTrue(index['people'])
        self.assertTrue(all(m['textOnly'] for m in index['people']))
        for sample in index['items'] + index['people']:
            self.assertTrue(sample['starter'])
            self.assertEqual(self.ok(sample['src']), PNG)
            self.assertEqual(self.headers['Cache-Control'], 'no-store')
            self.assertEqual(self.headers['Cross-Origin-Resource-Policy'], 'same-origin')
            self.assertEqual(self.headers['X-Content-Type-Options'], 'nosniff')
            self.assertNotIn('Access-Control-Allow-Origin', self.headers)
        self.assert_no_account_calls()

    def test_account_login_status_logout_are_explicit_and_do_not_accept_credentials(self):
        self.status.return_value = DISCONNECTED
        self.assertEqual(self.ok('/api/account/status'), DISCONNECTED)
        for action in ('login', 'logout'):
            endpoint = '/api/account/' + action
            self.assertEqual(self.request(endpoint)[0], 404)
            for obj in ({'key': 'x'}, {'token': 'x'}, {'endpoint': 'https://example.invalid'}):
                self.assertEqual(self.request(endpoint, obj)[0], 400)
        self.login.assert_not_called()
        self.logout.assert_not_called()
        self.assertTrue(self.ok('/api/account/login', {})['loginPending'])
        self.login.assert_called_once_with()
        self.status.return_value = CONNECTED
        self.assertTrue(self.ok('/api/account/status')['connected'])
        self.assertFalse(self.ok('/api/account/logout', {})['connected'])
        self.logout.assert_called_once_with()
        self.render.assert_not_called()

    def test_only_loopback_same_origin_can_read_and_change_data(self):
        with self.assertRaises(ValueError):
            server.OutfitServer(('0.0.0.0', 0), server.Handler, data_dir=self.root)
        for path in ('/api/account/status', '/api/library', '/api/jobs', '/api/catalog',
                     '/api/catalog/image/starter-coat', '/api/library/image/absent'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, Host='outside.invalid')[0], 403)
                self.assertEqual(self.request(path, Origin='https://outside.invalid')[0], 403)
                self.assertEqual(self.request(path, **{'Sec-Fetch-Site': 'cross-site'})[0], 403)
        for path in server.POST_LIMITS:
            with self.subTest(path=path):
                for origin in (None, 'null', 'https://outside.invalid', 'http://127.0.0.1:1'):
                    self.assertEqual(self.request(path, {}, Origin=origin)[0], 403)
                self.assertEqual(self.request(path, {}, **{'Sec-Fetch-Site': 'same-site'})[0], 403)
                self.assertEqual(self.request(path, {}, **{'Content-Type': 'text/plain'})[0], 415)
        self.assert_no_account_calls()

    def test_no_raw_paths_or_legacy_api(self):
        for path in ('/data/library.json', '/data/try-on-jobs.sqlite3', '/prototype/server.py',
                     '/api/library/image/../library.json', '/api/library/image/absent',
                     '/api/catalog/image/../../server.py', '/api/catalog/image/%2e%2e',
                     '/api/jobs/../../secret', '/api/jobs/cancel', '/api/wardrobe/try-ons',
                     '/curate', '/api/curate/poses', '/api/curate/catalog', '/api/wardrobe/batches',
                     '/api/workspace/status', '/prototype/data/catalog.json', '/prototype/data/poses.json'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)
        for path in ('/api/workspace/check', '/api/workspace/polish', '/api/generate',
                     '/api/local-chatgpt/connect', '/api/curate/polish', '/api/reference',
                     '/api/wardrobe/jobs', '/api/wardrobe/batch-submit', '/api/wardrobe/try-ons',
                     '/api/jobs?debug=1'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, {})[0], 404)
        self.assert_no_account_calls()

    def test_rejects_invalid_bodies_custom_providers_and_reference_override(self):
        for bad in (b'{', b'', b'[]', b'null', b' ' * 32001):
            self.assertEqual(self.request('/api/jobs', bad)[0], 400)
        for fields in ({'model': 'other'}, {'action': 'connect'}, {'key': 'x'},
                       {'endpoint': 'https://outside.invalid'}, {'references': [URI]},
                       {'garmentId': '../photo'}, {'personId': '/photo'}, {'mode': 'replace'},
                       {'hasPerson': 'false'}, {'params': ['a', 'b', 'c']}, {'requestId': 'not-a-uuid'}):
            with self.subTest(fields=fields):
                self.assertEqual(self.request('/api/jobs', self.job(**fields))[0], 400)
        self.assertEqual(self.request('/api/jobs', self.job(personId='missing'))[0], 404)
        self.assertEqual(self.request('/api/jobs/cancel', {'id': 'x' * 2000})[0], 400)
        self.assertEqual(self.request('/api/library/favorite', {'id': 'x', 'favorite': 'true'})[0], 400)
        self.assertEqual(self.ok('/api/jobs')['items'], [])
        self.assert_no_account_calls()

    def test_catalog_upload_edit_and_recoverable_removal(self):
        base = '/api/catalog/'
        fields = dict(kind='garment', name='测试外套', image=URI, text='棉麻翻领')
        for extra in ({'path': '../x'}, {'src': 'https://outside.invalid'}, {'image': 'raw'}):
            self.assertEqual(self.request(base + 'upload', dict(fields, **extra))[0], 400)
        garment = self.ok(base + 'upload', fields)
        self.assertEqual(self.ok(garment['src']), PNG)
        change = {'id': garment['id'], 'favorite': True, 'text': '长袖棉麻翻领'}
        updated = self.ok(base + 'update', change)
        self.assertIn(updated, self.ok('/api/catalog')['items'])
        self.assertEqual(updated['text'], change['text'])
        self.assertTrue(updated['favorite'])
        self.assertEqual(self.request(base + 'remove', change)[0], 400)
        self.assertTrue(self.ok(base + 'remove', {'id': garment['id']})['removed'])
        self.assertEqual(self.request(garment['src'])[0], 404)
        self.assertEqual(next((self.root / 'catalog-trash').glob('*/image.png')).read_bytes(), PNG)
        self.assert_no_account_calls()

    def test_unauthorized_or_missing_cli_never_queues_work(self):
        for state, expected in [(DISCONNECTED, 401), ({**DISCONNECTED, 'installed': False}, 503)]:
            self.status.return_value = state
            code, result = self.request('/api/jobs', self.job())
            self.assertEqual(code, expected)
            self.assertEqual(result['outcome'], 'failed')
        self.assertEqual(self.ok('/api/jobs')['items'], [])
        self.login.assert_not_called()
        self.render.assert_not_called()

    def test_imported_text_model_works_without_any_avatar(self):
        data = self.job()
        model, = self.ok('/api/catalog')['people']
        self.assertEqual(model['src'], '')
        self.assertTrue(model['textOnly'])
        self.assertEqual(self.request('/api/catalog/image/' + data['personId'])[0], 404)
        self.ok('/api/jobs', data)
        self.assertEqual(self.finished(data)['status'], 'succeeded')
        self.render.assert_called_once()
        prompt, refs = self.render.call_args.args
        self.assertEqual(refs, [URI])
        self.assertIn(model['text'], prompt)
        self.assertNotIn('图片2', prompt)

    def test_starter_text_model_gets_only_garment_image_and_no_icon(self):
        install_kit(self.kit)
        data = self.job(garmentId='starter-coat', personId='starter-model-1')
        self.ok('/api/jobs', data)
        result = self.finished(data)
        self.assertEqual(result['status'], 'succeeded')
        prompt, references = self.render.call_args.args
        catalog = self.ok('/api/catalog')
        model = next(r for r in catalog['people'] if r['id'] == data['personId'])
        self.assertIn(model['text'], prompt)
        self.assertNotIn('图片2', prompt)
        self.assertEqual(len(references), 1)
        self.assertEqual(base64.b64decode(references[0].split(',', 1)[1]),
                         self.ok('/api/catalog/image/' + data['garmentId']))
        self.assertEqual(self.ok('/api/jobs', data), result)
        self.assertEqual(self.request('/api/jobs', {**data, 'extra': '换一条'})[0], 409)
        self.render.assert_called_once()

    def test_local_gallery_after_generation_and_favorite(self):
        model = self.ok('/api/catalog/upload', dict(kind='model', name='测试模特', image=URI))
        data = self.job(personId=model['id'])
        receipt = self.ok('/api/jobs', data)
        self.assertEqual(receipt['id'], data['requestId'])
        done = self.finished(data)
        self.assertEqual(done['status'], 'succeeded')
        self.assertEqual(self.ok('/api/jobs')['items'], [done])
        self.render.assert_called_once()
        prompt, references = self.render.call_args.args
        self.assertEqual(len(references), 2)
        self.assertEqual(base64.b64decode(references[0].split(',', 1)[1]),
                         self.ok('/api/catalog/image/' + data['garmentId']))
        self.assertEqual(references[1], URI)
        item, = self.ok('/api/library')['items']
        self.assertEqual(item['id'], done['resultId'])
        self.assertEqual(item['group'], '新成片')
        self.assertEqual(item['prompt'], prompt)
        self.assertEqual(item['model'], 'fixture-image')
        self.assertEqual(item['title'], done['title'])
        for field, val in data.items():
            self.assertEqual(item[field], val)
        self.assertEqual(self.ok(item['url']), PNG)
        sidecar, = self.out.glob('*.json')
        note = sidecar.read_text('utf-8')
        self.assertNotIn('data:image/', note)
        self.assertEqual(json.loads(note)['requestId'], done['id'])
        self.assertEqual(sidecar.with_suffix('.png').read_bytes(), PNG)
        choice = dict(id=item['id'], favorite=True)
        self.assertEqual(self.ok('/api/library/favorite', choice), choice)
        self.assertTrue(self.ok('/api/library')['items'][0]['favorite'])

    def test_cancel_waiting_job_and_block_account_switch_while_running(self):
        release, both_started = Event(), Event()
        self.addCleanup(release.set)

        def hold(*_):
            if self.render.call_count >= 2:
                both_started.set()
            release.wait(timeout=8)
            return RESULT

        self.render.side_effect = hold
        first, second, waiting = self.job(), self.job(), self.job()
        self.ok('/api/jobs', first)
        self.ok('/api/jobs', second)
        self.assertTrue(both_started.wait(4))
        self.assertEqual(self.ok('/api/jobs', waiting)['status'], 'queued')
        for action in ('login', 'logout'):
            self.assertEqual(self.request('/api/account/' + action, {})[0], 409)
        self.login.assert_not_called()
        self.logout.assert_not_called()
        cancel = '/api/jobs/cancel'
        self.assertEqual(self.request(cancel, {'id': first['requestId']})[0], 409)
        self.assertEqual(self.request(cancel, {'id': waiting['requestId'], 'force': True})[0], 400)
        self.assertEqual(self.ok(cancel, {'id': waiting['requestId']})['status'], 'cancelled')
        release.set()
        self.assertEqual(self.finished(first)['status'], 'succeeded')
        self.assertEqual(self.finished(second)['status'], 'succeeded')
        self.assertEqual(self.finished(waiting)['status'], 'cancelled')
        self.assertEqual(self.render.call_count, 2)
        self.assertEqual(len(self.ok('/api/library')['items']), 2)

    def test_failure_does_not_expose_raw_process_logs_or_resubmit(self):
        self.render.side_effect = OSError('private fixture details')
        case = self.job()
        self.ok('/api/jobs', case)
        done = self.finished(case)
        self.assertEqual(done['status'], 'unknown')
        self.assertNotIn('private fixture details', json.dumps(done))
        self.assertEqual(self.ok('/api/jobs', case), done)
        self.render.assert_called_once()
        self.assertEqual(self.ok('/api/library')['items'], [])

    def test_private_gallery_delete_accepts_only_same_origin_json_ids(self):
        self.out.mkdir(parents=True)
        photo = self.out / 'example.png'
        photo.write_bytes(PNG)
        item, = self.ok('/api/library')['items']
        path = '/api/library/delete'
        with patch.object(server.library, '_trash') as trash:
            trash.side_effect = lambda bundle: bundle.rename(self.root.parent / 'FakeTrash')
            valid = {'ids': [item['id'], 'missing']}
            self.assertEqual(self.request(path)[0], 404)
            self.assertEqual(self.request(path, valid, Origin='https://outside.invalid')[0], 403)
            self.assertEqual(self.request(path, valid, **{'Content-Type': 'text/plain'})[0], 415)
            for bad in ({'ids': []}, {'id': item['id']}, {'ids': ['../secret']}, {**valid, 'path': str(photo)}):
                self.assertEqual(self.request(path, bad)[0], 400)
            trash.assert_not_called()
            response = self.ok(path, valid)
            self.assertEqual(response['deleted'], [item['id']])
            self.assertEqual(response['failed'][0]['id'], 'missing')
            self.assertEqual(self.request(item['url'])[0], 404)
            self.assertEqual(self.ok('/api/library')['items'], [])
            self.assertEqual((self.root.parent / 'FakeTrash' / '新成片' / 'example.png').read_bytes(), PNG)
            trash.assert_called_once()
            self.assert_no_account_calls()
