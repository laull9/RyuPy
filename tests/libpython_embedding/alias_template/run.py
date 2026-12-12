#!/usr/bin/env python3
"""以固定解释器编译独立 C 扩展，运行同次原生 type 对照和模板差分。"""
import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURE = ROOT / 'tests/cases/stock_module_namespaces/pep695_alias'


def rewrite(source):
    """仅改临时副本内模块顶层、单行、无参数的 type；绝不把 RHS 塞入原生模板。"""
    lines = source.splitlines(keepends=True)
    count = 0
    for statement in ast.parse(source).body:
        if not isinstance(statement, ast.TypeAlias):
            continue
        assert not statement.type_params and isinstance(statement.name, ast.Name)
        assert statement.lineno == statement.end_lineno and statement.col_offset == 0
        name = statement.name.id
        rhs = ast.get_source_segment(source, statement.value)
        assert rhs
        lines[statement.lineno - 1] = (
            f"{name} = __import__('alias_probe').make(globals(), {name!r}, __file__, "
            f"{statement.lineno}, lambda: ({rhs}))\n")
        count += 1
    return ''.join(lines), count


def main():
    if not __debug__ or sys.implementation.name != 'cpython' or sys.version_info[:3] not in (
            (3, 12, 13), (3, 13, 3)):
        raise RuntimeError('请使用启用断言的 CPython 3.12.13 或 3.13.3')
    if sys.platform not in ('linux', 'darwin') or sysconfig.get_config_var('Py_GIL_DISABLED'):
        raise RuntimeError('仅支持 Linux/macOS 常规 GIL 对照')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'RYUPY_'))}

    def checked(command, cwd):
        child = subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=60)
        assert not child.returncode and not child.stderr, (command, child.returncode, child.stderr)
        return child.stdout

    with tempfile.TemporaryDirectory(prefix='ryupy-alias-') as directory:
        work = Path(directory).resolve()
        assert not work.is_relative_to(ROOT)
        target = work / '搬迁 模板'
        shutil.copytree(FIXTURE, target, ignore=shutil.ignore_patterns('*.pyc', '__pycache__'))
        oracle = checked([sys.executable, '-ESB', target / 'entry.py'], work)
        total = 0
        for path in target.glob('*.py'):
            replacement, count = rewrite(path.read_text(encoding='utf-8'))
            if count:
                path.write_text(replacement, encoding='utf-8')
                total += count
        assert total == 7, total
        flags = ['-bundle', '-undefined', 'dynamic_lookup'] if sys.platform == 'darwin' else ['-shared']
        extension = target / ('alias_probe' + sysconfig.get_config_var('EXT_SUFFIX'))
        checked(['cc', '-std=c11', '-fPIC', '-Wall', '-Wextra', '-Werror', *flags,
                 '-I', sysconfig.get_path('include'), HERE / 'probe.c', '-o', extension], work)
        candidate = checked([sys.executable, '-ESB', target / 'entry.py'], work)
        assert candidate == oracle, (candidate, oracle)
        shutil.copy2(HERE / 'mechanics.py', target)
        checks = checked([sys.executable, '-ESB', target / 'mechanics.py'], work)
        assert checks.splitlines() == [b'alias-template-mechanics-ok']
        print(sys.version.split()[0], '七个别名 CPython 差分和构造失败门通过；未执行 CIL')


if __name__ == '__main__':
    main()
