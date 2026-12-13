"""仅 Linux 普通目录 NativeAOT 的临时固定别名取证。不修改打包器、缓存、单文件或公开交付件。"""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

from profile_local_reductions import (CHILD, PYTHON, ROOT, candidate_identity, observe, package, read, require,
                                      runtime, sample, sha256, source, write_json)
from profile_stock_startup import build, ORACLE
from stock_startup_inventory import compare, fingerprint, output
from manifest_files import files_under

ALIAS = 'libpython3.12.so'
SONAME = ALIAS + '.1.0'
SHIM = 'libryupy_cpython.so'
PLUGIN = 'extern const char *Py_GetVersion(void); const char *linked_version(void){return Py_GetVersion();}\n'
CTYPES = """
import ctypes as c, sysconfig, os, sys
from pathlib import Path
root, mode, first, second = sys.argv[1:]
names = [sysconfig.get_config_var(key) for key in (first, second)]
assert sorted(names) == ['libpython3.12.so','libpython3.12.so.1.0']
paths = [Path(root)/n for n in names]
x = c.CDLL(str(paths[0]))
if mode == 'missing':
    assert first == 'INSTSONAME' and not paths[1].exists()
    try:
        c.CDLL(str(paths[1]))
    except OSError as exc:
        assert str(paths[1]) in str(exc)
        print('missing')
    else:
        raise AssertionError('意外使用外部别名')
else:
    y = c.CDLL(str(paths[1]))
    same = mode == 'single'
    assert (x._handle == y._handle) == same
    for name in ('Py_GetVersion', 'Py_InitializeFromConfig', 'Py_FinalizeEx', 'PyConfig_Clear'):
        assert (c.cast(getattr(x,name),c.c_void_p).value == c.cast(getattr(y,name),c.c_void_p).value) == same
    mapped = set()
    for row in open('/proc/self/maps'):
        f = row.split(None, 5)
        if len(f) == 6 and Path(f[5].strip()) in paths:
            dev = tuple(int(n, 16) for n in f[3].split(':'))
            mapped.add((*dev, int(f[4])))
    assert mapped == {(os.major(s.st_dev),os.minor(s.st_dev),s.st_ino) for s in map(os.stat,paths)}
    assert len(mapped) == (1 if same else 2)
    print(mode)
"""


def file(path):
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and not s.st_mode & 0o7022, '非受信普通文件或权限')
    return dict(dev=s.st_dev, ino=s.st_ino, nlink=s.st_nlink, mode=stat.S_IMODE(s.st_mode),
                size=s.st_size, sha256=sha256(path))


def pair(folder, expected, linked):
    require(folder == folder.resolve(strict=True), '路径不能穿越符号链接')
    a, b = [file(folder/n) for n in (SONAME, ALIAS)]
    require(a['dev'] == b['dev'] and (a['ino'] == b['ino']) == linked
            and a['nlink'] == b['nlink'] == (2 if linked else 1)
            and a['mode'] == b['mode'] and a['size'] == b['size'] > 0
            and a['sha256'] == b['sha256'] == expected, '目标、字节、硬链数或权限不符')
    return {SONAME: a, ALIAS: b}


def dependencies(path):
    table = output(['readelf', '-Wd', path])
    return re.findall(r'\(NEEDED\).*?\[(.*?)\]', table)


def closure(binary, proof):
    data = binary.parent/'internal'
    edges = {name: dependencies(data/name) for name in proof['libraries']}
    edges['entry'] = dependencies(binary)
    require(all('/' not in n and n != ALIAS for deps in edges.values() for n in deps)
            and SONAME in edges[SHIM] and SONAME in edges['python/lib/libpython3.so'], 'ELF 闭包变化')
    for name in (SONAME, ALIAS):
        listing = output(['readelf', '-Wd', data/'python/lib'/name])
        require(re.findall(r'\(SONAME\).*?\[(.*?)\]', listing) == [SONAME], '真实 SONAME 不符')
    return edges


