#!/usr/bin/env python3
"""在独立 CI 步骤预热官方 CPython 缓存，不让凭据进入编译或业务验收。"""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

POLICY = {
    ('linux', 'x86_64'): ('x86_64-unknown-linux-gnu', 'pgo+lto'),
    ('darwin', 'arm64'): ('aarch64-apple-darwin', 'pgo+lto'),
    ('win32', 'amd64'): ('x86_64-pc-windows-msvc', 'pgo'),
}
PREPARE = (Path(__file__).resolve().parents[2] /
           'crates/ryupy-driver/src/cpython_portable.py')


def request(version, build):
    """按编译器的缓存与 ABI 规则准备输入，拒绝 uv 悄悄改选基础发行。"""
    if platform.python_version() != version:
        raise ValueError(f'CPython 版本不匹配：{platform.python_version()} != {version}')
    local = Path(sys.base_prefix).resolve(strict=True)
    actual = (local / 'BUILD').read_text(encoding='utf-8').strip()
    if actual != build:
        raise ValueError(f'CPython BUILD 不匹配：{actual} != {build}')
    machine = platform.machine().lower()
    machine = {'aarch64': 'arm64'}.get(machine, machine)
    triple, options = POLICY[sys.platform, machine]
    setting, home = ('LOCALAPPDATA', 'USERPROFILE') if sys.platform == 'win32' else ('XDG_CACHE_HOME', 'HOME')
    base = Path(os.environ.get(setting, ''))
    if not base.is_absolute():
        fallback = Path(os.environ.get(home, ''))
        if not fallback.is_absolute():
            raise ValueError(f'缺少绝对缓存位置：{setting}')
        base = fallback / '.cache'
    return {'version': version, 'local': str(local), 'triple': triple, 'options': options,
            'cache_root': str(base / 'ryupy')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    parser.add_argument('--build', required=True)
    args = parser.parse_args()
    data = request(args.version, args.build)
    result = subprocess.run([sys.executable, '-IBS', '-X', 'utf8', str(PREPARE)],
                            input=json.dumps(data), text=True, encoding='utf-8',
                            stdout=subprocess.PIPE, check=True)
    prepared = json.loads(result.stdout)
    expected = f'https://github.com/astral-sh/python-build-standalone/releases/tag/{args.build}'
    if prepared.get('build') != args.build or prepared.get('url') != expected:
        raise ValueError('预热结果不是固定的官方 PBS 发行')
    print(f'{data["triple"]} CPython {args.version}：已准备官方 PBS {args.build}')


if __name__ == '__main__':
    main()
