"""STAR-CCM+ 2612 python_gateway 内置 CFD 辅助函数集。

所有读取函数遵循无副作用与防御性原则：
- 仅返回有限 JSON 兼容的 dict / list / 标量，不把缺失或异常伪装成空值；
- 场函数按程序名/显示名先检查存在性，避免 `FieldFunctionManager.getFunction()` 静默创建派生函数；
- 物理量读写支持标量与向量、表达式定义与单位解析（通过 `sim.getUnitsManager()`）。
"""

import math


def _finite(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value if math.isfinite(float(value)) else None
    return value


def _java_class_name(obj):
    try:
        return str(obj.getClass().getName())
    except Exception:
        return type(obj).__name__


def _safe_str(reader, default=None):
    try:
        val = reader()
        return None if val is None else str(val)
    except Exception:
        return default


def _load_java_class(sim, fqcn):
    """通过注入的 macro.getJavaClass 或 sim 的类加载器获取 Java Class<?>，不依赖主机 JVM。"""
    injected_macro = globals().get('macro')
    if injected_macro is not None and hasattr(injected_macro, 'getJavaClass'):
        return injected_macro.getJavaClass(fqcn)
    return sim.getClass().getClassLoader().loadClass(fqcn)


def _get_manager(sim, fqcn, attr_name=None):
    """安全获取 Simulation 根管理器；支持 has(Class) 时不静默创建缺失管理器。"""
    if attr_name and hasattr(sim, attr_name):
        getter = getattr(sim, attr_name)
        if callable(getter):
            return getter()
    cls = _load_java_class(sim, fqcn)
    if hasattr(sim, 'has'):
        try:
            if not sim.has(cls):
                return None
        except Exception:
            pass
    return sim.get(cls)


def has_object(manager, name):
    """安全检查管理器中是否存在指定显示名称的对象，不触发静默创建。"""
    if manager is None or not isinstance(name, str) or not name:
        return False
    if hasattr(manager, 'hasObject'):
        try:
            return manager.hasObject(name) is not None
        except Exception:
            pass
    if hasattr(manager, 'getObjects'):
        try:
            for item in manager.getObjects():
                if _safe_str(item.getPresentationName) == name:
                    return True
        except Exception:
            return False
    return False


def find_object(manager, name):
    """按显示名称查找管理器中的现有对象；不存在时返回 None，不抛出或静默创建。"""
    if manager is None or not isinstance(name, str) or not name:
        return None
    if hasattr(manager, 'hasObject'):
        try:
            found = manager.hasObject(name)
            return found
        except Exception:
            pass
    if hasattr(manager, 'getObjects'):
        try:
            for item in manager.getObjects():
                if _safe_str(item.getPresentationName) == name:
                    return item
        except Exception:
            return None
    return None


def get_field_function(sim, name):
    """安全获取已有场函数（先按程序名 hasFunction、再按显示名 hasObject 检查）。

    避免直接调用 `FieldFunctionManager.getFunction(name)` 在缺失时静默创建派生场函数；
    找不到时返回 None。
    """
    if not isinstance(name, str) or not name:
        return None
    manager = sim.getFieldFunctionManager()
    if hasattr(manager, 'hasFunction'):
        try:
            if manager.hasFunction(name):
                return manager.getFunction(name)
        except Exception:
            pass
    if hasattr(manager, 'hasObject'):
        try:
            return manager.hasObject(name)
        except Exception:
            pass
    return None


def _resolve_units(sim_or_quantity, unit):
    """把单位名称字符串或已有 Units 对象解析为 STAR Units 实例。"""
    if unit is None:
        return None
    if not isinstance(unit, str):
        return unit
    sim = sim_or_quantity
    if not hasattr(sim, 'getUnitsManager'):
        if hasattr(sim_or_quantity, 'getSimulation'):
            sim = sim_or_quantity.getSimulation()
        else:
            sim = globals().get('sim')
    if sim is None or not hasattr(sim, 'getUnitsManager'):
        raise ValueError(f'Cannot resolve unit {unit!r}: UnitsManager unavailable; pass Units object or sim')
    units_mgr = sim.getUnitsManager()
    resolved = find_object(units_mgr, unit)
    if resolved is None:
        raise ValueError(f'Unit not found in UnitsManager: {unit!r}')
    return resolved


def read_quantity(quantity):
    """读取标量或向量物理量的定义、表达式标志、数值与单位；局部不可用字段显式省略或标错。"""
    if quantity is None:
        return {'status': 'unavailable', 'reason': 'quantity_is_none'}
    data = {'status': 'ok', 'java_class': _java_class_name(quantity)}
    errors = {}
    if hasattr(quantity, 'getDefinition'):
        try:
            data['definition'] = str(quantity.getDefinition())
        except Exception as exc:
            errors['definition'] = f'{type(exc).__name__}: {exc}'
    if hasattr(quantity, 'getIsExpression'):
        try:
            data['is_expression'] = bool(quantity.getIsExpression())
        except Exception as exc:
            errors['is_expression'] = f'{type(exc).__name__}: {exc}'
    if hasattr(quantity, 'getUnits'):
        try:
            units = quantity.getUnits()
            data['unit'] = None if units is None else _safe_str(units.getPresentationName)
        except Exception as exc:
            errors['unit'] = f'{type(exc).__name__}: {exc}'
    # 标量物理量
    if hasattr(quantity, 'getRawValue'):
        try:
            data['raw_value'] = _finite(float(quantity.getRawValue()))
        except Exception as exc:
            errors['raw_value'] = f'{type(exc).__name__}: {exc}'
    if hasattr(quantity, 'getSIValue'):
        try:
            data['si_value'] = _finite(float(quantity.getSIValue()))
        except Exception as exc:
            errors['si_value'] = f'{type(exc).__name__}: {exc}'
    # 向量物理量（优先 getRawVector / getSIVector）
    if hasattr(quantity, 'getRawVector'):
        try:
            vec = quantity.getRawVector()
            data['raw_vector'] = [_finite(float(x)) for x in vec]
        except Exception as exc:
            errors['raw_vector'] = f'{type(exc).__name__}: {exc}'
    if hasattr(quantity, 'getSIVector'):
        try:
            vec = quantity.getSIVector()
            data['si_vector'] = [_finite(float(x)) for x in vec]
        except Exception as exc:
            errors['si_vector'] = f'{type(exc).__name__}: {exc}'
    if errors:
        data['status'] = 'partial'
        data['errors'] = errors
    return data


def set_quantity(quantity, value, unit=None, *, sim=None):
    """设置标量数值或 3 分量向量数值，并可选设置单位，随后回读当前状态。"""
    if quantity is None:
        raise ValueError('quantity must not be None')
    units_obj = _resolve_units(sim if sim is not None else quantity, unit) if unit is not None else None
    if isinstance(value, (list, tuple)):
        if len(value) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) for v in value):
            raise ValueError('Vector quantity value must contain 3 finite numbers')
        c0, c1, c2 = float(value[0]), float(value[1]), float(value[2])
        if units_obj is not None:
            if hasattr(quantity, 'setComponentsAndUnits'):
                quantity.setComponentsAndUnits(c0, c1, c2, units_obj)
            else:
                quantity.setUnits(units_obj)
                quantity.setComponents(c0, c1, c2)
        else:
            quantity.setComponents(c0, c1, c2)
    else:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError('Scalar quantity value must be a finite number')
        num = float(value)
        if units_obj is not None:
            if hasattr(quantity, 'setValueAndUnits'):
                quantity.setValueAndUnits(num, units_obj)
            else:
                quantity.setUnits(units_obj)
                quantity.setValue(num)
        else:
            quantity.setValue(num)
    return read_quantity(quantity)


