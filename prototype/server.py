"""Only expose the studio UI and ID-based local resources on loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

if __package__:
    from . import catalog, jobs, library, provider
else:
    import catalog, jobs, library, provider

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / 'data'
SERVICE = 'ai-outfit-studio-v3'
STATIC = {'/': ('index.html', 'text/html'), '/index.html': ('index.html', 'text/html'),
          '/studio.css': ('studio.css', 'text/css'), '/studio.js': ('studio.js', 'text/javascript')}
POST_LIMITS = {'/api/account/login': 256, '/api/account/logout': 256,
               '/api/catalog/upload': 11_000_000, '/api/catalog/update': 80_000,
               '/api/catalog/remove': 512, '/api/jobs': 32_000, '/api/jobs/cancel': 512,
               '/api/library/delete': 140_000, '/api/library/favorite': 1024}


class OutfitServer(ThreadingHTTPServer):
    request_queue_size = 32

    def __init__(self, address, handler, data_dir=None):
        if address[0] != '127.0.0.1':
            raise ValueError('衣见仅监听本机')
        self.data = DATA_DIR if data_dir is None else Path(data_dir)
        if self.data.is_symlink() or getattr(self.data, 'is_junction', lambda: False)():
            raise ValueError('请检查衣见数据目录')
        super().__init__(address, handler)
        try:
            self.queue = jobs.Queue(self.data)
        except Exception:
            super().server_close()
            raise

    def server_close(self):
        if hasattr(self, 'queue'):
            self.queue.close()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, mime='application/json; charset=utf-8'):
        if isinstance(body, (list, dict)):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                         "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _handle(self, write):
        port = self.server.server_port
        host = self.headers.get('Host')
        if host not in (f'localhost:{port}', f'127.0.0.1:{port}'):
            return self.send(403, {'error': '仅允许本机访问'})
        if self.path.startswith('/api/') or write:
            site = self.headers.get('Sec-Fetch-Site')
            origin = self.headers.get('Origin')
            if site not in (None, 'same-origin', 'none') or (write or origin) and origin != 'http://' + host:
                return self.send(403, {'error': '请从衣见本机页面操作'})
        try:
            if write:
                return self._write()
            return self._read()
        except (provider.ProviderError, jobs.JobError) as exc:
            self.send(exc.status, {'error': str(exc), 'errorCode': exc.code, 'outcome': exc.outcome})
        except FileNotFoundError:
            self.send(404, {'error': '没有找到该内容，请刷新后重试'})
        except (ValueError, TypeError, AttributeError, RecursionError) as exc:
            message = str(exc) if type(exc) is ValueError else '请求格式无效'
            self.send(400, {'error': message[:160], 'outcome': 'failed'})
        except Exception:
            self.send(503, {'error': '操作中断，请检查本地文件或任务记录，勿重复提交', 'outcome': 'unknown'})

    def do_GET(self):
        self._handle(False)

    def do_POST(self):
        self._handle(True)

    def _read(self):
        parsed = urlsplit(self.path)
        path, data = parsed.path, self.server.data
        if path == '/healthz':
            return self.send(200, SERVICE.encode(), 'text/plain')
        if path in STATIC:
            name, mime = STATIC[path]
            return self.send(200, (ROOT / name).read_bytes(), mime + '; charset=utf-8')
        if path == '/api/account/status':
            return self.send(200, provider.status())
        if path == '/api/catalog':
            return self.send(200, {**catalog.list_items(data), 'styles': jobs.styles(),
                                   'presets': jobs.photo_presets()})
        if path == '/api/library':
            return self.send(200, {'items': library.list_items(data)})
        if path == '/api/jobs':
            return self.send(200, {'items': self.server.queue.list()})
        match = re.fullmatch(r'/api/jobs/([a-fA-F0-9-]{36})', path)
        if match:
            return self.send(200, self.server.queue.get(match[1]))
        match = re.fullmatch(r'/api/(catalog|library)/image/([A-Za-z0-9_-]{1,128})', path)
        if match:
            kind, key = match.groups()
            if kind == 'library':
                return self.send(200, *library.image_bytes(data, key, thumb=parsed.query == 'thumb=1'))
            return self.send(200, *catalog.image(data, key))
        self.send(404, {'error': '没有此接口'})

    def _write(self):
        path, data = self.path, self.server.data
        if path not in POST_LIMITS:
            return self.send(404, {'error': '没有此接口'})
        if self.headers.get_content_type() != 'application/json':
            return self.send(415, {'error': '请提交 JSON 数据'})
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) != 1:
            raise ValueError('请检查请求长度')
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= POST_LIMITS[path]:
            raise ValueError('请求大小不允许')
        obj = json.loads(self.rfile.read(size))
        if not isinstance(obj, dict):
            raise ValueError('无效的请求内容')
        if path.startswith('/api/account/'):
            if obj:
                raise ValueError('请使用官方页面登录，无需提交账号信息')
            if any(j['status'] in ('running', 'queued') for j in self.server.queue.list()):
                return self.send(409, {'error': '请等待试穿任务结束后再切换账号'})
            result = provider.login() if path.endswith('/login') else provider.logout()
        elif path == '/api/catalog/upload':
            result = catalog.upload(data, obj)
        elif path == '/api/catalog/update':
            result = catalog.update(data, obj)
        elif path == '/api/jobs':
            result = self.server.queue.submit(obj)
        elif path == '/api/library/delete' and set(obj) == {'ids'}:
            result = library.delete_items(data, obj['ids'])
        elif path == '/api/library/favorite' and set(obj) == {'id', 'favorite'}:
            result = library.set_favorite(data, obj['id'], obj['favorite'])
        elif path in ('/api/jobs/cancel', '/api/catalog/remove') and set(obj) == {'id'}:
            result = (self.server.queue.cancel(obj['id']) if path.endswith('/cancel')
                      else catalog.remove(data, obj['id']))
        else:
            raise ValueError('请检查操作参数')
        self.send(200, result)
