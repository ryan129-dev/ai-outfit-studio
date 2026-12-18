"""Build a reproducible user zip from an explicit, inspected set of bytes."""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "ai-outfit-studio/"
OUTPUT = ROOT / "dist" / "ai-outfit-studio.zip"
DOCS = ("README.md", "AGENTS.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "docs/usage.md")
LAUNCH = "启动衣见.sh"
RUNTIME = (
    LAUNCH, "start.py", "prototype/index.html", "prototype/studio.css", "prototype/studio.js",
    "prototype/photography_styles.json", "prototype/catalog.py", "prototype/jobs.py",
    "prototype/library.py", "prototype/provider.py", "prototype/server.py",
)

# The source distribution never includes a local starter catalog, even when present.
FILES = (*DOCS, *RUNTIME)

# Never print a match: CI logs are public.
_SECRET = re.compile(
    r"(?i)\b(?:sk-[\w-]{16,}|gh[pousr]_[\w-]{20,}|github_pat_[\w-]{20,}|"
    r"eyJ[\w-]+\.[\w-]+\.[\w-]+|Bearer\s+[A-Za-z0-9_.~+/-]{12,})"
    r"|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r"|\b(?:[a-z0-9_]*api[_-]?key|access_token|refresh_token|id_token|client_secret|"
    r"session_token|cookie|password)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_+/=.-]{8,}"
)
_LOCAL = re.compile(r"(?i)(?:/(?:Users|home|tmp|var/folders|Volumes)/|[a-z]:[/\\]+Users[/\\]+)")
_OLD = re.compile(
    r"(?i)\b878[01]\b|creative[-_]workspace|创作工作[台区]|创作台|/api/(?:workspace|outfit)/|"
    r"costumes-source|poses-source|thumb-cache|\.\./功能|\bauth\.json\b|(?<!\w)\.env\b"
)


def _check_link(path):
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        raise ValueError("发布路径不能是链接：" + path.name)


def _read(name):
    # Do not walk the checkout. In particular, never descend into data/ or .git/.
    path = ROOT
    for part in name.split("/"):
        path /= part
        _check_link(path)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("缺少文件或不是独立普通文件：" + name)
    content = path.read_bytes()
    if name.endswith((".py", ".sh", ".json", ".md", ".js", ".css", ".html")):
        content = content.replace(b"\r\n", b"\n")
    text = content.decode("utf-8")
    if not text.strip() or "\x00" in text:
        raise ValueError("发布文件内容无效：" + name)
    if _SECRET.search(text) or _LOCAL.search(text):
        raise ValueError("检测到疑似凭据或本机路径：" + name)
    if name not in DOCS and _OLD.search(text):
        raise ValueError("检测到旧工作台引用或直接访问凭据文件：" + name)
    return content


def snapshot():
    return {name: _read(name) for name in FILES}


def _mode(name):
    return stat.S_IFREG | (0o755 if name == LAUNCH else 0o644)


def verify(archive, source):
    """Reject extra entries, duplicate paths, executable surprises and stale packages."""
    _check_link(archive)
    with ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted(PREFIX + name for name in source):
            raise ValueError("压缩包文件列表与发布清单不符")
        for name, content in source.items():
            info = z.getinfo(PREFIX + name)
            if (info.external_attr >> 16 != _mode(name) or info.file_size != len(content)
                    or z.read(info) != content):
                raise ValueError("压缩包内容或权限不符：" + name)


def build():
    source = snapshot()
    _check_link(OUTPUT.parent)
    _check_link(OUTPUT)
    OUTPUT.parent.mkdir(exist_ok=True)
    # Keep an existing good archive intact if writing or verification fails.
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as tmp:
        path = Path(tmp) / OUTPUT.name
        with ZipFile(path, "w") as z:
            for name, content in source.items():
                info = ZipInfo(PREFIX + name)  # Stable timestamp, no source metadata.
                info.create_system = 3
                info.external_attr = _mode(name) << 16
                z.writestr(info, content, compress_type=ZIP_DEFLATED)
        verify(path, source)
        os.replace(path, OUTPUT)
    print(f"Verified {len(source)} files. SHA-256 {sha256(OUTPUT.read_bytes()).hexdigest()}")
    print(OUTPUT)


if __name__ == "__main__":
    build()
