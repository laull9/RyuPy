"""Linux FastAPI 私有副本三臂诊断；不改发布清单，也不据此认定任意 dlopen 均可省略别名。"""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import zlib

ALIAS = 'libpython3.13.so'
VERSIONED = ALIAS + '.1.0'
SHIM = 'libryupy_cpython.so'


INTERP_ERROR = 'readelf: Error: Unable to find program interpreter name\n'


def elf_tables(stream):
    """只读常规 Linux x64 ELF；结构越界、扩展计数或重复关键节均拒绝放行。"""
    size = os.fstat(stream.fileno()).st_size

    def read(offset, length):
        assert 0 <= offset <= size and 0 < length <= min(size - offset, 65536)
        stream.seek(offset)
        data = stream.read(length)
        assert len(data) == length
        return data

    header = read(0, 64)
    assert header[:7] == b'\x7fELF\x02\x01\x01' and struct.unpack_from('<H', header, 18)[0] == 62
    phoff, shoff = struct.unpack_from('<QQ', header, 32)
    eh, ph, count, sh, total, strings = struct.unpack_from('<6H', header, 52)
    assert (eh, ph, sh) == (64, 56, 64) and 0 < strings < total
    segments = list(struct.iter_unpack('<IIQQQQQQ', read(phoff, count * ph)))
    sections = list(struct.iter_unpack('<IIQQQQIIQQ', read(shoff, total * sh)))
    names = read(*sections[strings][4:6])

    def section(name, kind):
        [row] = [s for s in sections if names[s[0]:].partition(b'\0')[0] == name]
        assert row[1] == kind and row[5] > 0, name
        return row

    build_id = read(*section(b'.note.gnu.build-id', 7)[4:6])
    assert build_id[12:16] == b'GNU\0' and len(build_id) > 16
    return segments, sections, section, read, build_id


def verify_debug_companion(exe, path):
    """GNU split debug 保留程序头和权限；校验空装载内容及主程序绑定，不能只看后缀。"""
    assert path.parent == exe.parent / 'internal'
    assert re.fullmatch(r'RyuPyAotHost_[0-9]+_[0-9]+_[0-9]+\.dbg', path.name)
    with exe.open('rb') as main, path.open('rb') as sidecar:
        _, _, section, read, build_id = elf_tables(main)
        link = read(*section(b'.gnu_debuglink', 1)[4:6])
        segments, sections, section, _, other_id = elf_tables(sidecar)
        assert build_id == other_id
        # PT_INTERP、PT_DYNAMIC 和所有可执行 PT_LOAD 没有文件字节。
        for kind in (2, 3):
            assert [p[5] for p in segments if p[0] == kind] == [0]
        code = [p[5] for p in segments if p[0] == 1 and p[1] & 1]
        assert code and not any(code)
        assert all(s[1] != 6 and (not s[2] & 4 or s[1] == 8) for s in sections)
        for name in (b'.interp', b'.dynamic', b'.text'):
            section(name, 8)  # SHT_NOBITS
        section(b'.debug_info', 1)
        sidecar.seek(0)
        crc = 0
        while chunk := sidecar.read(1 << 20):
            crc = zlib.crc32(chunk, crc)
        filename = os.fsencode(path.name) + b'\0'
        assert link == filename + bytes(-len(filename) % 4) + struct.pack('<I', crc)


def dependencies(exe, path):
    """所有 ELF 先查 DT_NEEDED；仅主程序确切对应、无动态内容的调试副本可例外。"""
    result = subprocess.run(['readelf', '-W', '-d', path], check=True, timeout=30,
                            capture_output=True, text=True, env=dict(os.environ, LC_ALL='C'))
    if result.stderr == INTERP_ERROR and result.stdout.strip() == 'There is no dynamic section in this file.':
        verify_debug_companion(exe, path)
        return []
    assert not result.stderr, (path, result.stderr)
    names = []
    for line in result.stdout.splitlines():
        if '(NEEDED)' in line:
            name = line.split('[', 1)[1].split(']', 1)[0]
            assert name and '/' not in name and name != ALIAS, (path, name)
            names.append(name)
    return names


