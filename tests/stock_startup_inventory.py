"""仅计量本地 Linux x64 NativeAOT 发布树；不上传 SDK 符号、程序或用户数据。"""
from collections import Counter
import hashlib
import os
import re
import subprocess

from profile_local_reductions import read, require, sha256, write_json
from manifest_files import check_artifacts
from general_projects.onnx_cpu.report_pair import CONFIG, MANIFEST, REPORT, canonical

LIBS = ('python/lib/libpython3.12.so.1.0', 'python/lib/libpython3.12.so')
API = {'Py_GetVersion', 'Py_InitializeFromConfig', 'Py_FinalizeEx', 'PyConfig_Clear'}


def fingerprint(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def output(cmd):
    return subprocess.check_output(cmd, text=True, timeout=60, env=dict(os.environ, LC_ALL='C'))


def exports(path):
    # nm 的单字母分类依赖节表，重定位后不可作为 ABI 身份。读取动态符号实际类型、绑定和可见性。
    symbols = []
    for row in output(['readelf', '--dyn-syms', '-W', path]).splitlines():
        fields = row.split()
        if len(fields) >= 8 and fields[0].rstrip(':').isdigit() and fields[6] != 'UND':
            symbols.append((fields[7], *fields[3:6]))
    return sorted(symbols)


def verify_exports(symbols):
    require(API <= {name.split('@')[0] for name, kind, binding, visibility in symbols
                    if kind == 'FUNC' and binding in ('GLOBAL', 'WEAK') and visibility == 'DEFAULT'},
            '缺少 CPython 初始化或关闭必需导出')
    return dict(defined=len(symbols), api_sha256=fingerprint(symbols))


def debug_sections(path):
    rows = output(['readelf', '-SW', path]).splitlines()
    require(any('.dynsym ' in r for r in rows), '不是动态 ELF')
    result = {}
    for line in rows:
        if not re.search(r'\.(?:z?debug_|gnu_debug)', line):
            continue
        match = re.match(r'^\s*\[\s*\d+]\s+(\S+)\s+\S+\s+\w+\s+\w+\s+([0-9a-fA-F]+)\s', line)
        require(match and match[1] not in result, '调试节格式漂移或重复')
        result[match[1]] = int(match[2], 16)
    return result


def category(name):
    if name in LIBS:
        return 'libpython_pair'
    if name == 'entry':
        return 'native_host_including_cil'
    if name.endswith('.dbg') and '/' not in name:
        return 'sdk_symbols'
    if name in (CONFIG, MANIFEST, REPORT, '.ryupy-layout.json'):
        return 'metadata'
    if name.endswith('.so') or '.so.' in name:
        return 'native_libraries_other'
    if name.startswith('python/lib/python3.12/'):
        return 'stdlib_non_native'
    if name.startswith('python/'):
        return 'provider_other'
    return 'other'


def grouped(files, sections):
    buckets = Counter()
    for name, row in files.items():
        buckets[category(name)] += row['bytes']
    debug = sum(sections.values()) * 2
    buckets['libpython_pair'] -= debug
    buckets['libpython_debug_and_relocations'] = debug
    require(buckets['libpython_pair'] > 0 and sum(buckets.values()) == sum(r['bytes'] for r in files.values()),
            '文件字节计数不守恒')
    return dict(buckets)


def measure(data, inner, trimmed, logs):
    root = inner.parent
    manifest = read(data/MANIFEST)
    require(manifest['toolchain']['sdk_version'] == '10.0.403' and manifest['target']['rid'] == 'linux-x64'
            and manifest['kind'] == 'ryupy-native-aot-artifact', '非匹配 AOT 清单')
    paths = check_artifacts(root, manifest['artifacts'], (data/MANIFEST).relative_to(root).as_posix(),
                            allow_omitted=True)
    files = {}
    for path in paths.values():
        key = 'entry' if path == inner else path.relative_to(data).as_posix()
        require(key not in files, '归一文件名冲突')
        files[key] = dict(bytes=path.stat().st_size, sha256=sha256(path), path=path.relative_to(root).as_posix())
    write_json(logs/'files.json', files)
    require(CONFIG in files and files[LIBS[0]]['sha256'] == files[LIBS[1]]['sha256']
            and sum(category(k) == 'sdk_symbols' for k in files) == 1, '缺少 SDK 符号、别名或配置')
    provider = read(data/REPORT)
    declared = {f['path']: f['bytes'] for f in provider['files']}
    require(len(declared) == len(provider['files'])
            and declared == {k: v['bytes'] for k, v in files.items() if k.startswith('python/')},
            'provider 文件声明与磁盘不同')
    strip = provider.pop('libpython_strip_debug', None)
    require((strip is not None) == trimmed, '默认误裁剪或未裁剪')
    if trimmed:
        require(strip['tool'] == 'objcopy --strip-debug' and strip['phase'] == 'before_native_relocation'
                and strip['paths'] == list(LIBS) and strip['source_and_staged_copies_identical'] is True
                and strip['bytes_per_file_before'] > strip['bytes_per_file_after'] > 0
                and strip['bytes_per_file_before'] > declared[LIBS[0]], '裁剪开关证据不足')
    provider['files'] = sorted((dict(f, bytes=0) if f['path'] in LIBS else f for f in provider['files']),
                               key=lambda row: row['path'])
    symbols = verify_exports(exports(data/LIBS[0]))
    # 真实窄 ABI 转发库不是 CPython 实现。反证不能把同目录能加载的 .so 当成主库。
    stable = exports(data/'python/lib/libpython3.so')
    require(not API.intersection(k.split('@')[0] for k, *_ in stable), '稳定 ABI 反例漂移')
    sections = debug_sections(data/LIBS[0])
    require((not sections if trimmed else '.debug_info' in sections and '.rela.debug_info' in sections),
            '调试节状态或来源不符')
    runtime = {k: v['sha256'] for k, v in files.items() if k not in (*LIBS, REPORT, MANIFEST, '.ryupy-layout.json',
                'entry') and category(k) != 'sdk_symbols'}
    return dict(components=grouped(files, sections), file_count=len(files), sections_per_copy=sections,
                nonlib=fingerprint(runtime), provider_normalized=fingerprint(provider), exports=symbols,
                libpython=files[LIBS[0]], declarations=files[MANIFEST], strip=strip)


def compare(a, b):
    require(a['strip'] is None and b['strip'] and a['libpython']['bytes'] > b['libpython']['bytes']
            and a['libpython']['sha256'] != b['libpython']['sha256']
            and all(a[k] == b[k] for k in ('nonlib', 'provider_normalized', 'exports', 'file_count')),
            '非 libpython 运行载荷、配置、动态导出、来源或体积不符')
