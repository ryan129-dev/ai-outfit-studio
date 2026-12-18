"""Cross-platform, loopback-only launcher. Installation is explicit."""
import argparse
from http.client import HTTPConnection
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
RUNTIME = Path.home() / '.yijian' / 'runtime'
PORT = 8765
URL = f'http://127.0.0.1:{PORT}/'
CLI_VERSION = (0, 172, 0)


def prepare_path():
    # GUI launchers on macOS do not source the user's shell configuration.
    if os.name == 'posix' and (not shutil.which('node') or not shutil.which('codex')):
        versions = Path.home() / '.nvm' / 'versions' / 'node'
        bins = []
        for directory in versions.glob('v*'):
            version = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', directory.name)
            if version and (directory / 'bin' / 'node').is_file():
                bins.append(((directory / 'bin' / 'codex').is_file(),
                             tuple(map(int, version.groups())), str(directory / 'bin')))
        if bins:
            os.environ['PATH'] = os.pathsep.join([*os.get_exec_path(), max(bins)[-1]])
    local_bin = str(RUNTIME / 'node_modules' / '.bin')
    if local_bin not in os.get_exec_path():
        os.environ['PATH'] = os.pathsep.join([local_bin, *os.get_exec_path()])


def find_cli():
    cli = shutil.which('codex')
    if not cli:
        return False
    try:
        version = subprocess.run([cli, '--version'], cwd=ROOT, capture_output=True,
                                 text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    match = re.search(r'(\d+)\.(\d+)\.(\d+)', version)
    if not match:
        return False
    print('Codex CLI ' + match[0], flush=True)
    return tuple(map(int, match.groups())) >= CLI_VERSION


def install_cli():
    npm = shutil.which('npm')
    if not npm:
        raise RuntimeError('请安装 Node.js 22+ 和 npm，或直接安装官方 Codex CLI。')
    for folder in (RUNTIME.parent, RUNTIME):
        if folder.is_symlink() or getattr(folder, 'is_junction', lambda: False)():
            raise RuntimeError('请检查 ~/.yijian 的运行目录。')
        folder.mkdir(mode=0o700, exist_ok=True)
    version = '.'.join(map(str, CLI_VERSION))
    subprocess.run([npm, 'install', '--prefix', str(RUNTIME), '--no-audit', '--no-fund',
                    '--include=optional', '--no-save', '@openai/codex@' + version], cwd=ROOT, check=True)


def alive(service):
    client = HTTPConnection('127.0.0.1', PORT, timeout=1)
    try:
        client.request('GET', '/healthz')
        return client.getresponse().read(100) == service.encode()
    except (OSError, ConnectionError):
        return False
    finally:
        client.close()


def background():
    directory = ROOT / 'data'
    if directory.is_symlink() or getattr(directory, 'is_junction', lambda: False)():
        raise RuntimeError('请检查本机数据目录')
    directory.mkdir(mode=0o700, exist_ok=True)
    log = directory / 'launch.log'
    if log.is_symlink():
        raise RuntimeError('日志文件不能是链接')
    options = ({'creationflags': subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name == 'nt' else {'start_new_session': True})
    with log.open('ab') as out:
        return subprocess.Popen([sys.executable, '-B', str(ROOT / 'start.py'), '--no-open'],
                                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=out, **options)


def main():
    parser = argparse.ArgumentParser(description='衣见 · 独立试穿台')
    parser.add_argument('--check', action='store_true', help='仅检查安装，不登录或提交任务')
    parser.add_argument('--install-codex', action='store_true', help='需要时将 Codex CLI 装到用户目录')
    parser.add_argument('--require-codex', action='store_true', help='缺少可用的 CLI 时返回失败')
    parser.add_argument('--no-open', action='store_true', help='不打开浏览器')
    parser.add_argument('--background', action='store_true', help='后台运行')
    parser.add_argument('--port', type=int, choices=(PORT,), default=PORT)
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        for minor in range(15, 9, -1):
            python = shutil.which(f'python3.{minor}')
            if python and subprocess.run([python, '-c',
                    'import sys;sys.exit(sys.version_info<(3,10))']).returncode == 0:
                os.execv(python, [python, '-B', str(ROOT / 'start.py'), *sys.argv[1:]])
        raise RuntimeError('需要 Python 3.10 或更新版本')
    prepare_path()
    if os.name == 'posix':
        os.umask(0o077)
    available = find_cli()
    if not available and args.install_codex:
        install_cli()
        available = find_cli()
    if not available:
        print('尚未安装可用的 Codex CLI，仍可离线使用衣橱。', file=sys.stderr)
        if args.require_codex or args.install_codex:
            return 1
    from prototype import server
    if args.check:
        for filename, _ in server.STATIC.values():
            if not (server.ROOT / filename).is_file():
                raise RuntimeError('缺少界面文件，请重新下载完整安装包。')
        print('衣见环境检查通过。未登录或生成。')
        return 0
    if alive(server.SERVICE):
        print('衣见已在运行。' + URL)
    elif args.background:
        process = background()
        for _ in range(80):
            time.sleep(.15)
            if alive(server.SERVICE):
                print(f'衣见已启动，进程 {process.pid}。{URL}')
                break
            if process.poll() is not None:
                raise RuntimeError('启动失败，请检查 8765 端口或 data/launch.log')
        else:
            raise RuntimeError('启动超时，请检查 data/launch.log')
    else:
        try:
            httpd = server.OutfitServer(('127.0.0.1', PORT), server.Handler)
        except OSError:
            raise RuntimeError('无法监听 127.0.0.1:8765，请检查端口与本地目录。') from None
        print('衣见 ' + URL + ' 按 Ctrl+C 停止', flush=True)
        with httpd:
            if not args.no_open:
                webbrowser.open(URL)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    if not args.no_open:
        webbrowser.open(URL)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print('衣见启动失败', str(exc), file=sys.stderr)
        sys.exit(1)
