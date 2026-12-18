"""Private gallery, favorites and publication of new try-on results."""
import base64
from collections import Counter
from contextlib import ExitStack
import hashlib
import io
import json
import os
from functools import lru_cache
from pathlib import Path
import re
import secrets
import stat
import time
import subprocess
import sys
import tempfile
import threading


_GROUPS = ('历史成片', '夏日OOTD', '穿搭图册', '新成片')
_ID = re.compile(r'[A-Za-z0-9_-]{1,128}')
_FAVORITES = 'library-favorites.json'
_WRITE_LOCK = threading.Lock()
_PREVIEW_SLOTS = threading.BoundedSemaphore(3)
_DIR_FDS = (hasattr(os, 'O_DIRECTORY') and hasattr(os, 'O_NOFOLLOW')
            and os.rename in os.supports_dir_fd and os.stat in os.supports_dir_fd
            and os.listdir in os.supports_fd)


def _directory(path):
    return (not path.is_symlink() and not getattr(path, 'is_junction', lambda: False)()
            and path.is_dir())


def _json(path, *, optional=False):
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return data
    except FileNotFoundError:
        return {}
    except ValueError:
        pass
    if optional:
        return {}
    raise ValueError('图册数据格式无效')


def _entries(root):
    """Derive paths only from the allowlisted tree, never from IDs or JSON."""
    base = root / '衣见与穿搭'
    if not _directory(root) or not _directory(base):
        return
    items = _json(root / 'library.json').get('items', {})
    if not isinstance(items, dict):
        raise ValueError('图册数据格式无效')
    for group in _GROUPS:
        if not _directory(base / group):
            continue
        for folder, dirs, files in os.walk(base / group):
            parent = Path(folder)
            dirs[:] = [d for d in dirs if not d.startswith('.') and _directory(parent / d)]
            for name in files:
                if name.startswith('.') or not name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                    continue
                path = parent / name
                relative = path.relative_to(base).as_posix()
                meta = items.get(relative, {})
                if not isinstance(meta, dict):
                    meta = {}
                item_id = meta.get('id')
                if not isinstance(item_id, str) or not _ID.fullmatch(item_id):
                    item_id = hashlib.sha256(relative.encode('utf-8')).hexdigest()
                yield item_id, path, group, meta


def _read_image(path, *, header=False):
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError('图片不存在')
    with path.open('rb') as stream:
        prefix = stream.read(12)
        if prefix.startswith(b'\x89PNG\r\n\x1a\n'):
            mime = 'image/png'
        elif prefix.startswith(b'\xff\xd8'):
            mime = 'image/jpeg'
        elif prefix[:4] == b'RIFF' and prefix[8:12] == b'WEBP':
            mime = 'image/webp'
        else:
            raise ValueError('无效图片内容')
        if header:
            return prefix, mime
        stream.seek(0)
        return stream.read(), mime


def _find(root, item_id):
    if not isinstance(item_id, str) or not _ID.fullmatch(item_id):
        raise ValueError('无效图片编号')
    for key, path, _, _ in _entries(root):
        if key == item_id:
            return path
    raise FileNotFoundError('图片不存在')


def list_items(root: Path) -> list[dict]:
    if not _directory(root):
        return []
    favorites = _json(root / _FAVORITES)
    rows = []
    for item_id, path, group, meta in _entries(root):
        try:
            _, mime = _read_image(path, header=True)
            modified = path.stat().st_mtime_ns
        except (OSError, ValueError):
            continue
        data = {**_json(path.with_suffix('.json'), optional=True), **meta}
        tags = data.get('tags')
        title = data.get('title')
        prompt = data.get('prompt')
        rows.append((modified, {
            'id': item_id,
            'title': title.strip() if isinstance(title, str) and title.strip() else path.stem,
            'group': group,
            **{key: data[key] for key in ('requestId', 'garmentId', 'personId', 'mode', 'extra', 'style', 'presetId', 'presetName')
               if isinstance(data.get(key), str)},
            **({'params': data['params']} if isinstance(data.get('params'), list)
               and len(data['params']) == 4 and all(isinstance(v, str) for v in data['params']) else {}),
            **({'model': data['model']} if isinstance(data.get('model'), str) and data['model'] else {}),
            'tags': [tag for tag in tags if isinstance(tag, str)] if isinstance(tags, list) else [],
            'url': '/api/library/image/' + item_id,
            'ext': mime.split('/')[1],
            'prompt': prompt if isinstance(prompt, str) else '',
            'favorite': favorites.get(item_id, meta.get('favorite')) is True,
        }))
    rows.sort(key=lambda row: (-row[0], row[1]['id']))
    return [item for _, item in rows]


