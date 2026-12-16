"""在已核验的 STAR 网关内同步执行本次预编译启动宏，不经 STAR 源码编译器。"""

from .macro_execution import check_gateway_request, launch_class


def _load_local(java, loader, classes, name):
    """先加载不初始化；拒绝父加载器中的同名类和来自其他目录的产物。"""
    entry = loader.loadClass(name)
    source = entry.getProtectionDomain().getCodeSource()
    location = source.getLocation() if source is not None else None
    if (not loader.equals(entry.getClassLoader()) or location is None or location.getProtocol() != 'file'
            or not java.nio.file.Files.isSameFile(java.io.File(location.toURI()).toPath(), classes.toPath())):
        raise RuntimeError('Gateway class did not load from this request compilation: ' + name)
    return entry


def execute(gateway, state, directory, request):
    """在 worker 内调用一次启动宏；外层核验 state 并读取终态，不以此调用返回判定成功。

    仅以 STAR 的 StarMacro 加载器为父级，不继承上次请求的线程上下文。启动宏内部另建
    加载器，隔离同名的程序及其内部类，并负责恢复线程上下文和关闭内部加载器。
    """
    check_gateway_request(request)
    jvm, macro = gateway.jvm, gateway.macro
    java = jvm.java
    name = launch_class(request)
    classes = java.io.File(str(directory / 'classes'))
    urls = macro._gateway().new_array(java.net.URL, 1)
    urls[0] = classes.toURI().toURL()
    parent = macro.getJavaClass('star.common.StarMacro').getClassLoader()
    loader = java.net.URLClassLoader(urls, parent)
    try:
        entry = _load_local(java, loader, classes, name)
        _load_local(java, loader, classes, name + '$RequestClassLoader')
        launcher = entry.newInstance()
        launcher.setActiveSimulation(gateway.sim)
        launcher.savePath(jvm.star.base.neo.NeoScriptFile(java.io.File(str(directory / (name + '.java')))))
        launcher.execute()
    except BaseException as error:
        # 断链时 close 也可能失败；原始派发异常必须交给传输层，绝不重发 execute。
        try:
            loader.close()
        except Exception as close_error:
            error.add_note('Gateway class loader close failed: ' + type(close_error).__name__)
        raise
    else:
        loader.close()
