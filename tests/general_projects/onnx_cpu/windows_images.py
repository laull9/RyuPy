"""Windows x64：从真实执行进程采样，核对模型推理后已映射的选定 PE，不主动加载候选库。"""
import json
import os
import re
from pathlib import Path
import threading

from duckdb_report.windows_modules import PHASES, _snapshot
from support import _windows_entry_spelling as win, checked, execute

SITE = Path('Lib/site-packages')
EXTENSION = Path('onnxruntime/capi/onnxruntime_pybind11_state.pyd')
SHARED = Path('onnxruntime/capi/onnxruntime_providers_shared.dll')
RUNTIME = Path('onnxruntime/capi/onnxruntime.dll')
ARRAY = Path('numpy/core/_multiarray_umath.cp311-win_amd64.pyd')
BLAS = Path('numpy.libs/libopenblas64__v0.3.23-293-gc2f4bdbb-gcc_10_3_0-2bde3a66a51006b2b53eb373ff767a3f.dll')
SYSTEM = ('kernel32.dll', 'dbghelp.dll', 'setupapi.dll', 'dxgi.dll')
PBS = ('python311.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')
CRT = ('msvcp140.dll', 'msvcp140_1.dll')
REQUIRED = (EXTENSION, ARRAY, BLAS)
OPTIONAL = (SHARED, RUNTIME)
WATCH = ';'.join((*SYSTEM, *PBS, *CRT, *(p.name for p in REQUIRED + OPTIONAL)))
FILES = ['vc-runtime/' + name for name in (*CRT, 'source.json', 'source-1.json')]

# 仅在 CPython 对照完成真实推理后执行。使用进程固有的 kernel32，不调用待测 DLL。
# 保留同名重复项；结果过大、枚举失败或路径截断均不是成功的空快照。
PROBE = '\nwatched = ' + repr(WATCH.split(';')) + """
import ctypes as c
from pathlib import Path
kernel = c.windll.kernel32
enum = kernel.K32EnumProcessModules
enum.argtypes = [c.c_void_p, c.POINTER(c.c_void_p), c.c_uint32, c.POINTER(c.c_uint32)]
filename = kernel.GetModuleFileNameW
filename.argtypes = [c.c_void_p, c.c_wchar_p, c.c_uint32]
modules = (c.c_void_p * 4096)()
used = c.c_uint32()
assert enum(-1, modules, c.sizeof(modules), c.byref(used))
assert 0 < used.value <= c.sizeof(modules) and not used.value % c.sizeof(c.c_void_p)
paths = []
buffer = c.create_unicode_buffer(32768)
for handle in modules[:used.value // c.sizeof(c.c_void_p)]:
    assert 0 < filename(handle, buffer, len(buffer)) < len(buffer)
    if Path(buffer.value).name.lower() in watched:
        paths.append(buffer.value)
Path('modules.json').write_text(json.dumps([sys.base_prefix, paths]), encoding='utf-8')
"""


def prepare(inputs, env):
    audit_imports(inputs / 'venv' / SITE, env)
    script = Path(__file__).resolve().parents[1] / 'duckdb_report/prepare_msvc.ps1'
    checked(execute(['pwsh', '-NoProfile', '-NonInteractive', '-File', script, '-Inputs', inputs,
                     '-IncludeMsvcp140_1'], cwd=inputs, env=env), 'VS 2022 x64 双 CRT')
    return [{'source': name} for name in FILES]


def audit_imports(site, env):
    """构建机用 VS 工具确认导入边。两个同目录 ORT DLL 不是 pybind 的静态依赖。"""
    def imports(path):
        output = checked(execute(['dumpbin.exe', '/nologo', '/dependents', site / path],
                                 cwd=site, env=env), 'PE 导入 ' + path.name).stdout
        return {name.decode('ascii').lower() for name in
                re.findall(rb'^[ \t]+([a-z0-9_.-]+\.dll)[ \t]*\r?$', output, re.I | re.M)}

    dependencies = imports(EXTENSION)
    assert set(SYSTEM + PBS + CRT) <= dependencies, dependencies
    assert not {path.name for path in OPTIONAL} & dependencies, dependencies
    assert set(SYSTEM + PBS[1:] + CRT) <= imports(RUNTIME)
    assert BLAS.name in imports(ARRAY)
    print('原版 pybind PE 导入：', sorted(dependencies), flush=True)


