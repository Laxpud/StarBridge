"""为 python_gateway 准备、校验并冻结可复用的内置与项目 Python 辅助模块。

辅助模块源码在派发前读取、按 UTF-8 解码、计算 SHA-256 摘要并通过 Python 语法编译检查，
完整冻结进请求清单并参与 request_id 指纹计算；工作进程直接执行冻结源码，不重读磁盘。
"""

import hashlib
import keyword
import os
from pathlib import Path
import re
import stat


BUILTIN_HELPERS = ('cfd',)
MAX_HELPERS = 16
MAX_HELPER_BYTES = 256 * 1024
HELPER_NAME = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}\Z')
_FROZEN_KEYS = frozenset({'name', 'kind', 'filename', 'sha256', 'source'})


def builtin_helper_path(name):
    """定位随包交付的内置 Python 辅助模块源码。"""
    if name not in BUILTIN_HELPERS:
        raise ValueError(f'Unknown built-in helper: {name!r}; available: {", ".join(BUILTIN_HELPERS)}')
    return (Path(__file__).resolve().parents[1] / 'helpers' / f'{name}.py').resolve()


def _valid_name(name):
    if not isinstance(name, str) or HELPER_NAME.fullmatch(name) is None or keyword.iskeyword(name):
        raise ValueError(f'Invalid Python helper module name: {name!r}')


def _read_regular_utf8(path):
    """按字节上限读取常规 UTF-8 文件，拒绝目录、设备或超大文件。"""
    try:
        with path.open('rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f'Python helper must be a regular file: {path}')
            if info.st_size > MAX_HELPER_BYTES:
                raise ValueError(f'Python helper exceeds {MAX_HELPER_BYTES} bytes: {path}')
            raw = stream.read(MAX_HELPER_BYTES + 1)
    except OSError as error:
        raise ValueError(f'Cannot read Python helper {path}: {error}') from error
    if len(raw) > MAX_HELPER_BYTES:
        raise ValueError(f'Python helper exceeds {MAX_HELPER_BYTES} bytes: {path}')
    try:
        source = raw.decode('utf-8')
    except UnicodeDecodeError as error:
        raise ValueError(f'Python helper must be valid UTF-8 ({path}): {error}') from error
    return raw, source


def _check_syntax(name, source, filename):
    try:
        return compile(source, filename, 'exec', dont_inherit=True)
    except (SyntaxError, ValueError, OverflowError, RecursionError) as error:
        raise ValueError(f'Cannot compile Python helper {name}: {error}') from error


def prepare_helpers(specs):
    """将内置名称或项目绝对 .py 路径冻结为确定性辅助模块清单，并提前做语法检查。"""
    if specs is None or specs == []:
        return []
    if not isinstance(specs, list) or len(specs) > MAX_HELPERS:
        raise ValueError(f'helpers must be a list of at most {MAX_HELPERS} helper names or absolute .py paths')
    frozen = []
    seen_names = set()
    for spec in specs:
        if not isinstance(spec, str) or not spec.strip():
            raise ValueError('Each helper entry must be a non-empty built-in name or absolute .py file path')
        if spec in BUILTIN_HELPERS:
            name = spec
            kind = 'builtin'
            path = builtin_helper_path(name)
            filename = f'<helper:{name}>'
        else:
            path = Path(spec)
            if not path.is_absolute() or path.suffix != '.py':
                raise ValueError(
                    f'Unknown built-in helper or invalid file path {spec!r}; '
                    f'use one of {list(BUILTIN_HELPERS)} or an absolute .py file path')
            resolved = path.resolve()
            name = resolved.stem
            _valid_name(name)
            kind = 'file'
            path = resolved
            filename = str(resolved)
        if name in seen_names:
            raise ValueError(f'Duplicate Python helper module name: {name!r}')
        seen_names.add(name)
        raw, source = _read_regular_utf8(path)
        _check_syntax(name, source, filename)
        frozen.append({
            'name': name,
            'kind': kind,
            'filename': filename,
            'sha256': hashlib.sha256(raw).hexdigest(),
            'source': source,
        })
    return frozen


def validate_frozen_helpers(helpers):
    """在工作进程端重新校验已冻结的辅助模块摘要与结构，不重读磁盘。"""
    if helpers is None or helpers == []:
        return []
    if not isinstance(helpers, list) or len(helpers) > MAX_HELPERS:
        raise ValueError(f'Frozen helpers must contain at most {MAX_HELPERS} entries')
    seen_names = set()
    validated = []
    for item in helpers:
        if not isinstance(item, dict) or set(item) != _FROZEN_KEYS:
            raise ValueError('Invalid frozen Python helper entry')
        name = item['name']
        _valid_name(name)
        if name in seen_names:
            raise ValueError(f'Duplicate frozen Python helper module name: {name!r}')
        seen_names.add(name)
        if item['kind'] not in ('builtin', 'file'):
            raise ValueError(f'Invalid frozen helper kind: {item["kind"]!r}')
        if not isinstance(item['filename'], str) or not item['filename']:
            raise ValueError('Frozen helper filename must be non-empty text')
        if not isinstance(item['source'], str):
            raise ValueError('Frozen helper source must be text')
        raw = item['source'].encode('utf-8')
        if len(raw) > MAX_HELPER_BYTES:
            raise ValueError(f'Frozen helper {name} exceeds {MAX_HELPER_BYTES} bytes')
        digest = hashlib.sha256(raw).hexdigest()
        if item['sha256'] != digest:
            raise ValueError(f'Frozen helper {name} digest mismatch')
        validated.append(dict(item))
    return validated


def compile_frozen_helpers(helpers):
    """用当前解释器编译全部已冻结辅助模块，返回 (name, filename, code_obj) 列表。"""
    compiled = []
    for item in validate_frozen_helpers(helpers):
        compiled.append((item['name'], item['filename'],
                         _check_syntax(item['name'], item['source'], item['filename'])))
    return compiled
