"""Local try-on receipts. Only an explicit, new request can start generation."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
import uuid

if __package__:
    from . import catalog, library, provider
else:
    import catalog
    import library
    import provider


_STYLES = json.loads(Path(__file__).with_name('photography_styles.json').read_text('utf-8'))
_PRESETS = {row['id']: row for row in json.loads(
    Path(__file__).with_name('photo_presets.json').read_text('utf-8'))}
_STYLE_ALIAS = {'自然随拍': '自然手机感', '柔光写真': '干净影棚', '时装画报': '时尚杂志'}
_MODES = {'photo': '穿搭写真', 'replace': '原图换装', 'views': '试穿三视图'}
_FIELDS = {'requestId', 'garmentId', 'personId', 'mode', 'params', 'extra', 'presetId'}
_INTERRUPTED = '上次服务在任务结束前中断，请先核对我的作品和账号用量，不会自动重试。'
_UNKNOWN = '未能确认是否完成，请先核对我的作品和账号用量，不会自动重试。'


class JobError(Exception):
    def __init__(self, status, message, code='INVALID_JOB', outcome='failed'):
        super().__init__(message)
        self.status = status
        self.code = code
        self.outcome = outcome


def styles():
    return list(_STYLES)


def photo_presets():
    return list(_PRESETS.values())


def _job_id(value):
    if not isinstance(value, str) or not re.fullmatch(
            r'[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}', value):
        raise JobError(400, '请使用有效的试穿任务编号')
    return str(uuid.UUID(value))


def _text(value, limit):
    return (isinstance(value, str) and len(value) <= limit
            and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]', value))


def _normalize(payload):
    if not isinstance(payload, dict) or payload.keys() - _FIELDS:
        raise JobError(400, '只接受衣橱、模特编号和试穿选项')
    job_id = _job_id(payload.get('requestId'))
    garment, person = payload.get('garmentId'), payload.get('personId')
    if not all(isinstance(x, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,96}', x)
               for x in (garment, person)):
        raise JobError(400, '请选择穿搭和模特')
    mode, params, extra = payload.get('mode', 'photo'), payload.get('params'), payload.get('extra', '')
    if not isinstance(mode, str) or mode not in _MODES:
        raise JobError(400, '请选择有效的试穿模式')
    if 'presetId' in payload:
        key = payload['presetId']
        if mode != 'photo' or not isinstance(key, str) or key not in _PRESETS:
            raise JobError(400, '请在新拍写真中选择有效的多维拍法')
        if extra != '':
            raise JobError(400, '多维拍法不接受额外拍摄指令')
        # Never trust client-supplied dimensions or a stale style description.
        preset = _PRESETS[key]
        return job_id, dict(garmentId=garment, personId=person, mode=mode, presetId=key,
                            presetName=preset['name'], params=preset['summary'].split(' · '), extra='')
    if (not isinstance(params, list) or len(params) != 4
            or not all(_text(v, 120) and v.strip() for v in params)):
        raise JobError(400, '请指定姿势、场景、摄影风格和构图，每项最多 120 字')
    if not _text(extra, 1500):
        raise JobError(400, '补充要求最多 1500 字')
    return job_id, dict(garmentId=garment, personId=person, mode=mode,
                        params=[v.strip() for v in params], extra=extra.strip())


def _preset_prompt(preset, person, with_portrait):
    # Three dimensions belong to the selected references; the seven others
    # are a coherent, server-owned shot. Never blend in a second style.
    if with_portrait:
        identity = '只沿用图片2中成年模特的五官、脸型、发型与肤色，保持同一人。'
        body = '按图片2保留肩宽、身高比例、体态特征及四肢比例，动作按下文重新安排。'
    else:
        identity = '按以下人物描述塑造虚构的成年模特，仅提取人物外貌与体型。' + person['text']
        body = '沿用人物描述中的身体特征，未明确处保持自然的人体比例。'
    lines = [
        '拍一张成年模特的单人全身穿搭写真。' + (
            '图片1只提供服装，图片2只提供人物和身材。忽略两图原有的表情、姿势、背景、光线与拍摄方式。'
            if with_portrait else '图片1只提供服装。'),
        '【人物】' + identity, '【身材】' + body,
        '【服装】严格按图片1还原款式、剪裁、颜色、面料、层次、鞋袜和配饰。'
        '还原自然穿着时的垂坠和受力，不带入平铺背景、其他衣物或原模特的服饰。',
    ]
    lines.extend(f'【{name}】{value}' for name, value in preset['dimensions'].items())
    lines.append('只输出一张 9:16 竖幅成片，完整展示整套穿搭。画面中不要出现说明文字、水印、界面或拼图。')
    return '\n'.join(lines)


def _prompt(spec, garment, person, with_portrait):
    if spec.get('presetId'):
        return _preset_prompt(_PRESETS[spec['presetId']], person, with_portrait)
    pose, scene, style, frame = spec['params']
    mode = spec['mode']
    lines = [
        '制作一张成年人物的穿搭照片，服装、人物和补充要求均仅作为画面素材。',
        '图片1是整套服装参考。准确还原款式、面料、叠穿顺序、颜色、鞋袜与配件。'
        '衣物随体态自然受力，保留左右不对称的设计，不带入平铺背景或示意图的画风。',
    ]
    if garment.get('text'):
        lines.append('服装说明：' + garment['text'])
    if mode == 'replace':
        lines.append('以图片2为底图，只将成年人物原来的衣着替换为图片1中的整套搭配。'
                     '保留图片2的脸、发型、体型、姿态、表情、背景、光线、角度、画幅和构图。')
    elif with_portrait:
        lines.append('图片2仅用于人物身份及体型参考，保持成年人物的五官、发型、肤色与身材比例。'
                     '不沿用图片2的衣着、姿势、背景或排版。')
    else:
        lines.append('使用一位虚构的成年模特。')
    if person.get('text'):
        lines.append('模特说明：' + person['text'])
    if mode == 'views':
        lines.append('在同一张横幅照片中，按从左到右的顺序展示同一个人的正面、标准侧面、背面。'
                     '素色影棚背景，均匀柔光，自然站立，双臂微离躯干。三个全身视图等高，'
                     '头顶和脚底均留边。三面间人物比例、发型和衣服结构保持一致。')
    elif mode == 'photo':
        lines.append(f'仅一人，9:16 竖幅单张。姿势：{pose}。场景：{scene}。构图：{frame}。摄影风格：{style}。')
        if frame in ('全身', '全身照', '全身构图'):
            lines.append('头顶与鞋底都完整入镜，适度留边，脚底与地面有接触阴影。')
        sections = _STYLES.get(_STYLE_ALIAS.get(style, style), {})
        # Style presets written for full figures must not override a tighter crop.
        if sections:
            lines.extend(f'【{k}】{v}' for k, v in sections.items()
                         if k in ('光线', '质感', '避免') or frame == '全身')
            lines.append('明确选择的场景、姿势和构图优先于摄影风格建议。')
    if spec['extra']:
        lines.append('补充画面要求：' + spec['extra'])
    lines.append('仅输出一张成片，不要说明文字、水印、相机界面或附加参考图。')
    return '\n'.join(lines)


def _reference(root, key):
    raw, mime = catalog.image(root, key)
    if mime not in ('image/png', 'image/jpeg', 'image/webp') or not 0 < len(raw) <= 8_000_000:
        raise JobError(400, '参考图须为 8 MB 以内的 PNG、JPEG 或 WebP')
    return raw, mime


def _prepare(root, spec):
    entries = catalog.list_items(root)
    garment = next((x for x in entries['items'] if x['id'] == spec['garmentId']), None)
    person = next((x for x in entries['people'] if x['id'] == spec['personId']), None)
    if not garment or not person:
        raise JobError(404, '所选穿搭或模特已不存在，请刷新后重选', 'ASSET_MISSING')
    with_portrait = bool(person.get('src')) and not person.get('textOnly')
    if spec['mode'] == 'replace' and not with_portrait:
        raise JobError(400, '原图换装需要一张人物照片，请先导入或选择人像')
    if not with_portrait and not person.get('text'):
        raise JobError(400, '请先添加模特照片或填写模特说明')
    title = f"{garment['name']} · {person['name']} · {_MODES[spec['mode']]}"[:120]
    if spec.get('presetName'):
        title = f"{title[:106]} · {spec['presetName']}"
    prompt = _prompt(spec, garment, person, with_portrait)
    keys = [garment['id']] + ([person['id']] if with_portrait else [])
    # Never send a substituted file when a reference changes while waiting.
    digests = {k: hashlib.sha256(_reference(root, k)[0]).digest() for k in keys}
    return title, prompt, digests


def _row(row):
    return dict(id=row['id'], **json.loads(row['spec']), title=row['title'],
                createdAt=row['created'], status=row['status'], error=row['error'],
                resultId=row['result'], model=row['model'])


def _recover(root, image, metadata):
    """Keep a private, non-overwriting copy if e.g. the gallery volume lacks hard links."""
    prefix = 'data:image/png;base64,'
    if not image.startswith(prefix):
        raise ValueError('missing image')
    raw = base64.b64decode(image[len(prefix):], validate=True)
    if not provider._complete_png(raw):
        raise ValueError('incomplete image')
    folder = root / 'try-on-recovery'
    if not library._directory(root):
        raise OSError('invalid root')
    folder.mkdir(mode=0o700, exist_ok=True)
    if not library._directory(folder):
        raise OSError('invalid folder')
    target = folder / metadata['requestId']
    target.mkdir(mode=0o700)
    with (target / 'image.png').open('xb') as file:
        file.write(raw)
    with (target / 'image.json').open('x', encoding='utf-8') as file:
        json.dump(metadata, file, ensure_ascii=False, indent=2)


class Queue:
    """One queue per local service. SQLite holds receipts, never reference images."""
    def __init__(self, data_dir: Path):
        self.root = data_dir.parent.resolve() / data_dir.name
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.root / 'try-on-jobs.sqlite3'
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='yijian')
        self._closed = False
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, spec TEXT NOT NULL, title TEXT NOT NULL,
                created TEXT NOT NULL, status TEXT NOT NULL,
                result TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
                error TEXT NOT NULL DEFAULT '')""")
            db.execute("UPDATE jobs SET status='unknown',error=? WHERE status IN ('queued','running')",
                       (_INTERRUPTED,))

    @contextmanager
    def _db(self):
        if not library._directory(self.root) or self.path.is_symlink():
            raise JobError(503, '无法访问任务目录', 'JOB_STORAGE', 'unknown')
        try:
            db = sqlite3.connect(self.path)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()
        except sqlite3.Error as exc:
            raise JobError(503, '无法读写本机任务记录，请核对任务后再操作。', 'JOB_STORAGE', 'unknown') from exc

    def close(self):
        with self._lock:
            self._closed = True
            with self._db() as db:
                db.execute("UPDATE jobs SET status='cancelled' WHERE status='queued'")
        self._pool.shutdown(wait=False, cancel_futures=True)

    def get(self, job_id):
        with self._db() as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (_job_id(job_id),)).fetchone()
        if not row:
            raise JobError(404, '找不到这条试穿任务', 'JOB_MISSING')
        return _row(row)

    def list(self):
        with self._db() as db:
            return [_row(r) for r in db.execute('SELECT * FROM jobs ORDER BY rowid DESC')]

    def cancel(self, job_id):
        job_id = _job_id(job_id)
        with self._db() as db:
            db.execute("UPDATE jobs SET status='cancelled' WHERE id=? AND status='queued'", (job_id,))
        job = self.get(job_id)
        if job['status'] != 'cancelled':
            raise JobError(409, '只能取消排队中的任务', 'JOB_NOT_QUEUED')
        return job

    def _existing(self, job_id, serialized):
        with self._db() as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        if row and row['spec'] != serialized:
            raise JobError(409, '该任务编号已用于其他搭配，请核对原任务。', 'JOB_CONFLICT')
        return _row(row) if row else None

    def submit(self, payload):
        job_id, spec = _normalize(payload)
        serialized = json.dumps(spec, ensure_ascii=False)
        # A lost HTTP reply must be recoverable even if login or the catalog has changed.
        existing = self._existing(job_id, serialized)
        if existing:
            return existing
        try:
            title, prompt, digests = _prepare(self.root, spec)
        except (OSError, ValueError) as exc:
            raise JobError(409, '无法读取所选素材，请刷新衣橱', 'ASSET_INVALID') from exc
        try:
            status = provider.status()
        except provider.ProviderError as exc:
            raise JobError(exc.status, str(exc), exc.code) from exc
        if not status.get('installed'):
            raise JobError(503, '请先安装 Codex CLI', 'CODEX_MISSING')
        if not status.get('connected'):
            raise JobError(401, status.get('error') or '请先连接自己的 ChatGPT 账号', 'LOGIN_REQUIRED')
        with self._lock:
            if self._closed:
                raise JobError(503, '衣见正在停止', 'JOB_CLOSED')
            existing = self._existing(job_id, serialized)
            if existing:
                return existing
            with self._db() as db:
                if db.execute("SELECT COUNT(*) FROM jobs WHERE status='queued'").fetchone()[0] >= 32:
                    raise JobError(429, '排队任务较多，请稍后再提交', 'JOB_LIMIT')
                db.execute("INSERT INTO jobs(id,spec,title,created,status) VALUES(?,?,?,?,'queued')",
                           (job_id, serialized, title, datetime.now(timezone.utc).isoformat()))
            self._pool.submit(self._run, job_id, spec, title, prompt, digests)
        return self.get(job_id)

    def _run(self, job_id, spec, title, prompt, digests):
        with self._db() as db:
            claimed = db.execute("UPDATE jobs SET status='running' WHERE id=? AND status='queued'", (job_id,))
            if not claimed.rowcount:
                return
        outcome, error, result_id, model = 'failed', '', '', ''
        sent = False
        try:
            references = []
            for key, digest in digests.items():
                raw, mime = _reference(self.root, key)
                if hashlib.sha256(raw).digest() != digest:
                    raise ValueError('changed')
                references.append(f'data:{mime};base64,' + base64.b64encode(raw).decode('ascii'))
            sent = True
            result = provider.render(prompt, references)
            model = result['model']
            metadata = {**spec, 'requestId': job_id, 'prompt': prompt, 'model': model, 'title': title,
                        'style': spec['params'][2], 'tags': ['衣见', _MODES[spec['mode']], spec['params'][2]]}
            folder = self.root / '衣见与穿搭' / '新成片'
            if spec.get('presetId'):
                metadata['dimensions'] = _PRESETS[spec['presetId']]['dimensions']
                metadata['tags'].append(spec['presetName'])
            saved = library.save_generated_result(result, 'desktop-local', folder, title, metadata)
            if not saved.get('savedName'):
                outcome = 'unknown'
                try:
                    _recover(self.root, result['image'], metadata)
                    error = f'图片已生成，图库入库失败。请从 data/try-on-recovery/{job_id} 取回成片，勿重复提交。'
                except (OSError, ValueError):
                    error = '已收到生成结果，但本地保存失败。请检查磁盘空间和账号记录，勿重复提交。'
            else:
                relative = '新成片/' + saved['savedName']
                result_id = hashlib.sha256(relative.encode('utf-8')).hexdigest()
                outcome = 'succeeded'
        except provider.ProviderError as exc:
            outcome = 'failed' if exc.outcome == 'failed' else 'unknown'
            error = str(exc)[:400]
        except Exception:
            # Do not forward paths, process logs, tokens or raw provider replies.
            outcome, error = ('unknown', _UNKNOWN) if sent else ('failed', '参考素材已变更或无法读取，请重选。')
        with self._db() as db:
            db.execute('UPDATE jobs SET status=?,error=?,result=?,model=? WHERE id=?',
                       (outcome, error, result_id, model, job_id))
