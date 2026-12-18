"""Synthetic one-pixel references and an optional catalog for offline tests."""
import base64
import json
from unittest.mock import patch


PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
URI = 'data:image/png;base64,' + base64.b64encode(PNG).decode()


def isolate_catalog(case, catalog, root):
    """Point all lookups at a missing path next to the test's temporary data directory."""
    folder = root.parent / 'optional-kit'
    replacement = patch.object(catalog, '_STARTER', folder)
    replacement.start()
    case.addCleanup(replacement.stop)
    return folder


def install_kit(folder):
    rows = [
        dict(id='starter-coat', kind='garment', name='测试外套', text='合成衣物甲'),
        dict(id='starter-shirt', kind='garment', name='测试衬衣', text='合成衣物乙'),
        dict(id='starter-model-1', kind='model', name='虚构模特', text='成年模特，短发'),
    ]
    folder.mkdir()
    for row in rows:
        (folder / (row['id'] + '.png')).write_bytes(PNG)
    (folder / 'catalog.json').write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
