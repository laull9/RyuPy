"""同一 RYUPYOF1 归档的诊断壳；双向逐字核验，不解包或执行外部输入。"""
import mmap
import os
from pathlib import Path
import shutil
import struct
import subprocess
from .inject import instrument


def unique(exe, packed):
    data = packed.read_bytes()
    assert data
    with exe.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as image:
        index = image.find(data)
        assert index >= 0 and image.find(data, index + 1) == -1, '须在外壳中恰好出现一次完整压缩资源'
        return index


def mirror(dist, raw, *, entry=b'app'):
    assert entry in (b'app', b'probe', b'entry') and (dist / entry.decode('ascii')).is_file()
    # 只镜像此已审计的 Linux dist；若出现过滤项等布局变更，外壳逐字核验会拒绝。
    nodes = sorted((p.relative_to(dist).as_posix().encode(), p) for p in dist.rglob('*'))
    assert 0 < len(nodes) <= 100_000
    files = total = 0
    with raw.open('xb') as out:
        out.write(b'RYUPYOF1' + struct.pack('<I', len(entry)) + entry + struct.pack('<I', len(nodes)))
        for name, p in nodes:
            assert not p.is_symlink() and (p.is_file() or p.is_dir())
            assert 0 < len(name) <= 4096
            size = p.stat().st_size if p.is_file() else 0
            out.write(struct.pack('<I', len(name)) + name)
            out.write(struct.pack('<BIQ', p.is_file(), p.stat().st_mode & 0o777, size))
            if p.is_file():
                with p.open('rb') as src:
                    shutil.copyfileobj(src, out)
                files += 1
                total += size
        out.write(b'ENDOF001')
    return dict(nodes=len(nodes), files=files, file_bytes=total, raw=raw.stat().st_size)


def dotnet(root, *args, active=False):
    env = dict(os.environ)
    env.pop('RYUPY_STAGE_TRACE', None)
    if active:
        env['RYUPY_STAGE_TRACE'] = '1'
    result = subprocess.run(['dotnet', *args, '-p:ImportDirectoryBuildProps=false',
                             '-p:ImportDirectoryBuildTargets=false'], cwd=root, env=env,
                            timeout=600, stdout=subprocess.PIPE, text=True)
    if result.returncode:
        print(result.stdout[-4000:], flush=True)
        result.check_returncode()
    return result.stdout


def parser(root, source):
    root.mkdir()
    for f in ['DecodedPayloadStream.cs', 'Payload.cs', 'Tests.cs']:
        shutil.copy2(source / f, root)
    (root / 'Tests.csproj').write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings>'
        '<Nullable>enable</Nullable></PropertyGroup></Project>')
    out = dotnet(root, 'run', '--project', 'Tests.csproj', '-c', 'Release', active=True)
    assert 'onefile 解析器：' in out
    return out.strip().splitlines()[-1]


def republish(source, dist, official, work, diagnostic, *, entry=b'app'):
    work.mkdir()
    for f in ['Program.cs', 'DecodedPayloadStream.cs', 'Payload.cs', 'Pack.cs',
              'Pack.csproj', 'Tests.cs', 'Launcher.csproj']:
        shutil.copy2(source / f, work)
    raw, packed = work / 'payload.raw', work / 'payload.br'
    stats = mirror(dist, raw, entry=entry)
    dotnet(work, 'run', '--project', 'Pack.csproj', '-c', 'Release', '-p:BaseIntermediateOutputPath=obj-pack/')
    raw.unlink()
    stats['stock_offset'] = unique(official, packed)
    stats['compressed'] = packed.stat().st_size
    if entry in (b'probe', b'entry'):
        from hashlib import sha256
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
