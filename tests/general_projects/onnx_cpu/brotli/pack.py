"""仅在干净临时树中比较 Brotli 质量，保留未插桩启动器和独立计时启动器。"""
from pathlib import Path
import shutil
import subprocess
import time

from ..stages.inject import instrument
from ..stages.pack import dotnet, mirror, parser, unique


PROFILES = dict(S='Optimal', A='1', B='6', C='9')


def tool(source, root):
    # 使用同版本的严格 DecodedPayloadStream，要求压缩帧恰好结束。
    root.mkdir()
    shutil.copy2(source / 'Pack.csproj', root)
    code = (source / 'DecodedPayloadStream.cs').read_text()
    (root / 'Pack.cs').write_text('using System;\nusing System.IO;\n' + code + '\n' +
                                  Path(__file__).with_name('Quality.cs').read_text())
    dotnet(root, 'build', 'Pack.csproj', '-c', 'Release')
    return root / 'bin/Release/net10.0/Pack.dll'


def encode(exe, root, profile):
    out = subprocess.run(['dotnet', exe, profile], cwd=root, check=True,
                         stdout=subprocess.PIPE, timeout=600).stdout
    assert int(out) > 0
    return int(out)


def negatives(exe, root):
    # 独立小输入上的同长度篡改、长短错配、压缩截断与尾随；不改正式产物。
    root.mkdir()
    raw = root / 'payload.raw'
    packed = root / 'payload.br'
    plain = b'case' * 65536
    checks = 0
    for profile in PROFILES.values():
        raw.write_bytes(plain)
        encode(exe, root, profile)
        good = packed.read_bytes()
        for data, br in [(plain[:-1] + b'X', good), (plain[:-1], good), (plain + b'X', good),
                         (plain, good[:-1]), (plain, good + b'X')]:
            raw.write_bytes(data)
            packed.write_bytes(br)
            r = subprocess.run(['dotnet', exe, 'verify', raw, packed], cwd=root,
                               capture_output=True, timeout=30)
            assert (r.returncode, r.stdout, r.stderr) == (7, b'', b'REJECT\n'), r
            checks += 1
    return checks


def publish(source, root, packed, dest, probe):
    root.mkdir()
    for f in ('Program.cs', 'Payload.cs', 'DecodedPayloadStream.cs', 'Launcher.csproj'):
        shutil.copy2(source / f, root)
    if probe:
        instrument(root)
    shutil.copy2(packed, root / 'payload.br')
    t = time.perf_counter_ns()
    dotnet(root, 'publish', 'Launcher.csproj', '-c', 'Release', '-r', 'linux-x64',
           '--self-contained', 'true', '-o', 'publish', '-p:BaseIntermediateOutputPath=obj-publish/')
    duration = time.perf_counter_ns() - t
    dest.parent.mkdir(parents=True)
    shutil.copy2(root / 'publish/RyuPyOneFile', dest)
    shutil.rmtree(root)
    return duration


def products(source, dist, official, work, exe):
    work.mkdir()
    raw, packed = work / 'payload.raw', work / 'payload.br'
    sizes = mirror(dist, raw)
    helper = tool(source, work / 'tools')
    controls = negatives(helper, work / 'controls')
    test = work / 'test'
    test.mkdir()
    for f in ('Program.cs', 'Payload.cs', 'DecodedPayloadStream.cs', 'Tests.cs'):
        shutil.copy2(source / f, test)
    instrument(test)
    checked = parser(work / 'stock_parser', source)
    assert checked == parser(work / 'probe_parser', test)
    rows = {}
    for a, profile in PROFILES.items():
        stats = rows[a] = dict(sizes, profile=profile, pack_ns=encode(helper, work, profile),
                               compressed=packed.stat().st_size)
        if a == 'S':
            assert official == exe[a]
        else:
            stats['publish_ns'] = publish(source, work / 'release', packed, exe[a], False)
        stats.update(offset=unique(exe[a], packed), outer_bytes=exe[a].stat().st_size)
        stats['probe_publish_ns'] = publish(source, work / 'trace', packed, exe[a.lower()], True)
        stats.update(probe_offset=unique(exe[a.lower()], packed),
                     probe_bytes=exe[a.lower()].stat().st_size)
        print('Brotli', a, stats, flush=True)
    shutil.rmtree(work)
    return dict(parser=checked, extra_negatives=controls, profiles=rows)
