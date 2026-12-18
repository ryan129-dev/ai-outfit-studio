"""Portable local wardrobe. Bundled examples are read-only. Edits live under data/."""
import base64
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time

_STARTER = Path(__file__).with_name("examples")
_ID = re.compile(r"[A-Za-z0-9_-]{1,96}")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_LINK = re.compile(r"/api/library/image/[A-Za-z0-9_-]{1,128}")
_INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]")
_MIMES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
_LIMIT = 8_000_000
_EDITABLE = {"name", "sub", "group", "text", "tones", "favorite"}
_LOCK = threading.RLock()


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("无效的素材编号")
    return value


def _safe(path):
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        raise OSError("不能访问链接目录或文件")
    return path


def _directory(path):
    _safe(path).mkdir(mode=0o700, exist_ok=True)
    return path


def _read(path):
    if not _safe(path).is_file():
        raise FileNotFoundError
    with path.open("rb") as stream:
        raw = stream.read(160001)
    if len(raw) > 160000:
        raise ValueError("素材说明过长")
    meta = json.loads(raw)
    if not isinstance(meta, dict):
        raise ValueError("素材说明无效")
    return meta


def _write(path, value):
    _safe(path)
    f = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    temp = Path(f.name)
    try:
        with f:
            json.dump(value, f, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _text(meta, key, limit):
    value = meta.get(key, "")
    if not isinstance(value, str) or len(value) > limit or _INVALID_TEXT.search(value):
        raise ValueError(f"请检查 {key}，最多 {limit} 字")
    return value.strip()


def _samples(value):
    if not isinstance(value, list):
        return []
    result = []
    for x in value[:12]:
        if not isinstance(x, dict):
            continue
        url, model, params = x.get("url"), x.get("modelId"), x.get("params")
        if (isinstance(url, str) and _LINK.fullmatch(url)
                and isinstance(model, str) and _ID.fullmatch(model)
                and isinstance(params, list) and len(params) == 4
                and all(isinstance(v, str) and len(v) <= 100 and not _INVALID_TEXT.search(v)
                        for v in params)
                and isinstance(x.get("title", ""), str) and not _INVALID_TEXT.search(x.get("title", ""))):
            result.append(dict(url=url, modelId=model, title=x.get("title", "")[:100], params=params))
    return result


def _row(key, meta, text_only=False):
    kind = meta.get("kind")
    if kind not in ("garment", "model"):
        raise ValueError("请选择服装或模特")
    name = _text(meta, "name", 120)
    if not name:
        raise ValueError("请填写名称")
    tones = meta.get("tones", [])
    if not (isinstance(tones, list) and len(tones) <= 8 and
            all(isinstance(x, str) and _COLOR.fullmatch(x) for x in tones)):
        raise ValueError("请使用六位十六进制色号")
    favorite = meta.get("favorite", False)
    order = meta.get("order", 0)
    if type(favorite) is not bool or type(order) is not int:
        raise ValueError("请检查收藏和排序")
    text = _text(meta, "text", 12000)
    if text_only and (kind != "model" or not text):
        raise ValueError("请填写文字模特的描述")
    return dict(id=key, kind=kind, name=name, text=text, sub=_text(meta, "sub", 180),
                group=_text(meta, "group", 48) or ("日常" if kind == "garment" else "我的模特"),
                tones=tones, favorite=favorite, order=order, textOnly=text_only,
                src="" if text_only and not key.startswith("starter-") else "/api/catalog/image/" + key,
                starter=key.startswith("starter-"),
                samples=_samples(meta.get("samples")))


def _sample_path(key, item):
    # Older local illustration kits use PNG icons for text-only models.
    ext = item.get("format", "png")
    if ext not in _MIMES:
        raise ValueError("示例格式无效")
    return _safe(_STARTER / (key + "." + ext))


def _builtin():
    # A missing example should never block the user's own closet.
    manifest = _STARTER / "catalog.json"
    if _STARTER.is_symlink() or manifest.is_symlink() or not manifest.is_file():
        return {}
    try:
        rows = json.loads(manifest.read_text(encoding="utf8"))
        result = {}
        for row in rows:
            key = _id(row["id"])
            path = _sample_path(key, row)
            if key.startswith("starter-") and not path.is_symlink() and path.is_file():
                result[key] = row
        return result
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return {}


def _base(root):
    return _safe(_safe(Path(root)) / "catalog")


def _writable_base(root):
    return _directory(_directory(Path(root)) / "catalog")


def _entry(base, key, builtins):
    key = _id(key)
    folder = _safe(base / key)
    if key.startswith("starter-"):
        if key not in builtins:
            raise FileNotFoundError
        path = _safe(folder / "item.json")
        patch = _read(path) if path.exists() else {}
        if patch.get("hidden") is True:
            raise FileNotFoundError
        item = builtins[key]
        row = _row(key, {**item, **{k: v for k, v in patch.items() if k in _EDITABLE}},
                   text_only=item["kind"] == "model" and item.get("textOnly") is not False)
        return row, _sample_path(key, item)
    meta = _read(folder / "item.json")
    if meta.get("kind") == "model" and meta.get("textOnly") is True:
        return _row(key, meta, text_only=True), None
    for ext in _MIMES:
        path = _safe(folder / ("image." + ext))
        if path.is_file():
            return _row(key, meta), path
    raise FileNotFoundError


def list_items(data_dir):
    """Show custom items first. A broken import should not hide the rest of the closet."""
    with _LOCK:
        base, builtins = _base(data_dir), _builtin()
        rows = []
        if base.is_dir():
            for folder in base.iterdir():
                if not _ID.fullmatch(folder.name) or folder.name.startswith("starter-"):
                    continue
                try:
                    row, _ = _entry(base, folder.name, builtins)
                    rows.append((row["order"], -folder.stat().st_mtime_ns, row))
                except (OSError, ValueError, RecursionError):
                    continue
        result = [r for _, _, r in sorted(rows, key=lambda row: row[:2])]
        for key in builtins:
            try:
                result.append(_entry(base, key, builtins)[0])
            except (OSError, ValueError, RecursionError):
                continue
        return {"items": [r for r in result if r["kind"] == "garment"],
                "people": [r for r in result if r["kind"] == "model"]}


def _format(raw):
    if (raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            and raw.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")
            and raw.find(b"IDAT", 33, -12) >= 0):
        return "png"
    if raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"):
        return "jpg"
    if (len(raw) > 20 and raw[:4] == b"RIFF" and raw[8:16] in (b"WEBPVP8 ", b"WEBPVP8L", b"WEBPVP8X")
            and int.from_bytes(raw[4:8], "little") + 8 == len(raw)):
        return "webp"
    raise ValueError("请使用完整的 PNG、JPEG 或 WebP 图片")


def image(data_dir, item_id):
    with _LOCK:
        _, path = _entry(_base(data_dir), item_id, _builtin())
        if path is None:
            raise FileNotFoundError
        with _safe(path).open("rb") as f:
            raw = f.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError("图片超过 8 MB")
        return raw, _MIMES[_format(raw)]


def _decode(url):
    if not isinstance(url, str) or len(url) > 10_666_710:
        raise ValueError("每张图片最多 8 MB")
    head, _, encoded = url.partition(",")
    raw = base64.b64decode(encoded, validate=True)
    if not 0 < len(raw) <= _LIMIT:
        raise ValueError("每张图片最多 8 MB")
    ext = _format(raw)
    if head != "data:" + _MIMES[ext] + ";base64":
        raise ValueError("请检查图片格式")
    return raw, ext


def _meta(row):
    return {key: row[key] for key in (*_EDITABLE, "kind", "order", "textOnly", "samples")}


def upload(data_dir, payload):
    if not isinstance(payload, dict) or payload.keys() - (_EDITABLE | {"kind", "image", "textOnly"}):
        raise ValueError("上传内容无效")
    key = secrets.token_hex(16)
    text_only = payload.get("kind") == "model" and payload.get("image", "") == ""
    if payload.get("textOnly", text_only) is not text_only:
        raise ValueError("请检查模特类型和图片")
    row = _row(key, payload, text_only)
    if not text_only:
        raw, ext = _decode(payload.get("image"))
    with _LOCK:
        base = _writable_base(data_dir)
        with tempfile.TemporaryDirectory(prefix=".upload-", dir=base) as tmp:
            folder = Path(tmp)
            target = folder / "new"
            target.mkdir(mode=0o700)
            if not text_only:
                (target / ("image." + ext)).write_bytes(raw)
            _write(target / "item.json", _meta(row))
            target.rename(base / key)
    return row


def update(data_dir, payload):
    if not isinstance(payload, dict) or payload.keys() - (_EDITABLE | {"id"}):
        raise ValueError("只能修改名称、说明、分类、色板和收藏")
    key = _id(payload.get("id"))
    with _LOCK:
        base = _base(data_dir)
        row, _ = _entry(base, key, _builtin())
        result = _row(key, {**row, **payload}, row["textOnly"])
        target = _directory(_writable_base(data_dir) / key)
        _write(target / "item.json", _meta(result))
        return result


def remove(data_dir, item_id):
    key = _id(item_id)
    with _LOCK:
        root, base = Path(data_dir), _base(data_dir)
        row, _ = _entry(base, key, _builtin())
        if row["starter"]:
            target = _directory(_writable_base(root) / key)
            _write(target / "item.json", {**_meta(row), "hidden": True})
        else:
            trash = _directory(root / "catalog-trash")
            (base / key).rename(trash / f"{key}-{time.time_ns()}")
        return {"id": key, "removed": True}