@lru_cache(maxsize=128)
def _thumbnail(path, revision):
    """Cache only local thumbnails in memory, keyed by the file's current revision."""
    with _PREVIEW_SLOTS:
        raw, _ = _read_image(path)
        try:
            from PIL import Image, ImageOps
            with Image.open(io.BytesIO(raw)) as photo:
                photo.thumbnail((600, 600))
                preview = ImageOps.exif_transpose(photo).convert('RGB')
                output = io.BytesIO()
                preview.save(output, 'JPEG', quality=85)
                return output.getvalue()
        except (ImportError, OSError, ValueError):
            pass
        if sys.platform == 'darwin':
            # sips requires file paths. Restrict it to a private, disposable copy.
            try:
                with tempfile.TemporaryDirectory() as folder:
                    source = Path(folder) / ('input' + path.suffix)
                    target = Path(folder) / 'preview.jpg'
                    source.write_bytes(raw)
                    subprocess.run(['/usr/bin/sips', '-s', 'format', 'jpeg', '-Z', '600',
                                    str(source), '--out', str(target)], check=True,
                                   capture_output=True, timeout=10)
                    return target.read_bytes()
            except (OSError, subprocess.SubprocessError):
                pass
    return None


def image_bytes(root: Path, item_id: str, thumb=False) -> tuple[bytes, str]:
    path = _find(root, item_id)
    if thumb:
        _read_image(path, header=True)
        stat = path.stat()
        preview = _thumbnail(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))
        if preview:
            return preview, 'image/jpeg'
    return _read_image(path)


def set_favorite(root: Path, item_id: str, favorite: bool) -> dict:
    if type(favorite) is not bool:
        raise ValueError('收藏状态必须为布尔值')
    _read_image(_find(root, item_id), header=True)
    target = root / _FAVORITES
    with _WRITE_LOCK:
        if target.is_symlink():
            raise ValueError('收藏文件不能是符号链接')
        favorites = _json(target)
        favorites[item_id] = favorite
        temporary = tempfile.NamedTemporaryFile(dir=root, mode='w', encoding='utf-8', delete=False)
        try:
            with temporary as file:
                json.dump(favorites, file, ensure_ascii=False, sort_keys=True)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary.name, target)
        finally:
            Path(temporary.name).unlink(missing_ok=True)
    return {'id': item_id, 'favorite': favorite}


def _trash(bundle):
    """Move a complete, recoverable bundle. Never discard originals."""
    if sys.platform == 'darwin':
        subprocess.run(['/usr/bin/trash', '-s', str(bundle)], check=True, capture_output=True, timeout=30)
    else:
        trash = bundle.parent.parent / 'library-trash'
        trash.mkdir(mode=0o700, exist_ok=True)
        if not _directory(trash) or trash.resolve(strict=True) != trash:
            raise ValueError('图库回收目录异常')
        destination = trash / bundle.name
        if os.path.lexists(destination):
            raise FileExistsError('回收目录已存在同名文件夹')
        bundle.rename(destination)
    if os.path.lexists(bundle):
        raise OSError('未能移动图片')


