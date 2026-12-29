"""提供安装内 JDK 定位、javac 编译隔离与 JSON 到 Java 字面量转换。"""

from functools import lru_cache
import fcntl
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from starbridge.core.session_store import runtime_root


# 编译缓存必须包含隔离策略；旧的仅使用 -proc:none 的产物不能冒充已隔绝 classpath 插件。
_JAVAC_ISOLATION_POLICY = 'private_empty_processorpath_v1'


def java_literal(value):
    """将已解析 JSON 转成显式 Java 容器字面量；字符串转义后才进入宏源码。"""
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=True)
    if isinstance(value, int):
        if not -(2 ** 63) <= value < 2 ** 63:
            raise ValueError('Request integers must fit in a signed 64-bit value')
        return 'Long.valueOf(' + json.dumps(str(value)) + ')'
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError('Request numbers must be finite')
        return 'Double.valueOf(' + json.dumps(str(value)) + ')'
    if isinstance(value, list):
        # 显式 Object[] 防止单个 null 被 Java 解释为整个 varargs 数组，确保 [null] 仍是一项列表。
        return 'java.util.Arrays.asList(new Object[]{' + ','.join(java_literal(v) for v in value) + '})'
    if isinstance(value, dict):
        pairs = [java_literal(item) for pair in value.items() for item in pair]
        return 'fields(' + ','.join(pairs) + ')'
    raise ValueError(f'Unsupported request value type: {type(value).__name__}')


@lru_cache(maxsize=8)
def _source(path, modified, size):
    """源码仅在文件元数据变化时重读；参数中的时间和大小用于缓存失效。"""
    return Path(path).read_text()


def source_text(path):
    """取得当前发行源码，源码开发时修改文件也会自动换用新内容。"""
    info = path.stat()
    return _source(str(path), info.st_mtime_ns, info.st_size)


@lru_cache(maxsize=8)
def _installation(executable):
    """只使用所选安装内的库和附带 JDK，不自动切换到其他 STAR 安装。"""
    for parent in Path(executable).parents:
        libraries = parent / 'star' / 'lib' / 'java'
        if libraries.is_dir():
            compilers = sorted(parent.parent.glob('jdk/**/bin/javac'))
            if len(compilers) == 1:
                return parent, compilers[0], tuple(sorted(libraries.rglob('*.jar')))
            return None
    return None


def _run_javac(compiler, arguments, directory, timeout, *, env=None):
    """编译显式源码，保留普通依赖查找，但不从编译 classpath 自动加载编译扩展。

    JDK 21 的 -proc:none 只禁用注解处理，不阻止 javac 的 Plugin 服务发现及 autoStart。
    每次新建私有空 processorpath，使插件查找不再回退到包含用户 JAR 的 classpath；
    不复用源码、类输出或已有路径，编译结束即清理。JDK、启动环境及其父加载器仍受信任，
    此设置只隔绝编译 classpath 的插件通道，不是通用代码沙箱。
    """
    with tempfile.TemporaryDirectory(prefix='.empty-processorpath-', dir=directory) as processor_path:
        return subprocess.run([str(compiler), '-proc:none', '-processorpath', processor_path, *arguments],
                              capture_output=True, text=True, timeout=timeout, env=env)


def prune_runtime_cache(cutoff):
    """在没有活动会话时清理历史过期编译缓存目录。"""
    cache = runtime_root() / 'cache' / 'java'
    for marker in cache.glob('*/ready.json'):
        try:
            directory = marker.parent
            with (cache / (directory.name + '.lock')).open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if marker.stat().st_mtime < cutoff:
                    shutil.rmtree(directory)
        except OSError:
            continue
