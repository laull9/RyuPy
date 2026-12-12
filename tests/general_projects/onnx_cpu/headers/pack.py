"""只向临时 SDK 工程写入候选，不改变正式产品或归档格式。"""
from pathlib import Path
import shutil

from ..stages.pack import dotnet, mirror, parser, unique

HEADER = '''            byte kind = reader.ReadByte();
            uint mode = reader.ReadUInt32();
            ulong size = reader.ReadUInt64();'''
ONE_READ = '''            stream.ReadExactly(header);
            byte kind = header[0];
            uint mode = BinaryPrimitives.ReadUInt32LittleEndian(header[1..5]);
            ulong size = BinaryPrimitives.ReadUInt64LittleEndian(header[5..]);'''


def candidate(source, target):
    assert source.name == target.name == "Payload.cs" and source.resolve() != target.resolve()
    text = source.read_text(encoding='utf-8')
    loop = '        for (uint i = 0; i < count; i++)'
    assert text.count(HEADER) == text.count(loop) == 1 and not target.exists()
    text = 'using System.Buffers.Binary;\n' + text.replace(HEADER, ONE_READ)
    target.write_text(text.replace(loop, '        Span<byte> header = stackalloc byte[13];\n' + loop),
                      encoding='utf-8')


def checks(source, work, variant=None):
    transform = variant.candidate if variant else candidate
    work.mkdir()
    modified = work / 'modified'
    modified.mkdir()
    for name in ['Tests.cs', 'DecodedPayloadStream.cs']:
        shutil.copy2(source / name, modified)
    transform(source / 'Payload.cs', modified / 'Payload.cs')
    original = parser(work / 'stock', source)
    assert original == parser(work / 'candidate', modified)
    project = ('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
               '<TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings>'
               '<Nullable>enable</Nullable></PropertyGroup></Project>')
    results = []
    for key, directory in [('A', source), ('B', modified)]:
        root = work / key
        root.mkdir()
        for file in ['Payload.cs', 'DecodedPayloadStream.cs']:
            shutil.copy2(directory / file, root)
        shutil.copy2(Path(__file__).with_name('Probe.cs'), root)
        (root / 'Probe.csproj').write_text(project)
        dotnet(root, 'build', 'Probe.csproj', '-c', 'Release')
        results.append(dotnet(root, 'bin/Release/net10.0/Probe.dll'))
    assert results[0] == results[1] and results[0].startswith('parity '), results
    result = dict(existing=original, additional=results[0].splitlines()[0])
    if variant:
        result['large'] = variant.extra(work, modified, source, project)
    shutil.rmtree(work)
    return result


def publish(source, dist, original, work, dest, variant=None):
    transform = variant.candidate if variant else candidate
    work.mkdir()
    for name in ['Program.cs', 'DecodedPayloadStream.cs', 'Pack.cs', 'Pack.csproj', 'Launcher.csproj']:
        shutil.copy2(source / name, work)
    transform(source / 'Payload.cs', work / 'Payload.cs')
    raw, packed = work / 'payload.raw', work / 'payload.br'
    stats = mirror(dist, raw)
    # 直接运行 Pack.dll，避免将 MSBuild 参数传给 balanced 入口。
    if variant:
        variant.encode(work)
        stats.update(variant.coverage(dist, packed))
    else:
        dotnet(work, 'run', '--project', 'Pack.csproj', '-c', 'Release', '-p:BaseIntermediateOutputPath=obj-pack/')
    raw.unlink()
    stats.update(stock_offset=unique(original, packed), compressed=packed.stat().st_size)
    dotnet(work, 'publish', 'Launcher.csproj', '-c', 'Release', '-r', 'linux-x64',
           '--self-contained', 'true', '-o', 'publish', '-p:BaseIntermediateOutputPath=obj-publish/')
    dest.parent.mkdir()
    shutil.copy2(work / 'publish/RyuPyOneFile', dest)
    assert stats['stock_offset'] == unique(original, packed)
    stats.update(candidate_offset=unique(dest, packed),
                 stock_bytes=original.stat().st_size, candidate_bytes=dest.stat().st_size)
    shutil.rmtree(work)
    return stats
