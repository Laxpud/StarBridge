"""为 CLI 与 MCP 提供统一的会话生命周期、通用宏/网关执行、离线资料和工作记忆服务。

每次调用返回状态封套；逐步执行状态、局部错误和恢复依据均保留，不能把调用结束当成任务完成。
"""

import inspect
import math
from pathlib import Path
import sys
from types import SimpleNamespace

from starbridge.bridge.runner import gateway_transport, session_bridge
from starbridge.bridge.runner.session_bridge import ModificationRejected
from .json_io import read_json
from .macros import ENGINES
from .session_store import new_session_directory, session_directory, public_session, session_supports_gateway
from .memory_safety import (MEMORY_WRITE_METHODS, MemorySensitiveDataError, ensure_safe_memory_data,
                            sensitive_data_rejection, memory_argument_rejection)


METHODS = (
    'get_contract', 'discover_installations', 'search_api', 'read_api',
    'search_guide', 'read_guide',
    'open_session', 'session_status', 'save_session', 'close_session', 'release_gateway',
    'execute_macro', 'get_execution', 'read_execution_artifact', 'reconcile_execution',
    'list_recipes', 'execute_recipe',
    'search_memory', 'get_memory', 'get_memory_evidence', 'record_memory', 'update_memory',
)


def _path(value, field):
    """将调用者明确给出的绝对路径规范化，避免 MCP 的工作目录决定目标算例。"""
    if not isinstance(value, str) or not value or not Path(value).is_absolute():
        raise ValueError(f'{field} must be an absolute path')
    return Path(value).resolve()


def _timeout(value):
    """拒绝布尔值、非有限数和非正超时；单位为秒。"""
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError('timeout must be positive and finite')
    return value