def set_definition(quantity, definition, unit=None, *, sim=None):
    """设置物理量表达式或常量定义（带单位表达式请使用 `<1 deg>` 语法），并可选设单位后回读。"""
    if quantity is None:
        raise ValueError('quantity must not be None')
    if not isinstance(definition, str) or not definition.strip():
        raise ValueError('definition must be non-empty text')
    if unit is not None:
        units_obj = _resolve_units(sim if sim is not None else quantity, unit)
        quantity.setUnits(units_obj)
    quantity.setDefinition(definition)
    return read_quantity(quantity)


def summarize_regions(sim):
    """汇总全部区域及其类型、绑定物理连续体和边界列表（只读）。"""
    manager = sim.getRegionManager()
    regions = manager.getRegions() if hasattr(manager, 'getRegions') else manager.getObjects()
    summary = []
    for region in regions:
        item = {
            'name': _safe_str(region.getPresentationName),
            'java_class': _java_class_name(region),
            'region_type': _safe_str(lambda r=region: r.getRegionType().getPresentationName()),
            'physics_continuum': _safe_str(lambda r=region: (
                r.getPhysicsContinuum().getPresentationName() if r.getPhysicsContinuum() is not None else None
            )),
            'boundaries': [],
        }
        try:
            bm = region.getBoundaryManager()
            bnds = bm.getBoundaries() if hasattr(bm, 'getBoundaries') else bm.getObjects()
            for boundary in bnds:
                item['boundaries'].append({
                    'name': _safe_str(boundary.getPresentationName),
                    'java_class': _java_class_name(boundary),
                    'boundary_type': _safe_str(lambda b=boundary: b.getBoundaryType().getPresentationName()),
                })
        except Exception as exc:
            item['boundaries_error'] = f'{type(exc).__name__}: {exc}'
        summary.append(item)
    return summary