def _file_identity(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('仅支持图库内独立的普通文件')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _move_file(name, source, target, source_fd, target_fd):
    if source_fd is not None:
        os.rename(name, name, src_dir_fd=source_fd, dst_dir_fd=target_fd)
    else:
        # Windows has no *at() directory descriptors. Recheck the two parents
        # before each move, including rollback, to reject redirected directories.
        for folder in (source, target):
            if not _directory(folder) or folder.resolve(strict=True) != folder:
                raise ValueError('图片路径已变更')
        if os.path.lexists(target / name):
            raise FileExistsError('目标路径已有文件')
        os.rename(source / name, target / name)


def _trash_photo(base, image, unique):
    if image.resolve(strict=True) != image or base.resolve(strict=True) != base:
        raise ValueError('图片路径异常')
    files = {image.name: _file_identity(image)}
    _read_image(image, header=True)
    # Shared metadata and collection indexes stay in place, even on a multi-selection.
    if unique and image.stem.casefold() not in {
        'library', 'library-favorites', 'catalog', 'manifest', 'meta', 'index', 'batch',
    }:
        for suffix in ('.json', '.txt'):
            note = image.with_suffix(suffix)
            try:
                files[note.name] = _file_identity(note)
            except FileNotFoundError:
                pass

    # A directory gives us one recoverable item per image, with the original
    # relative layout. Never auto-clean a staging directory that may hold originals.
    relative = image.parent.relative_to(base)
    bundle = Path(tempfile.mkdtemp(prefix='衣见-' + image.stem[:24] + '-', dir=base))
    target = bundle / relative
    moved = []
    try:
        target.mkdir(parents=True)
        if image.parent.resolve(strict=True) != image.parent or target.resolve(strict=True) != target:
            raise ValueError('图片路径已变更')
        with ExitStack() as stack:
            source_fd = target_fd = None
            if sys.platform != 'win32' and _DIR_FDS:
                flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                source_fd = os.open(image.parent, flags)
                stack.callback(os.close, source_fd)
                target_fd = os.open(target, flags)
                stack.callback(os.close, target_fd)
            try:
                for name, expected in files.items():
                    if _file_identity(image.parent / name) != expected:
                        raise ValueError('图片已变更，请刷新图库')
                    _move_file(name, image.parent, target, source_fd, target_fd)
                    moved.append(name)
                if (target.resolve(strict=True) != target or
                        set(os.listdir(target if target_fd is None else target_fd)) != set(files) or
                        any(_file_identity(target / name) != identity for name, identity in files.items())):
                    raise ValueError('配套文件已变更，请刷新图库')
                _trash(bundle)
            except (OSError, ValueError, subprocess.SubprocessError):
                # Restore sidecars before making the photo visible. Never overwrite a
                # concurrently created replacement; keep any conflict in the bundle.
                if not os.path.lexists(bundle):
                    raise
                for name in moved:
                    try:
                        if source_fd is None:
                            (image.parent / name).lstat()
                        else:
                            os.stat(name, dir_fd=source_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    raise FileExistsError('原路径已有新文件')
                for name in reversed(moved):
                    _move_file(name, target, image.parent, target_fd, source_fd)
                raise
    except (OSError, ValueError, subprocess.SubprocessError):
        if not os.path.lexists(bundle):
            location = '系统废纸篓' if sys.platform == 'darwin' else 'data/library-trash'
            raise ValueError(f'请检查{location}并刷新图库') from None
        folder = target
        try:
            while folder != base:
                if folder.exists():
                    folder.rmdir()  # Empty directories only.
                folder = folder.parent
        except OSError:
            raise ValueError('请在图库目录核对“' + bundle.name + '”内的原件') from None
        raise


def delete_items(root: Path, ids: list[str]) -> dict:
    """Resolve IDs from the current local allowlist. No client paths or URLs."""
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 1000 or
            any(not isinstance(key, str) or not _ID.fullmatch(key) for key in ids) or
            len(set(ids)) != len(ids)):
        raise ValueError('请选择 1 至 1000 张不同的图库图片')
    # macOS temporary directories may have /var as a symlinked parent.
    root = root.parent.resolve() / root.name
    base = root / '衣见与穿搭'
    deleted, failed = [], []
    with _WRITE_LOCK:
        matches = {key: [] for key in ids}
        stems = Counter()
        for key, path, _, _ in _entries(root):
            stems[path.parent, path.stem.casefold()] += 1
            if key in matches:
                matches[key].append(path)
        for key, paths in matches.items():
            try:
                if not paths:
                    raise ValueError('图片已不存在，请刷新图库')
                if len(paths) != 1:
                    raise ValueError('图片编号冲突，未移动原件')
                image = paths[0]
                _trash_photo(base, image, stems[image.parent, image.stem.casefold()] == 1)
            except ValueError as exc:
                failed.append({'id': key, 'error': str(exc)})
            except (OSError, subprocess.SubprocessError):
                location = '系统废纸篓' if sys.platform == 'darwin' else 'data/library-trash'
                failed.append({'id': key, 'error': f'无法移入{location}，请检查文件与权限'})
            else:
                deleted.append(key)
    return {'deleted': deleted, 'failed': failed}


def _publish_image(output, raw, metadata):
    """Expose a complete image only after its optional sidecar, without replacing existing files."""
    sidecar = output.with_suffix('.json')
    # On Windows os.rename refuses an existing destination even on volumes
    # without hard links. POSIX rename would silently replace the destination.
    publish = os.rename if sys.platform == 'win32' else os.link
    with tempfile.TemporaryDirectory(prefix='.pending-', dir=output.parent) as tmp:
        image = Path(tmp) / 'image'
        image.write_bytes(raw)
        image.chmod(0o600)
        if metadata is not None:
            note = Path(tmp) / 'meta'
            note.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
            note.chmod(0o600)
            publish(note, sidecar)
        try:
            publish(image, output)
        except OSError:
            if metadata is not None:
                sidecar.unlink(missing_ok=True)
            raise


def save_generated_result(result, target, folder, name='穿搭照', metadata=None):
    """Only final outputs from this generation request may be auto-saved."""
    if target != 'desktop-local':
        return result
    image = result.get('image', '')
    match = re.fullmatch(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)', image)
    if not match:
        return {**result, 'saveError': '自动保存失败，请手动下载这张成片'}
    try:
        raw = base64.b64decode(match[2], validate=True)
        if not 0 < len(raw) <= 25_000_000:
            raise ValueError('invalid output')
        mime = 'png' if raw.startswith(b'\x89PNG\r\n\x1a\n') else 'jpeg' if raw.startswith(b'\xff\xd8') else 'webp' if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP' else None
        if mime != match[1]:
            raise ValueError('invalid image')
        safe = re.sub(r'[^\w\u4e00-\u9fff-]+', '-', str(name), flags=re.UNICODE).strip('-_')[:45] or '穿搭照'
        filename = time.strftime('%Y%m%d-%H%M%S') + '-' + safe + '-' + secrets.token_hex(6) + '.' + ('jpg' if mime == 'jpeg' else mime)
        if folder.is_symlink() or folder.resolve() != folder:
            raise ValueError('unsafe output directory')
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        output = folder / filename
        _publish_image(output, raw, None if metadata is None else {**metadata, 'title': str(name)[:120]})
        return {**result, 'savedTo': str(output), 'savedName': filename}
    except (OSError, ValueError):
        # The image remains usable even if disk saving fails. Never repeat generation.
        return {**result, 'saveError': '图片已生成，自动保存失败，请手动下载'}