def inventory(binary, logs):
    # 完整搬迁树逐字对照，而非仅计版面。独立登记许可/来源，不能在去重时一并省略。
    initial = read(logs/'files.json')
    expect = {row['path']: row['sha256'] for row in initial.values()}
    actual = {k: sha256(f) for k, f in files_under(binary.parent).items()}
    require(actual == expect, '发布文件遗漏、被替换或内容改变')
    legal = {k: v for k, v in actual.items()
             if re.search(r'license|copying|notice|distribution-source|PYTHON\.json', k, re.I)}
    require({'internal/python/licenses/LICENSE.cpython.txt', 'internal/python/license-sources.json',
             'internal/python/distribution-source.json', 'internal/ThirdPartyNotices.sqlite3.txt'} <= legal.keys(),
            '授权或来源缺失')
    return dict(all_sha256=fingerprint(actual), provenance_sha256=fingerprint(legal), provenance=legal)


def check_ctypes(folder, mode):
    return [run([PYTHON, '-IBS', '-c', CTYPES, folder, mode, *order], mode)
            for order in [('INSTSONAME', 'LDLIBRARY'), ('LDLIBRARY', 'INSTSONAME')][:1 if mode == 'missing' else 2]]


def run(command, result):
    p = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=45, env=CHILD)
    require(p.returncode == 0 and p.stdout == (result+'\n').encode() and not p.stderr,
            f'加载器或 ctypes 身份不符: {p.returncode} {p.stderr[:320]!r}')
    return result


def consumer(folder, directory, kind):
    plugin = directory/(kind+'.so')
    subprocess.run(['cc', '-Wall', '-Werror', '-O2', '-fPIC', '-shared', '-Wl,-z,defs', '-x', 'c', '-',
                    '-L'+str(folder), '-lpython3.12', '-o', plugin], input=PLUGIN.encode(), check=True, timeout=45)
    needed = dependencies(plugin)
    require(SONAME in needed and ALIAS not in needed, '开发链接未采用准确 SONAME')
    data = folder.parent.parent
    checks = [run([directory/'identity', folder/SONAME, folder/ALIAS, data/SHIM, folder/'libpython3.so',
                   plugin, order], kind) for order in ('canonical-first', 'alias-first')]
    return dict(loader=checks, ctypes=check_ctypes(folder, kind), needed=needed, plugin_sha256=sha256(plugin))


def replay(binary, work, expected):
    result, _ = sample([binary], 'standalone', runtime('A'), work, False)
    require(result == expected, '原 48 业务输出、退出、stderr 或清理失败')
    return hashlib.sha256(result[0]).hexdigest()


