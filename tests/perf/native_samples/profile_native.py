"""冻结版默认 OneFile 的同包 ELF：静态调用、未插桩成本、用户进程采样各自留证。"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(ROOT / 'tests/perf/string_repeat')]
from repeat import git, digest, publish, sample, host_rid, ORACLES
from records_profile.attribution import ORIGINAL, spread
from onnx_cpu.symbols.proof import debuglink, crc_check, elf, tool
from probes import calibrate, sample_clock, sample_ir, attempt

BASE = 'a0ab06b05841118dc5d09f8ffb854aeb19b40201'
TREE = 'f30d8c119cbe8b0855dad77b4f5cad0341f7d5ab'


def setup(base):
    # 复用已验证的指令解码器；只在临时工具副本中扩大采样范围，不改被测程序集。
    original = ROOT / 'tests/perf/string_factorial'
    target = base / 'tool'
    target.mkdir()
    shutil.copy2(original / 'Inspect.csproj', target)
    source = (original / 'Inspect.cs').read_text()
    for old, new in (
        ('name is "Compare" or "CompareValue" && ', ''),
        ('md.GetString(owner.Name) == "PyOps"', 'md.GetString(owner.Name).StartsWith("Py", StringComparison.Ordinal)'),
        ('hits.Add((code.Count, name,', 'hits.Add((code.Count, md.GetString(owner.Name) + "." + name,'),
        ('if (method.RelativeVirtualAddress == 0)', 'if (method.RelativeVirtualAddress == 0 || md.GetString(method.Name) is not ("m0_summarize" or "m0_weight"))'),
    ):
        assert source.count(old) == 1
        source = source.replace(old, new)
    (target / 'Inspect.cs').write_text(source)


def symbols(exe, base):
    debug, = exe.parent.rglob('*.dbg')
    assert re.fullmatch(r'RyuPyAotHost_[0-9_]+\.dbg', debug.name)
    identity, crc = debuglink(exe, debug.name)
    crc_check(debug, crc)
    _, second = elf(debug)
    assert identity == second
    # 仅给独立分析副本把私有符号放在 GNU debuglink 相邻位置；原件哈希不变。
    owner = base / 'analysis'
    shutil.copytree(exe.parent, owner)
    copy = owner / exe.name
    if debug.parent != exe.parent:
        assert not (owner / debug.name).exists()
        shutil.copy2(debug, owner)
    assert digest(copy) == digest(exe) and digest(owner / debug.name) == digest(debug)
    names = set()
    for line in tool('nm', '--defined-only', '--no-demangle', debug).splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[1] in 'tT' and 'm0_summarize' in fields[2]:
            if re.fullmatch(r'[a-zA-Z0-9_.$]{1,220}', fields[2]):
                names.add(fields[2])
    return copy, dict(build_id=identity, crc32=f'{crc:08x}', debug_sha256=digest(debug),
                      native_sha256=digest(copy), candidates=sorted(names))


def run(base, work):
    dest = base / 'native-samples.json'
    assert not dest.exists()
    source = ROOT / 'tests/benchmarks/records.py'
    assert digest(source) == ORIGINAL
    dll, = (base / 'target').glob('release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    arm = dict(cli=digest(base / 'cli-A'), runtime=digest(dll))
    cmd = {'C': [sys.executable, '-B', str(source)]}
    info = publish(base, work, 'records', 'A', arm, True, cmd)
    assert info['source'] == ORIGINAL
    sites = info['pe']['calls']
    assert any(c['caller'] == 'm0_summarize' for c in sites)
    assert any(c['caller'] == 'm0_weight' and c['name'] == 'PyOps.CompareValue' for c in sites)
    print('实际 PE 调用点', [(c['caller'], c['name']) for c in sites], flush=True)
    probe, proof = symbols(cmd['I'][0], work)
    data = dict(schema=1, base=BASE, tree=TREE, harness=os.environ['GITHUB_SHA'], build=info, symbols=proof,
                oracle=ORACLES['records'], python=digest(Path(sys.executable)), tools={},
                inspector=digest(base / 'tool/Inspect.cs'), complete=False)

    def save():
        dest.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    tmp, cwd = work / '解包', work / '空 目录'
    tmp.mkdir()
    cwd.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(work), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    expected = subprocess.check_output(cmd['C'], cwd=cwd, env=env, timeout=60)
    from hashlib import sha256
    assert sha256(expected).hexdigest() == ORACLES['records']
    sample([probe], cwd, env, expected)
    data['unscored'] = {a: sample(cmd[a], cwd, env, expected) for a in 'CIX'}
    rows = [dict(order=s, **{a: sample(cmd[a], cwd, env, expected) for a in s}) for s in
            ('CIX', 'IXC', 'XCI', 'XIC', 'ICX', 'CXI') * 2]
    data['rows'] = rows
    data['levels'] = {a: {k: spread([r[a][k] for r in rows]) for k in rows[0][a]} for a in 'CIX'}
    save()
    tools = data['tools']
    tools['clock_control'] = calibrate(base, 'gprofng', sample_clock)
    save()
    if 'unavailable' not in tools['clock_control']:
        tools['clock'] = attempt(work, sample_clock, probe, expected, 16)
        save()
    tools['ir_control'] = calibrate(base, 'valgrind', sample_ir)
    save()
    if 'unavailable' not in tools['ir_control']:
        tools['ir_whole'] = attempt(work, sample_ir, probe, expected, None)
        save()
        if len(proof['candidates']) == 1 and 'ir' in tools['ir_whole']:
            tools['ir_scope'] = attempt(work, sample_ir, probe, expected, proof['candidates'][0])
            if 'ir' in tools['ir_scope']:
                assert tools['ir_scope']['ir'] < tools['ir_whole']['ir']
    assert digest(probe) == digest(cmd['I'][0]) == info['native']
    assert digest(cmd['X'][0]) == info['outer'] and digest(source) == ORIGINAL
    assert not git('diff', 'HEAD', '--name-only')
    # 完整采集与发现可解析的应用帧分开判定；未命中不构成零开销结论。
    data['complete'] = True
    data['scope_ir_available'] = 'ir' in tools.get('ir_scope', {})
    data['cpu_frames_available'] = any('m0_summarize' in name for name, _ in
                                       tools.get('clock', {}).get('inclusive_us', []))
    save()
    print('采样能力', {k: t.get('unavailable', 'ok') for k, t in tools.items()}, flush=True)
    print('可用应用 CPU 帧', data['cpu_frames_available'], '局部 Ir', data['scope_ir_available'], flush=True)


if __name__ == '__main__':
    assert __debug__ and sys.version_info[:3] == (3, 12, 13) and host_rid() == 'linux-x64'
    assert git('rev-parse', 'HEAD') == BASE and git('rev-parse', 'HEAD^{tree}') == TREE
    assert not git('diff', 'HEAD', '--name-only') and 'RYUPY_RUNTIME_DIR' not in os.environ
    base = Path(os.environ['RUNNER_TEMP']).resolve()
    if sys.argv[1:] == ['setup']:
        setup(base)
    else:
        assert not sys.argv[1:] and os.geteuid() != 0
        with tempfile.TemporaryDirectory(dir=base) as temp:
            run(base, Path(temp))
