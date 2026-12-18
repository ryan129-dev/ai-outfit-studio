"""Offline App Server protocol tests. No credentials, network, or real model."""
import base64
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

if __package__:
    from . import provider
else:
    import provider


_PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
_REF = 'data:image/png;base64,' + _PNG
_REFS = [_REF, _REF]
_PRIVATE = 'do-not-log-me'


def _event(item):
    return {'method': 'item/completed', 'params': {
        'threadId': 'thread', 'turnId': 'turn',
        'item': {'type': 'imageGeneration', 'id': 'exec-1', 'status': 'completed', **item},
    }}


class MockApp:
    """Exercise the real stdio reader/writer with deterministic peer responses."""
    def __init__(self):
        self.messages = []
        self.connected = True
        self.version = '0.172.0'
        self.extras = [_event({'result': _PNG})]
        self.caps = True
        self.flags = {'code_mode_host': True, 'image_generation': True, 'shell_tool': False}
        self.network = False
        self.mcp = []
        self.login_url = 'https://auth.openai.com/authorize?state=' + _PRIVATE

    def run(self, args, **kwargs):
        self.args = args
        self.env = kwargs['env']
        self.cwd = kwargs['cwd']
        self.stdin = io.BytesIO()
        self.stdout = self
        self.responses = []
        self.offset = 0
        return self

    def close(self):
        pass

    def wait(self, **_):
        return 0

    def readline(self, size):
        data = self.stdin.getvalue()[self.offset:]
        self.offset += len(data)
        for line in data.splitlines():
            msg = json.loads(line)
            self.messages.append(msg)
            operation = msg['method']
            if 'id' not in msg:
                continue
            if operation == 'initialize':
                result = {'userAgent': 'yijian/' + self.version + ' (test)',
                          'codexHome': self.env['CODEX_HOME']}
            elif operation == 'account/read':
                result = {'account': {'type': 'chatgpt', 'email': _PRIVATE}
                          if self.connected else None}
            elif operation == 'account/login/start':
                result = {'type': 'chatgpt', 'loginId': 'login1', 'authUrl': self.login_url}
            elif operation == 'account/logout':
                self.connected = False
                result = {}
            elif operation == 'modelProvider/capabilities/read':
                result = {'imageGeneration': self.caps}
            elif operation == 'thread/start':
                result = {'thread': {'id': 'thread', 'ephemeral': True},
                          'model': 'gpt-test', 'modelProvider': 'openai',
                          'sandbox': {'type': 'readOnly', 'networkAccess': self.network},
                          'approvalPolicy': 'never', 'activePermissionProfile': {'id': 'studio'}}
            elif operation == 'mcpServerStatus/list':
                result = {'data': self.mcp}
            elif operation == 'experimentalFeature/list':
                result = {'data': [{'name': k, 'enabled': v} for k, v in self.flags.items()],
                          'nextCursor': None}
            elif operation == 'turn/start':
                result = {'turn': {'id': 'turn'}}
            else:
                raise AssertionError(operation)
            self.responses.append({'id': msg['id'], 'result': result})
            if operation == 'turn/start':
                self.responses.extend(self.extras)
            if operation == 'account/login/start':
                self.responses.append({'method': 'account/login/completed',
                                       'params': {'loginId': 'login1', 'success': True}})
        if not self.responses:
            return b''
        return (json.dumps(self.responses.pop(0)).encode() + b'\n')[:size]

    def params(self, method):
        return [msg['params'] for msg in self.messages if msg['method'] == method]