def missing_version(binary, folder, work):
    with tempfile.TemporaryDirectory(dir=work) as d:
        env = dict(runtime('A'), HOME=d, TMPDIR=d, XDG_CACHE_HOME=d+'/.cache')
        p = subprocess.run([binary], cwd=d, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        required = ('无法加载固定libpython：' + str(folder/SONAME)).encode()
        require(p.returncode > 0 and not p.stdout and required in p.stderr, '缺精确 SONAME 时未明确拒绝')
        return dict(code=p.returncode, diagnostic=required.decode(), stderr_sha256=hashlib.sha256(p.stderr).hexdigest())


def probe(binary, logs, work, expected, record):
    proof = record['product']
    folder = binary.parent/'internal/python/lib'
    v, a = folder/SONAME, folder/ALIAS
    version_sha = proof['images']['library']
    require(binary.is_relative_to(work) and binary == binary.resolve(strict=True)
            and stat.S_IMODE(work.stat().st_mode) == 0o700, '仅限本次私有副本')
    baseline = pair(folder, version_sha, False)
    require(sha256(binary) == proof['public'], '入口变化')
    edges = closure(binary, proof)
    before = inventory(binary, logs)
    record.update(before=baseline, dependencies=edges, inventory_checks=before,
                  business=replay(binary, work, expected), duplicate=consumer(folder, work, 'duplicate'))
    # 不修改源 PBS、原构建树、归档或正式业务源码；这里只存在临时搬迁件。原别名始终保留以复位。
    hold = work/'withheld'
    hold.mkdir()
    a.rename(hold/ALIAS)
    try:
        record['without_alias'] = dict(business=replay(binary, work, expected), ctypes=check_ctypes(folder, 'missing'))
        os.link(v, a, follow_symlinks=False)
        record['linked'] = pair(folder, version_sha, True)
        record['linked_inventory'] = inventory(binary, logs)
        require(record['linked'][SONAME] == dict(baseline[SONAME], nlink=2)
                and record['linked_inventory'] == before, '身份或分发载荷变化')
        record.update(single=consumer(folder, work, 'single'), linked_business=replay(binary, work, expected))
        folder_log = logs/'hardlink'
        folder_log.mkdir()
        actual = observe(binary, 'original', 'standalone', 'A', work, folder_log, proof, expected, ordinary=True)
        require(actual == record['observed'], '复测执行归属或桥计数变化')
        record['hardlink_observed'] = actual
        v.rename(hold/SONAME)
        try:
            record['without_version'] = missing_version(binary, folder, work)
        finally:
            (hold/SONAME).rename(v)
        require(pair(folder, version_sha, True) == record['linked'], '缺件对照未复原')
    finally:
        (hold/ALIAS).replace(a)
    restored = pair(folder, version_sha, False)
    record.update(restored=restored, final_business=replay(binary, work, expected))
    restored_log = logs/'restored'
    restored_log.mkdir()
    record['restored_observed'] = observe(binary, 'original', 'standalone', 'A', work, restored_log,
                                          proof, expected, ordinary=True)
    record['restored_inventory'] = inventory(binary, logs)
    require(restored == baseline and record['restored_inventory'] == before
            and record['restored_observed'] == record['observed'], '原目录、执行归属、授权或文件未复原')


def main(cli, archive, out):
    require(__debug__ and sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13)
            and not out.is_relative_to(ROOT) and cli == ROOT/'target/release/ryupy'
            and not any(k.startswith(('RYUPY_', 'LD_', 'DYLD_')) for k in os.environ), '主机或工具来源不符')
    identity = candidate_identity(ROOT)
    require(identity['head'] == os.environ['GITHUB_SHA'] and not identity['status'], '工作树不洁')
    require(output(['dotnet', '--version']).strip() == '10.0.403', 'SDK 漂移')
    src = Path(__file__).with_suffix('.c')
    tools = dict(cli=cli, loader=src, python=PYTHON, luhn=archive)
    initial = {k: sha256(p) for k, p in tools.items()}
    luhn = package(archive)
    out.mkdir()
    cases = {}
    report = dict(head=identity['head'], complete=False, promotion=False, coverage='partial',
                  scope='linux-x64-stock-fixed-alias-standalone', tools=initial, cases=cases)
    receipt = out/'alias.json'
    write_json(receipt, report)
    for arm in 'AB':
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            work = Path(tmp)
            subprocess.run(['cc', '-Wall', '-Werror', '-O2', src, '-ldl', '-o', work/'identity'],
                           timeout=45, check=True)
            entry = source(work/'oracle', 'original', luhn)
            env = dict(CHILD, PYTHONPATH=str(entry.parent/'external'))
            expected, _ = sample([PYTHON, '-SB', entry], 'cp', env, work, False)
            require(expected[1:] == (b'', {}) and hashlib.sha256(expected[0]).hexdigest() == ORACLE['original'],
                    '原 48 预言漂移')
            logs = out/arm
            binary, _, record = build(cli, 'original', 'standalone', arm, work, logs, luhn, expected)
            cases[arm] = record
            (logs/'oracle.stdout').write_bytes(expected[0])
            try:
                probe(binary, logs, work, expected, record)
            finally:
                write_json(receipt, report)
        require(not work.exists(), '诊断残留')
    compare(cases['A']['inventory'], cases['B']['inventory'])
    require(cases['A']['inventory_checks']['provenance'] == cases['B']['inventory_checks']['provenance']
            and identity == candidate_identity(ROOT) and initial == {k: sha256(p) for k, p in tools.items()},
            '提交、工具或授权变化')
    report.update(complete=True, cleanup=True)
    write_json(receipt, report)


if __name__ == '__main__':
    main(*(Path(s).resolve() for s in sys.argv[1:]))
