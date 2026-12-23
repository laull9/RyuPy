"""Windows DuckDB 门：验证运行中的映像路径；单文件退出后无需再次访问解包目录。"""
import os
from pathlib import PureWindowsPath

from support import _windows_entry_spelling, execute, inspect_host_report

CRT = 'msvcp140.dll'
EXT = '_duckdb.cp39-win_amd64.pyd'
WATCH = ';'.join(('kernel32.dll', CRT, EXT))
PHASES = ('before_provider', 'before_entry', 'before_shutdown')


def _snapshot(report, phase):
    """kernel32 为每次枚举的阳性对照；空值、同名多份和相对路径都不能当作有效证据。"""
    paths = report['windows_module_paths'][phase]
    assert isinstance(paths, list), ('缺少 Windows 模块快照', phase)
    result = {}
    for raw in paths:
        path = _windows_entry_spelling(raw)
        name = path.name.lower()
        assert path.is_absolute() and '..' not in path.parts, (phase, raw)
        assert name not in result, ('同名映像来源不唯一', phase, result.get(name), path)
        result[name] = path
    assert 'kernel32.dll' in result, ('未能验证 Windows 模块枚举', phase)
    return result


def verify(report, expected_crt, *, loaded=True):
    """顺序是观测阶段，不推断 DLL 首次装载时点、导入表绑定或两次快照间的卸载。"""
    start, ready, end = [_snapshot(report, phase) for phase in PHASES]
    assert EXT not in start and EXT not in ready, '业务扩展在应用入口之前已映射'
    first = next((phase for phase, row in zip(PHASES, (start, ready, end)) if CRT in row), 'absent')
    expected = _windows_entry_spelling(expected_crt) if loaded else None
    for phase, row in zip(PHASES, (start, ready, end)):
        if CRT in row or phase == 'before_shutdown':
            assert row.get(CRT) == expected, ('CRT 来源不符', first, phase, row.get(CRT), expected)
    if loaded:
        extension = _windows_entry_spelling(report['module_paths']['_duckdb'])
        assert end.get(EXT) == extension, ('实际映射与 Python 扩展路径不符', end, extension)
    else:
        assert EXT not in end and '_duckdb' not in report['module_paths'], end
    return first


def verify_packaged(report, mode):
    data = _windows_entry_spelling(report['shim_library']).parent
    crt = data / 'python/ryupy_compiled/vc-runtime' / CRT
    first = verify(report, crt)
    print(mode, '随包 CRT 实际映射：', crt, '首次观察：', first, flush=True)


def without_crt(mode, executable, work, env, db, before, expected):
    """目录反证：系统可能自带同名 DLL。允许明确证明的系统回退，不把它算作随包成功。"""
    cwd = work / ('without-crt-' + mode)
    cwd.mkdir()
    log = cwd / 'host.json'
    data = executable.parent / 'internal'
    crt = data / 'python/ryupy_compiled/vc-runtime' / CRT
    assert crt.resolve(strict=True) == crt and crt.is_relative_to(work) and crt.is_file(), crt
    parked = work / ('parked-crt-' + mode)
    crt.rename(parked)
    try:
        result = execute([executable, db], cwd=cwd, env=dict(env, RYUPY_CPYTHON_REPORT=str(log)))
        assert db.read_bytes() == before
        report = inspect_host_report(log, data)
        if result.returncode == 0:
            system = PureWindowsPath(os.environ['SystemRoot']) / 'System32' / CRT
            first = verify(report, system)
            assert (result.stdout, result.stderr) == (expected.stdout, expected.stderr)
            assert (cwd / 'report.html').read_bytes() == (work / 'oracle/report.html').read_bytes()
            print(mode, '移除 CRT 后使用系统副本：', system, '首次观察：', first, flush=True)
        else:
            assert all(token in result.stderr for token in (b'ImportError', b'DLL', b'_duckdb')), result.stderr
            assert not (cwd / 'report.html').exists()
            verify(report, None, loaded=False)
            print(mode, '移除 CRT 后扩展导入失败，无同名映像', flush=True)
    finally:
        parked.rename(crt)
