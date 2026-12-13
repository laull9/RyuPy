"""使用既有测试镜像器与探针；records 入口比旧 ONNX app 入口更长。"""
from hashlib import sha256
import shutil
from onnx_cpu.stages.inject import instrument
from onnx_cpu.stages.pack import dotnet, mirror, parser, unique


def archive(dist, raw):
    # 只改镜像器硬编码的入口字段，不改节点表、压缩设置或产品。外壳必须整段逐字唯一。
    assert (dist / 'records').is_file()
    temp = raw.with_suffix('.temp')
    stats = mirror(dist, temp)
    with temp.open('rb') as old, raw.open('xb') as out:
        assert old.read(15) == b'RYUPYOF1\x03\0\0\0app'
        out.write(b'RYUPYOF1\x07\0\0\0records')
        shutil.copyfileobj(old, out)
    temp.unlink()
    assert raw.stat().st_size == stats['raw'] + 4
    return dict(stats, raw=raw.stat().st_size, raw_sha256=sha256(raw.read_bytes()).hexdigest())


def republish(source, dist, official, work, diagnostic):
    work.mkdir()
    for f in ['Program.cs', 'DecodedPayloadStream.cs', 'Payload.cs', 'Pack.cs',
              'Pack.csproj', 'Tests.cs', 'Launcher.csproj']:
        shutil.copy2(source / f, work)
    raw, packed = work / 'payload.raw', work / 'payload.br'
    stats = archive(dist, raw)
    dotnet(work, 'run', '--project', 'Pack.csproj', '-c', 'Release', '-p:BaseIntermediateOutputPath=obj-pack/')
    stats['stock_offset'] = unique(official, packed)
    stats['compressed'] = packed.stat().st_size
    stats['compressed_sha256'] = sha256(packed.read_bytes()).hexdigest()
    instrument(work)
    stats['parser'] = parser(work / 'parser', source)
    assert stats['parser'] == parser(work / 'instrumented', work)
    dotnet(work, 'publish', 'Launcher.csproj', '-c', 'Release', '-r', 'linux-x64',
           '--self-contained', 'true', '-o', 'publish', '-p:BaseIntermediateOutputPath=obj-publish/')
    diagnostic.parent.mkdir()
    shutil.copy2(work / 'publish/RyuPyOneFile', diagnostic)
    stats['probe_offset'] = unique(diagnostic, packed)
    stats['probe_size'] = diagnostic.stat().st_size
    shutil.rmtree(work)
    return stats