def audit(exe):
    """逐文件识别 ELF，包括无后缀原生入口、shim、解释器、标准库及 wheel。"""
    root = exe.parent
    data = root / 'internal'
    cfg = json.loads((data / 'ryupy-cpython.json').read_text(encoding='utf-8'))
    assert cfg['library'] == 'python/lib/' + VERSIONED and cfg['shim'] == SHIM, cfg['library']
    edges = {}
    for path in sorted(root.rglob('*')):
        assert not path.is_symlink(), path
        if path.is_dir():
            continue
        assert path.is_file(), path
        with path.open('rb') as stream:
            if stream.read(4) != b'\x7fELF':
                continue
        edges[path.relative_to(root).as_posix()] = dependencies(exe, path)
    assert {exe.name, 'internal/' + SHIM, 'internal/python/lib/' + VERSIONED,
            'internal/python/lib/' + ALIAS, 'internal/python/lib/libpython3.so'} <= edges.keys()
    assert any('/site-packages/' in p for p in edges)
    print('ELF 总数', len(edges), 'libpython DT_NEEDED',
          {p: ds for p, ds in edges.items() if any(d.startswith('libpython') for d in ds)},
          '入口', edges[exe.name], 'shim', edges['internal/' + SHIM], flush=True)


def check_loaded(pid, data):
    """在响应健康检查之后核对真实映射；配置里的路径本身不能证明已加载。"""
    paths = {Path(parts[5]) for line in Path(f'/proc/{pid}/maps').read_text().splitlines()
             if len(parts := line.split(None, 5)) == 6 and parts[5].startswith('/')}
    python = {p for p in paths if p.name.startswith('libpython3.13.so')}
    shim = {p for p in paths if p.name == SHIM}
    assert python == {data / 'python/lib' / VERSIONED} and shim == {data / SHIM}, (python, shim)


def missing_version(exe, work, env):
    """负例必须因指定文件缺失拒绝启动，崩溃、超时或一般性启动错误均不算通过。"""
    db = work / 'negative.db'
    child = dict(env, DATABASE_URL='sqlite+aiosqlite:///' + db.as_posix(),
                 TMP=str(work), TEMP=str(work), TMPDIR=str(work))
    result = subprocess.run([exe], cwd=work, env=child, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=30)
    required = ('无法加载固定libpython：' + str(exe.parent / 'internal/python/lib' / VERSIONED)).encode()
    assert result.returncode > 0 and required in result.stderr, (result.returncode, result.stderr)
    assert not any((work / f).exists() for f in ('port', 'lifecycle', db.name))


def run_probe(exe, work, env, expected, exercise):
    """原目录已通过 strip 调试、清单和完整 HTTP 合同。逐臂新建、复核后才移走单个文件。"""
    audit(exe)
    for label, removed in [('intact', None), ('no-alias', ALIAS), ('no-version', VERSIONED)]:
        with tempfile.TemporaryDirectory(prefix=label, dir=work) as tmp:
            arm = Path(tmp)
            private = shutil.copytree(exe.parent, arm / '独立 副本', symlinks=True) / exe.name
            data = private.parent / 'internal'
            lib = data / 'python/lib'
            for name in (ALIAS, VERSIONED):
                copy = lib / name
                assert copy.is_file() and not copy.is_symlink() and copy.stat().st_nlink == 1
                assert not copy.samefile(exe.parent / 'internal/python/lib' / name)
            if removed:
                (lib / removed).rename(arm / 'withheld')
            if removed == VERSIONED:
                missing_version(private, arm, env)
            else:
                def observe(pid):
                    check_loaded(pid, data)
                actual = exercise([private], 'standalone', arm, env, observe=observe)
                assert actual == expected, label
                for cycle in ('first', 'restart'):
                    host = json.loads((arm / '持久 数据 standalone' / cycle / 'host.json').read_text(encoding='utf-8'))
                    assert Path(host['python_library']) == lib / VERSIONED
                    assert Path(host['shim_library']) == data / SHIM
            print('FastAPI libpython 别名诊断通过', label, flush=True)