def audit_bundle(inputs, data, report, model):
    expected = ['ryupy_compiled/' + name for name in [model, *FILES]]
    assert sorted(report['bundle_data']) == sorted(expected), report['bundle_data']
    for name in FILES:
        assert (data / 'python/ryupy_compiled' / name).read_bytes() == (inputs / name).read_bytes()
        if name.endswith('.json'):
            print('VS 2022 CRT：', (inputs / name).read_text(encoding='utf-8'), flush=True)
    config = json.loads((data / 'ryupy-cpython.json').read_text(encoding='utf-8'))
    site = Path('python') / SITE
    required = {Path('python/ryupy_compiled/vc-runtime'), site / RUNTIME.parent, site / BLAS.parent}
    assert required <= set(map(Path, config['native_search_paths'])), config['native_search_paths']
    owners = {row['name']: row for row in report['dependency_collection']['distributions']}
    for path in REQUIRED + OPTIONAL:
        owner = 'onnxruntime' if path.parts[0] == 'onnxruntime' else 'numpy'
        assert path.as_posix() in owners[owner]['files'], path
        assert (data / site / path).read_bytes() == (inputs / 'venv' / SITE / path).read_bytes(), path
    for name in SYSTEM[1:]:
        assert not list(data.rglob(name)), name


def observed(report, python, site, system, *, oracle=False):
    """已加载的可选 ORT DLL 必须来自该轮子；强依赖必须在末次快照出现。"""
    expected = {name: system / name for name in SYSTEM}
    expected.update({name: python / name for name in PBS})
    crt = system if oracle else python / 'ryupy_compiled/vc-runtime'
    expected.update({name: crt / name for name in CRT})
    expected.update({path.name: site / path for path in REQUIRED + OPTIONAL})
    for phase in PHASES[-1:] if oracle else PHASES:
        row = _snapshot(report, phase)
        for name, path in row.items():
            assert name in expected and path == expected[name], (phase, name, path, expected.get(name))
        if phase != 'before_shutdown':
            assert all(p.name not in row for p in REQUIRED + OPTIONAL), (phase, row)
    optional = {path.name for path in OPTIONAL}
    assert set(expected) - optional <= row.keys(), ('缺少强依赖', set(expected) - optional - row.keys())
    return sorted(optional & row.keys())


def verify(cwd, site, work, mode, source, host):
    system = win(os.environ['SystemRoot']) / 'System32'
    if mode == 'oracle':
        prefix, paths = json.loads((cwd / 'modules.json').read_text(encoding='utf-8'))
        python = win(prefix)
        report = {'windows_module_paths': {'before_shutdown': paths}}
    else:
        report = host
        python = win(host['shim_library']).parent / 'python'
        assert win(host['python_library']) == python / 'python311.dll'
        assert win(host['module_paths']['numpy.core._multiarray_umath']) == win(site) / ARRAY
    actual = observed(report, python, win(site), system, oracle=mode == 'oracle')
    reference = work / 'oracle-path' / 'optional.json'
    if mode == 'oracle' and source == 'path':
        reference.write_text(json.dumps(actual), encoding='utf-8')
    else:
        expected = json.loads(reference.read_text(encoding='utf-8'))
        assert actual == expected, (mode, source, actual, expected)
    print(mode, source, 'pybind、NumPy、OpenBLAS、PBS、双 CRT 与系统依赖映射通过；'
          '可选 ORT DLL 实际映射：', actual, flush=True)


def handshake(pipe, timeout=90):
    """Windows select 不支持匿名管道；保留有界握手，失败交由上层终止私有进程。"""
    result = []
    reader = threading.Thread(target=lambda: result.append(pipe.readline()), daemon=True)
    reader.start()
    reader.join(timeout)
    assert result and result[0].endswith(b'\n'), '等待导入前完整握手超时或提前退出'
    return Path(json.loads(result[0]))