class TestProvider(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / 'private' / 'codex'
        self.cli = MockApp()
        for p in (
            patch.object(provider, '_HOME', self.home),
            patch.object(provider, '_terminate'),
            patch.object(provider, '_login_error', None),
            patch.object(provider, '_pending', False),
            patch.object(provider.shutil, 'which', return_value='codex'),
            patch.object(provider.subprocess, 'Popen', side_effect=self.cli.run),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_isolated_config_and_permissions(self):
        with patch.dict(os.environ, {'CODEX_HOME': _PRIVATE, 'OPENAI_API_KEY': _PRIVATE,
                                     'CODEX_AUTH_TOKEN': _PRIVATE, 'NODE_OPTIONS': _PRIVATE}):
            result = provider.render('render one', _REFS)
        self.assertEqual(result, {'image': _REF, 'model': 'Codex gpt-test / imageGeneration'})
        self.assertNotIn(_PRIVATE, str(self.cli.env))
        self.assertNotIn(_PRIVATE, str(result))
        self.assertEqual(str(self.home), self.cli.env['CODEX_HOME'])
        self.assertEqual(str(self.cli.cwd), self.cli.env['HOME'])
        self.assertFalse(self.cli.cwd.exists())
        for feature in ('shell_tool', 'apps', 'plugins', 'hooks', 'computer_use'):
            self.assertIn('features.' + feature + '=false', self.cli.args)
        self.assertIn('mcp_servers={}', self.cli.args)
        self.assertIn('features.code_mode_host=true', self.cli.args)
        self.assertNotIn('features.code_mode_host=false', self.cli.args)
        check, = self.cli.params('experimentalFeature/list')
        self.assertEqual(check['threadId'], 'thread')
        self.assertIn('cli_auth_credentials_store="file"', self.cli.args)
        self.assertTrue(self.cli.params('thread/start')[0]['ephemeral'])
        turns = self.cli.params('turn/start')
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]['input'][0]['text'], 'render one')
        self.assertEqual(turns[0]['input'][1:], [{'type': 'image', 'url': _REF}] * 2)
        self.assertNotIn('render one', str(self.cli.args))

    def test_preflight_blocks_disabled_host_before_turn_and_reference_upload(self):
        for key, enabled, expected in [('code_mode_host', False, 'CODE_MODE_HOST_DISABLED'),
                                       ('image_generation', False, 'IMAGE_UNAVAILABLE'),
                                       ('shell_tool', True, 'ISOLATION_REQUIRED'),
                                       ('apps', True, 'ISOLATION_REQUIRED')]:
            with self.subTest(key=key), patch.dict(self.cli.flags, {key: enabled}):
                with self.assertRaises(provider.ProviderError) as exc:
                    provider.render('test', _REFS)
                self.assertEqual(exc.exception.code, expected)
                self.assertFalse(self.cli.params('turn/start'))
                self.assertNotIn(_REF, str(self.cli.messages))

    def test_no_image_does_not_imply_quota_error(self):
        self.cli.extras = [{'method': 'turn/completed', 'params': {
            'threadId': 'thread', 'turn': {'id': 'turn', 'status': 'completed', 'error': None}}}]
        with self.assertRaises(provider.ProviderError) as exc:
            provider.render('test', _REFS)
        self.assertEqual(exc.exception.code, 'NO_IMAGE')
        self.assertNotIn('额度', str(exc.exception))
        self.assertEqual(len(self.cli.params('turn/start')), 1)

    def test_signed_out(self):
        self.cli.connected = False
        self.assertFalse(provider.status()['connected'])
        with self.assertRaises(provider.ProviderError) as err:
            provider.render('test', _REFS)
        self.assertEqual(err.exception.status, 401)
        self.assertFalse(self.cli.params('turn/start'))
        self.assertFalse(self.cli.params('account/login/start'))

    def test_account_without_personal_data(self):
        status = provider.status()
        self.assertTrue(status['installed'] and status['connected'])
        self.assertNotIn(_PRIVATE, str(status))
        self.assertFalse(provider.logout()['connected'])
        self.assertEqual([{}], self.cli.params('account/logout'))
        self.assertFalse(self.cli.params('turn/start'))

    def test_auth_only_on_user_request(self):
        self.cli.connected = False
        started, finish = threading.Event(), threading.Event()

        def browser(url):
            self.assertEqual(self.cli.login_url, url)
            started.set()
            finish.wait(3)
            self.cli.connected = True
            return True

        original = provider._login_worker
        stopped = threading.Event()

        def worker():
            try:
                original()
            finally:
                stopped.set()

        with patch.object(provider.webbrowser, 'open', side_effect=browser), \
                patch.object(provider, '_login_worker', side_effect=worker):
            reply = provider.login()
            self.assertNotIn(_PRIVATE, str(reply))
            self.assertTrue(reply['loginPending'] and started.wait(3))
            self.assertTrue(provider.login()['loginPending'])
            self.assertTrue(provider.status()['loginPending'])
            with self.assertRaises(provider.ProviderError):
                provider.logout()
            finish.set()
            self.assertTrue(stopped.wait(3))
        self.assertTrue(provider.status()['connected'])
        self.assertEqual([{'type': 'chatgpt'}], self.cli.params('account/login/start'))

    def test_malformed_auth_url_never_opened(self):
        self.cli.connected = False
        self.cli.login_url = 'https://auth.openai.com@invalid.example/'
        with patch.object(provider.webbrowser, 'open') as launch:
            provider._login_worker()
        launch.assert_not_called()
        self.assertIn('error', provider.status())

    def test_missing_or_old_cli(self):
        with patch.object(provider.shutil, 'which', return_value=None):
            self.assertFalse(provider.status()['installed'])
        self.cli.version = '0.100.0'
        self.assertFalse(provider.status()['connected'])
        self.assertFalse(self.cli.params('account/read'))

    def test_missing_image_tool_and_untrusted_runtime(self):
        self.cli.caps = False
        with self.assertRaises(provider.ProviderError):
            provider.render('test', _REFS)
        self.cli.caps, self.cli.network = True, True
        with self.assertRaises(provider.ProviderError):
            provider.render('test', _REFS)
        self.cli.network, self.cli.mcp = False, [{'name': _PRIVATE}]
        with self.assertRaises(provider.ProviderError):
            provider.render('test', _REFS)
        self.assertFalse(self.cli.params('turn/start'))

    def test_file_result_limited_to_thread(self):
        path = self.home / 'generated_images' / 'thread' / 'exec-1.png'
        path.parent.mkdir(parents=True)
        path.write_bytes(base64.b64decode(_PNG))
        self.cli.extras = [_event({'fileId': 'f', 'savedPath': str(path)})]
        self.assertEqual(provider.render('test', _REFS)['image'], _REF)
        self.cli.extras = [_event({'savedPath': str(path.parent.parent / 'another.png')})]
        with self.assertRaises(provider.ProviderError) as err:
            provider.render('test', _REFS)
        self.assertEqual(err.exception.outcome, 'unknown')

    def test_file_in_disposable_workspace(self):
        cwd = self.home.parent / 'workspace'
        path = cwd / 'generated_images' / 'exec_1.png'
        path.parent.mkdir(parents=True)
        path.write_bytes(base64.b64decode(_PNG))
        item = {'id': 'exec.1', 'fileId': 'f', 'savedPath': str(path)}
        self.assertEqual(provider._image(item, 'thread', cwd), _REF)
        os.link(path, cwd / 'other.png')
        with self.assertRaises(ValueError):
            provider._image(item, 'thread', cwd)

    def test_non_images_and_incomplete_results(self):
        for msg in [
            _event({'type': 'agentMessage', 'text': _REF}),
            _event({'result': _PNG[:-8]}),
            _event({'result': _PNG[:37] + 'zz' + _PNG[39:]}),
            _event({'type': 'commandExecution', 'result': _PNG}),
            _event({'result': _PNG, 'type': 'mcpToolCall'}),
            {'method': 'item/commandExecution/requestApproval', 'id': 14},
            {'error': _PRIVATE},
            {'method': 'item/completed', 'params': {'threadId': 'another', 'turnId': 'turn',
                                                    'item': _event({'result': _PNG})['params']['item']}},
        ]:
            self.cli.extras = [msg]
            with self.assertRaises(provider.ProviderError) as err:
                provider.render('test', _REFS)
            self.assertNotIn(_PRIVATE, str(err.exception))
            self.assertEqual('unknown', err.exception.outcome)

    def test_limit_no_retry(self):
        self.cli.extras = [_event({'status': 'failed', 'failure': {'type': 'usageLimitExceeded'}})]
        with self.assertRaises(provider.ProviderError) as err:
            provider.render('test', _REFS)
        self.assertEqual(429, err.exception.status)
        self.assertEqual(1, len(self.cli.params('turn/start')))

    def test_url_not_permitted(self):
        with self.assertRaises(provider.ProviderError):
            provider.render('test', ['https://example.org/image.png'])
        self.assertFalse(self.cli.messages)