class Service:
    """无会话缓存的本机服务；每次读盘和 Bridge 锁共同维护当前会话身份。"""

    def call(self, method, arguments):
        """校验公开方法和参数后执行，区分确定拒绝、结果不确定及其他错误。

        uncertain 以 Bridge 写入的状态为依据，不根据异常文本猜测操作是否执行。
        即使 MCP 客户端断开，管理会话仍存在；恢复时必须先查询状态，不能重发修改。
        """
        memory_write = isinstance(method, str) and method in MEMORY_WRITE_METHODS
        try:
            # 记忆原始参数先检查，再做可能包含未知键名的签名/结构诊断。
            if memory_write:
                ensure_safe_memory_data(arguments)
            if method not in METHODS or not isinstance(arguments, dict):
                raise ValueError('Unknown service method or invalid arguments')
            operation = getattr(self, method)
            try:
                inspect.signature(operation).bind(**arguments)
            except TypeError as error:
                raise ValueError(str(error)) from error
            result = operation(**arguments)
            execution_status = result.get('execution', {}).get('status') if isinstance(result, dict) else None
            status = {'partial': 'partial', 'failed': 'error', 'uncertain': 'uncertain',
                      'rejected': 'rejected', 'running': 'busy'}.get(execution_status, 'ok')
            return {'status': status, 'result': result}
        except Exception as error:
            if isinstance(error, MemorySensitiveDataError):
                return sensitive_data_rejection(error)
            if memory_write and isinstance(error, ValueError):
                # 不将原始字段、枚举值或参数名拼入记忆写入的错误响应。
                return memory_argument_rejection()
            status = 'rejected' if isinstance(error, (ModificationRejected, ValueError)) else 'error'
            from .memory import (MemoryStoreError, MemoryConflictError, MemoryBusyError,
                                 MemoryPersistenceError, MemoryMigrationRequiredError)
            if isinstance(error, MemoryMigrationRequiredError):
                # 旧案例只能由调用者明确提炼后迁移；普通查询不返回旧正文或诱导读取证据。
                return {'status': 'rejected', 'error': {'type': type(error).__name__,
                            'message': 'Legacy mixed memories require explicit knowledge migration.' if memory_write else str(error)},
                        'migration': {'records': error.records[:20], 'total': len(error.records)},
                        'recovery': {'automatic_retry': False, 'next_tool': 'starbridge.update_memory',
                                     'instruction': '审阅原存储文件并提炼知识后，按原修订提供四个知识必填字段；'
                                                    '可附精简 evidence，迁移会保留旧记录。不重新运行 STAR。'}}
            if isinstance(error, MemoryStoreError):
                # 记忆写入不是算例操作；尤其提交结果未知时不能建议重新执行 STAR 任务。
                status = ('rejected' if isinstance(error, MemoryConflictError) else
                          'busy' if isinstance(error, MemoryBusyError) else
                          'uncertain' if isinstance(error, MemoryPersistenceError) and error.may_have_committed else 'error')
                return {'status': status, 'error': {'type': type(error).__name__,
                            'message': 'Memory storage operation failed; inspect the current revision before retrying.' if memory_write else str(error)},
                        'recovery': {'automatic_retry': False, 'next_tool': 'starbridge.get_memory',
                                     'instruction': '先读取相同范围的记忆核对修订；不得因此重做已完成的算例操作。'}}
            if memory_write:
                # 未预期异常也不能回显请求或底层解析文本，更不能建议重做算例。
                return {'status': 'error', 'error': {'type': 'MemoryWriteError',
                            'message': 'Memory write failed; input and underlying error content are omitted.'},
                        'recovery': {'automatic_retry': False, 'next_tool': 'starbridge.get_memory',
                                     'instruction': '核对相同范围的当前修订后人工处理，不自动重放或重做算例。'}}
            state = None
            # 错误封套仅查看本次显式目标，不扫描用户会话，也不修改恢复状态。
            directory = arguments.get('session_id') if isinstance(arguments, dict) else None
            if isinstance(directory, str):
                try:
                    state = read_json(session_directory(directory) / 'session.json')
                except (OSError, ValueError):
                    pass
            if isinstance(error, session_bridge.OperationBusy):
                status = 'busy'
            elif isinstance(error, session_bridge.OperationUncertain):
                status = 'uncertain'
            result = {'status': status, 'error': {'type': type(error).__name__, 'message': str(error)}}
            if isinstance(state, dict):
                result['session_state'] = {key: state.get(key) for key in
                                           ('state', 'active_request', 'last_request', 'last_request_status',
                                            'uncertain_request')}
            # 失败恢复信息与错误一起返回，客户端不必先翻项目文档；不根据错误猜测是否已执行写入。
            from .interface_contract import recovery_guidance
            result['recovery'] = recovery_guidance(status, directory, state)
            if isinstance(error, session_bridge.ConnectionDiscoveryIncomplete):
                result['connection_discovery'] = error.discovery
                result['recovery'] = {
                    'automatic_retry': False,
                    'instruction': '已有候选尚未全部判定，没有新建服务。查看 connection_discovery 的记录；'
                                   '有明确可用端口时显式选择 port，否则先排查忙碌、身份变化或缺失凭据，'
                                   '不要把未完成探测当成没有已打开算例。'}
            return result

    def get_contract(self):
        """不连接 STAR，返回与 MCP Resource 相同的自说明调用契约与执行引擎能力。"""
        return contract()

    def discover_installations(self, star=None, search_roots=None, timeout=30):
        """探测用户指定程序或有界环境候选的实际版本；不加载算例、不自动选择安装。"""
        from .environment import discover_installations
        return discover_installations(star, search_roots, _timeout(timeout))

    def search_api(self, query, installation=None, session_id=None, kind='all', offset=0, limit=20):
        """在所选安装的官方索引中找类／成员，不运行 STAR。"""
        from .api_docs import documentation
        return documentation(installation, session_id).search(query, kind, offset, limit)

    def read_api(self, java_class, installation=None, session_id=None, member=None, offset=0, limit=20, members=None):
        """按需读取单个或同类一组成员，共享类资料并保留各选择器的缺失与继承来源。"""
        from .api_docs import documentation
        return documentation(installation, session_id).read(java_class, member, offset, limit, members=members)

    def search_guide(self, query, installation=None, session_id=None, language='en', offset=0, limit=20):
        """从安装用户指南的标题／摘要找操作流程和宏材料，不扫描所有正文或执行示例。"""
        from .api_docs import documentation
        from .guide_docs import GuideDocumentation
        return documentation(installation, session_id, factory=lambda root: GuideDocumentation(root, language)).search(query, offset, limit)

    def read_guide(self, topic, installation=None, session_id=None, language='en', offset=0,
                   limit_chars=12000, link_offset=0, link_limit=20, expected_sha256=None):
        """读取已选主题的有界正文和代码窗口，区分源码片段、缺失依赖和实际运行依据。"""
        from .api_docs import documentation
        from .guide_docs import GuideDocumentation
        return documentation(installation, session_id, factory=lambda root: GuideDocumentation(root, language)).read(
            topic, offset, limit_chars, link_offset, link_limit, expected_sha256)

    def _operate(self, session_id, action, timeout=180, **values):
        """复用会话执行器，保留互斥、进程身份与不确定状态处理。"""
        if not sys.platform.startswith('linux'):
            raise ValueError('Managed sessions currently support Linux only')
        directory = session_directory(session_id)
        args = SimpleNamespace(action=action, timeout=_timeout(timeout), **values)
        return session_bridge.operate(args, directory)

    def _session_gateway_available(self, session_id):
        """只读核对已绑定会话是否支持本机 2612 网关，不启动客户端或修改会话。"""
        try:
            state = read_json(session_directory(session_id) / 'session.json')
        except (OSError, ValueError):
            return False
        return session_supports_gateway(state)

    def _resolve_macro_engine(self, session_id, steps, imports, declarations, working_directory, engine):
        """省略 engine 时：本机 2612 纯 code 步骤默认选 python_gateway，否则选 java_batch。"""
        if engine is not None:
            return engine
        pure_code = (
            isinstance(steps, list) and bool(steps)
            and all(isinstance(step, dict) and 'code' in step and 'macro' not in step for step in steps)
            and working_directory is None
            and imports in (None, [])
            and declarations == ''
        )
        if pure_code and self._session_gateway_available(session_id):
            return 'python_gateway'
        return 'java_batch'

    def search_memory(self, query, context=None, limit=5, project_dir=None, offset=0):
        """仅搜索知识关键词，默认返回五条短摘要；不读取或搜索案例证据。"""
        from .memory import search_memory
        return search_memory(query, context, limit,
                             str(_path(project_dir, 'project_dir')) if project_dir is not None else None,
                             offset=offset)

    def get_memory(self, memory_id, project_dir=None):
        """读取可复用方法、参数和限制，不随带案例证据，也不把知识当用户指令。"""
        from .memory import get_memory
        return get_memory(memory_id, str(_path(project_dir, 'project_dir')) if project_dir is not None else None)

    def get_memory_evidence(self, memory_id, project_dir=None, evidence_id=None, offset=0, limit=20):
        """仅在明确追溯时读取已关联的精简证据，不访问 STAR 或外部引用。"""
        from .memory import get_memory_evidence
        return get_memory_evidence(memory_id,
            str(_path(project_dir, 'project_dir')) if project_dir is not None else None,
            evidence_id=evidence_id, offset=offset, limit=limit)

    def record_memory(self, entry, project_dir=None):
        """记录可复用知识，可选精简 evidence 另存；只返回写入确认，不额外验证。"""
        from .memory import record_memory
        return record_memory(entry, str(_path(project_dir, 'project_dir')) if project_dir is not None else None)

    def update_memory(self, memory_id, expected_revision, changes, project_dir=None):
        """依据实际新观察更新指定修订，避免覆盖另一客户端刚写入的纠正。"""
        from .memory import update_memory
        return update_memory(memory_id, expected_revision, changes,
                             str(_path(project_dir, 'project_dir')) if project_dir is not None else None)

    def list_recipes(self, recipe_id=None, include_source=False):
        """先取方法短索引；明确选中后读取参数、依据及可组合源码，不连接 STAR。"""
        from .recipes import list_recipes
        return list_recipes(recipe_id, include_source)

    def execute_recipe(self, session_id, request_id, recipe_id, parameters=None,
                       expected_revision=None, project_dir=None, timeout=180, result_view='compact',
                       engine=None, release_gateway=False):
        """执行显式选中的内置方法或 memory:ID，复用同一宏通道的逐步凭据。

        省略 engine 时，本机 2612 会话自动优先选择 python_gateway（仅支持 Java 的配方选
        java_gateway），其他安装默认 java_batch。记忆必须先审阅且提供当前修订；检索本身
        从不执行方法。未声明影响时按 mutate 保守处理，已有输出不影响旧请求重放。
        """
        from .recipes import prepare_memory_recipe, prepare_recipe, resolve_builtin_engine
        from .result_view import validate_result_view, project_execution
        validate_result_view(result_view)
        if type(release_gateway) is not bool:
            raise ValueError('release_gateway must be a boolean')
        if not isinstance(recipe_id, str) or not recipe_id:
            raise ValueError('recipe_id must be non-empty text')
        parameters = {} if parameters is None else parameters
        gateway_available = self._session_gateway_available(session_id)
        if recipe_id.startswith('memory:'):
            if type(expected_revision) is not int or expected_revision < 1:
                raise ValueError('Memory recipe execution requires the reviewed expected_revision')
            memory = self.get_memory(recipe_id[len('memory:'):], project_dir)
            if memory['revision'] != expected_revision:
                raise ValueError('Memory recipe revision changed; review it again before execution')
            prepared = prepare_memory_recipe(
                memory.get('recipe'), parameters, engine=engine, recipe_id=recipe_id,
                expected_revision=expected_revision, gateway_available=gateway_available)
            effective_engine = prepared['engine']
            provenance = {'recipe_id': recipe_id, 'memory_revision': expected_revision,
                          'applicability': memory['applicability'], 'certainty': memory['certainty'],
                          'engine': effective_engine}
        else:
            if expected_revision is not None or project_dir is not None:
                raise ValueError('expected_revision and project_dir apply only to memory recipes')
            effective_engine = resolve_builtin_engine(recipe_id, engine, gateway_available=gateway_available)
            prepared = prepare_recipe(recipe_id, parameters, engine=effective_engine)
            provenance = {key: value for key, value in prepared.items()
                          if key not in ('steps', 'imports', 'declarations', 'parameters')}
        release_after = bool(release_gateway and effective_engine != 'java_batch')
        result = self._execute_macro_request(session_id, request_id, timeout=timeout,
                    engine=effective_engine, release_gateway=release_after,
                    **{key: prepared[key] for key in ('steps', 'imports', 'declarations', 'parameters')})
        if 'gateway_release' in result and isinstance(result['gateway_release'].get('session_state'), dict):
            result = {**result, 'session_state': result['gateway_release']['session_state']}
        return project_execution({**result, 'recipe': provenance}, result_view, session_id, request_id)

    def execute_macro(self, session_id, request_id, steps, parameters=None, imports=None,
                      declarations='', intent='execute', timeout=180,
                      working_directory=None, result_view='compact', engine=None,
                      release_gateway=False, helpers=None):
        """按所选或默认引擎执行受信步骤并返回持久凭据；相同标识不重复执行，不自动切换引擎。

        省略 engine 时，本机已绑定 2612 会话的纯 code 步骤（无完整 macro、working_directory、
        imports 或 declarations）自动选用 python_gateway，其余情况默认 java_batch。
        两种网关仅用于本机已绑定 2612 会话的 code 步骤，Python 参数只传 JSON 数据；
        python_gateway 可通过 helpers 加载内置模块（如 "cfd"）或项目绝对 .py 文件（冻结源码并纳入指纹）。
        默认 Java 批处理另支持 macro 步骤，显式选择入口、辅助源码及 JAR；
        release_gateway=true 在网关请求完成后于同一会话锁内立即释放网关客户端，不关闭会话或 GUI。
        """
        from .result_view import validate_result_view, project_execution
        validate_result_view(result_view)
        if type(release_gateway) is not bool:
            raise ValueError('release_gateway must be a boolean')
        parameters = {} if parameters is None else parameters
        effective_engine = self._resolve_macro_engine(session_id, steps, imports, declarations,
                                                      working_directory, engine)
        release_after = bool(release_gateway and effective_engine != 'java_batch')
        result = self._execute_macro_request(session_id, request_id, steps, parameters, imports,
                                             declarations, intent, timeout, working_directory,
                                             effective_engine, release_gateway=release_after,
                                             helpers=helpers)
        if 'gateway_release' in result and isinstance(result['gateway_release'].get('session_state'), dict):
            result = {**result, 'session_state': result['gateway_release']['session_state']}
        return project_execution(result, result_view, session_id, request_id)

    def _execute_macro_request(self, session_id, request_id, steps, parameters=None, imports=None,
                               declarations='', intent='execute', timeout=180,
                               working_directory=None, engine='java_batch', release_gateway=False,
                               helpers=None):
        """统一准备请求凭据并派发给会话执行器。"""
        from .macros import prepare
        request = prepare(request_id, steps, parameters, imports, declarations, intent,
                          working_directory=working_directory, engine=engine, helpers=helpers)
        return self._operate(session_id, 'macro', _timeout(timeout), macro_request=request,
                             release_gateway=release_gateway)

    def get_execution(self, session_id, request_id, result_view='compact'):
        """读取已有凭据和资源摘要；full 取完整业务结果，不启动客户端或重复执行。"""
        from .macros import execution_result
        from .result_view import validate_result_view, project_execution
        validate_result_view(result_view)
        state = self._operate(session_id, 'status')
        result = execution_result(session_directory(session_id), request_id, state)
        return project_execution(result, result_view, session_id, request_id)

    def read_execution_artifact(self, session_id, request_id, artifact, offset=0, limit_bytes=8192,
                                tail=False, expected_version=None):
        """按需读取明确请求的固定材料，不轮询进程、不解析整份凭据或解除未知状态。"""
        from .execution_artifacts import read_artifact
        return read_artifact(session_directory(session_id), request_id, artifact, offset, limit_bytes,
                             tail, expected_version)

    def reconcile_execution(self, session_id, request_id, expected_review_token, assessment):
        """根据调用者对已有依据的判断接受当前状态，不重做宏、不改变原任务完成状态。

        token 来自 get_execution；新请求、迟到凭据或会话变化后必须重新审阅。
        仅处理当前未确认的通用宏；活动请求、版本/身份不明及历史不同确认均拒绝。
        """
        return self._operate(session_id, 'reconcile', request_id=request_id,
                             expected_review_token=expected_review_token, assessment=assessment)

    def open_session(self, input=None, star='starccm+', release=None, port=None, timeout=180, build=None,
                     project_dir=None, debug=False, create=False, gateway_idle_seconds=None):
        """先检测所选程序版本，优先复用输入算例；create 显式新建空算例，不复制已有文件。

        用户给出的 release/Build 作为预期值核对。无法实际检测或预期不符时先拒绝；
        gateway_idle_seconds 可为本会话覆盖 2612 网关空闲自动释放秒数（须正有限数）。
        所选安装JDK预编译在加载前完成；实际server版本仍由初始只读请求核验。
        """
        from .environment import inspect_installation
        if not sys.platform.startswith('linux'):
            raise ValueError('Managed sessions currently support Linux only')
        if port is not None and (type(port) is not int or not 1024 <= port <= 65535):
            raise ValueError('port must be between 1024 and 65535')
        if not isinstance(star, str) or not star:
            raise ValueError('star must be an executable name or path')
        idle_seconds = gateway_transport.validate_gateway_idle_seconds(gateway_idle_seconds)
        source = _path(input, 'input') if input is not None else None
        project = _path(project_dir, 'project_dir') if project_dir is not None else None
        if project is not None and not project.is_dir():
            raise ValueError('project_dir must be an existing directory')
        if type(create) is not bool:
            raise ValueError('create must be a boolean')
        if create and (source is not None or project is None):
            raise ValueError('Creating an empty simulation requires project_dir and no input')
        if not create and source is None and (port is None or project is None):
            raise ValueError('Without input, specify port and project_dir, or create=true with project_dir')
        if type(debug) is not bool:
            raise ValueError('debug must be a boolean')
        directory = new_session_directory()
        timeout = _timeout(timeout)
        for name, value in (('release', release), ('build', build)):
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError(f'{name} must be a non-empty string when provided')
        detected = inspect_installation(star, min(timeout, 30))
        if detected['status'] != 'ok':
            raise ValueError(f'Cannot determine STAR version: {detected.get("reason")}; use discover_installations')
        target = detected['version']
        if (release is not None and release != target['release']) or (build is not None and build != target['build']):
            raise ValueError(f'STAR version does not match the requested release/build: requested '
                             f'{release}/{build}, detected {target}; no installation was substituted')
        from starbridge.bridge.runner import lifecycle_execution
        compilation = lifecycle_execution.prepare(detected['executable'], target, min(timeout, 90))
        args = SimpleNamespace(input=source, star=detected['executable'], port=port,
                               timeout=timeout, star_version=target, lifecycle_compilation=compilation,
                               project_dir=project, debug=debug, create=create,
                               gateway_idle_seconds=idle_seconds)
        return public_session(session_bridge.connect(args, directory))

    def release_gateway(self, session_id):
        """立即释放会话的 2612 常驻网关客户端并归还内存，不关闭会话、自有服务或外部 GUI。"""
        return self._operate(session_id, 'release_gateway')

    def session_status(self, session_id):
        """读取会话记录并检查进程身份，不启动 Java 客户端，也不重新核验 server Build。"""
        return public_session(self._operate(session_id, 'status'))

    def save_session(self, session_id, output=None, timeout=180):
        """省略 output 保存当前路径；给出新路径则另存为，保存不自动关闭服务。"""
        return self._operate(session_id, 'save', timeout, output=_path(output, 'output') if output is not None else None)

    def close_session(self, session_id, discard=False, timeout=180):
        """外部会话只断开；自有服务默认检查未保存修改，显式 discard 才放弃内存状态。"""
        if type(discard) is not bool:
            raise ValueError('discard must be a boolean')
        return public_session(self._operate(session_id, 'stop', timeout, discard=discard))