def summarize_continua(sim):
    """汇总全部物理/网格连续体的名称、类型及已启用模型列表（只读）。"""
    manager = sim.getContinuumManager()
    continua = manager.getObjects()
    summary = []
    for continuum in continua:
        item = {
            'name': _safe_str(continuum.getPresentationName),
            'java_class': _java_class_name(continuum),
            'models': [],
        }
        try:
            mm = continuum.getModelManager()
            models = mm.getObjects() if hasattr(mm, 'getObjects') else []
            item['models'] = [_safe_str(m.getPresentationName) for m in models]
        except Exception as exc:
            item['models_error'] = f'{type(exc).__name__}: {exc}'
        summary.append(item)
    return summary


def summarize_reports(sim):
    """汇总全部报告的名称、Java 类及当前数值与单位（只读，不强制求值失败抛出）。"""
    manager = sim.getReportManager()
    summary = []
    for report in manager.getObjects():
        item = {
            'name': _safe_str(report.getPresentationName),
            'java_class': _java_class_name(report),
        }
        if hasattr(report, 'getUnits'):
            item['unit'] = _safe_str(lambda r=report: r.getUnits().getPresentationName() if r.getUnits() is not None else None)
        if hasattr(report, 'getReportMonitorValue'):
            try:
                raw = float(report.getReportMonitorValue())
                item['value'] = raw if math.isfinite(raw) else None
                item['value_status'] = 'ok' if math.isfinite(raw) else 'non_finite'
            except Exception as exc:
                item['value_status'] = 'error'
                item['value_error'] = f'{type(exc).__name__}: {exc}'
        summary.append(item)
    return summary


def summarize_monitors(sim):
    """汇总全部监视器的名称与 Java 类（只读）。"""
    manager = sim.getMonitorManager()
    return [
        {
            'name': _safe_str(monitor.getPresentationName),
            'java_class': _java_class_name(monitor),
        }
        for monitor in manager.getObjects()
    ]


def list_parameters(sim):
    """汇总全局参数名称、Java 类及可读取的物理量定义/数值/单位（只读）。"""
    manager = _get_manager(sim, 'star.common.GlobalParameterManager', attr_name='getGlobalParameterManager')
    if manager is None:
        return []
    items = []
    for param in manager.getObjects():
        entry = {
            'name': _safe_str(param.getPresentationName),
            'java_class': _java_class_name(param),
        }
        if hasattr(param, 'getQuantity'):
            try:
                entry['quantity'] = read_quantity(param.getQuantity())
            except Exception as exc:
                entry['quantity_error'] = f'{type(exc).__name__}: {exc}'
        elif hasattr(param, 'getDefinition'):
            entry['definition'] = _safe_str(param.getDefinition)
        items.append(entry)
    return items


def autosave_status(sim):
    """只读检查自动保存配置（file sets、batch、mesh、checkpoint），不改动任何设置。"""
    auto = sim.getSimulationIterator().getAutoSave()
    sets = []
    scheduled = False
    for file_set in auto.getAutoSaveFileSetManager().getObjects():
        enabled = bool(file_set.getStarUpdate().getEnabled())
        scheduled = scheduled or enabled
        sets.append({'name': _safe_str(file_set.getPresentationName), 'enabled': enabled})
    batch = bool(auto.getAutoSaveBatch())
    mesh = bool(auto.getAutoSaveMesh())
    checkpoint = bool(auto.getCheckpoint())
    return {
        'file_sets': sets,
        'scheduled_enabled': scheduled,
        'batch_enabled': batch,
        'after_volume_mesh_enabled': mesh,
        'after_next_step_enabled': checkpoint,
        'any_enabled': scheduled or batch or mesh or checkpoint,
    }
