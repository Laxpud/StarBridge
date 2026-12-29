"""提供严格 JSON 读取与类型精确比较；不将重复键、非有限数或布尔/整数混同处理。"""

import json
from pathlib import Path


def _object(pairs):
    """拒绝重复键，避免请求或记录字段被静默覆盖。"""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def _constant(value):
    """拒绝 JSON 标准之外的 NaN、Infinity 等数值常量。"""
    raise ValueError(f'Invalid JSON constant: {value}')


def read_json(path):
    """读取标准 UTF-8 JSON 文件，拒绝重复键与非有限数。"""
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=_object,
                      parse_constant=_constant)


def same_value(left, right):
    """按 JSON 类型比较值；数值允许 1 与 1.0 相等，布尔值不能冒充数值。"""
    if type(left) is bool or type(right) is bool:
        return type(left) is type(right) and left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same_value(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same_value(a, b) for a, b in zip(left, right))
    return left == right