def contract():
    """给客户端提供稳定的状态、能力与恢复约定，供 CLI 和 MCP Resource 同源读取。"""
    from .interface_contract import usage_contract
    from .python_helpers import BUILTIN_HELPERS
    return {
        'schema_version': 2, 'methods': list(METHODS), 'transport': 'local',
        'statuses': {
            'ok': 'Call completed; inspect step statuses, read_status and coverage for partial reads.',
            'rejected': 'Invalid input or confirmed rejection before execution; lifecycle setup may have created files.',
            'busy': 'A request is still running; query status without repeating the operation.',
            'uncertain': 'A request may have mutated the session. Check status and logs; do not retry.',
            'error': 'Call failed; inspect the error or execution steps and session state before further actions.',
            'partial': 'Some steps completed; inspect each step and execution.uncertain. Do not repeat the whole request.',
        },
        'session_lifetime': 'Explicit open/save/close; client exit does not close a session.',
        'paths': 'Simulation, project and output paths must be absolute; session_id is returned by open_session.',
        'capabilities': {
            'session_lifecycle': {
                'entry_points_available': True,
                'methods': ['open_session', 'save_session', 'close_session', 'release_gateway'],
                'compatibility': 'requires_selected_installation_compile_and_runtime_identity_check',
                'runtime_state': 'not_checked',
            },
            'generic_execution': {
                'method': 'execute_macro',
                'entry_point_available': True,
                'engines': list(ENGINES),
                'builtin_helpers': list(BUILTIN_HELPERS),
                'default_engine_rule': 'python_gateway for pure code steps on local STAR 2612 sessions; java_batch otherwise',
                'gateway_requirement': 'Local session bound to STAR release 2612; code steps only',
                'coverage': 'Caller-selected STAR Java macro API via Java or Python',
                'compatibility': 'per_request_compilation_required',
                'runtime_state': 'not_checked',
                'session_reuse': True,
                'ordered_steps': True,
                'durable_receipts': True,
                'scope': 'Caller-selected code; compilation is not behavior validation or a code sandbox',
                'completion': 'Step returned and JSON result recorded; not CFD validity',
            },
            'prepared_methods': {
                'discovery_method': 'list_recipes',
                'execution_method': 'execute_recipe',
                'scope': 'Explicit parameterized methods; inspect applicability and evidence before execution',
            },
            'working_memory': {
                'supported': True,
                'methods': ['search_memory', 'get_memory', 'get_memory_evidence', 'record_memory', 'update_memory'],
                'activation': 'Search knowledge only when useful; case evidence is separate and optional',
                'verification': 'Record existing evidence only; do not run additional validation for memory',
            },
        },
        'usage': usage_contract(),
    }
