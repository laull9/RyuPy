"""实验壳只处理已验证的大文件数据段，保留原格式、逐项索引和错误处理。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import sys

from ..stages.pack import dotnet
from ..report_pair import first

HERE = Path(__file__).parent
LIMIT = 8 << 20


def candidate(source, target):
    assert source.name == target.name == "Payload.cs" and source.resolve() != target.resolve()
    raw = source.read_text()
    anchor = '        byte[] buffer = new byte[128 * 1024];'
    marker = '                ulong remaining = size;'
    end = '                    remaining -= (uint)n;\n                }'
    assert raw.count(anchor) == raw.count(marker) == raw.count(end) == 1
    helper = (HERE / 'Prefetch.cs').read_text()
    assert 'const int Block = 4 << 20;' in helper
    raw = raw.replace(anchor, anchor + '\n        Prefetch? pipe = null;')
    begin = raw.index(marker)
    stop = raw.index(end, begin) + len(end)
    old = '\n'.join('    ' + line for line in raw[begin:stop].splitlines())
    code = """                if (size >= 2 * Prefetch.Block)
                    (pipe ??= new Prefetch()).Copy(stream, output, size, interrupted);
                else
                {
""" + old + '\n                }'
    with target.open('x') as out:
        out.write(raw[:begin] + code + raw[stop:] + '\n' + helper)


def encode(work):
    dotnet(work, 'build', 'Pack.csproj', '-c', 'Release', '-p:BaseIntermediateOutputPath=obj-pack/')
    subprocess.run(['dotnet', 'bin/Release/net10.0/Pack.dll', 'balanced'], cwd=work, check=True, timeout=600)


def coverage(dist, packed):
    sizes = {f.relative_to(dist).as_posix(): f.stat().st_size for f in dist.rglob('*') if f.is_file()}
    large = {name: n for name, n in sizes.items() if n >= LIMIT}
    return dict(eligible_files=len(large), eligible_bytes=sum(large.values()), threshold=LIMIT,
                eligible_sizes=large, eligible_fraction=sum(large.values()) / sum(sizes.values()),
                stream_sha256=hashlib.sha256(packed.read_bytes()).hexdigest())


def extra(root, modified, source, project):
    proof = {}
    for label, src in [('A', source), ('B', modified)]:
        folder = root / ('big-' + label)
        folder.mkdir()
        for f in ['Payload.cs', 'DecodedPayloadStream.cs']:
            shutil.copy2(src / f, folder)
        shutil.copy2(HERE / 'Large.cs', folder)
        if label == 'B':
            shutil.copy2(HERE / 'Fault.cs', folder)
            project = project.replace('<Nullable>', '<DefineConstants>PIPE</DefineConstants><Nullable>')
        (folder / 'Negative.csproj').write_text(project)
        dotnet(folder, 'build', 'Negative.csproj', '-c', 'Release')
        proof[label] = dotnet(folder, 'bin/Release/net10.0/Negative.dll').strip()
    assert proof == {'A': 'large ok', 'B': 'large ok; joined faults ok'}, proof
    return proof


def cancel(api, exe, work, env, arm, entries):
    cwd, temp, child = api.launch(work, env, 'onefile', 'cancel')
    # 只用已逐字核对的 OneFile 私有树（通常 flat），不是 standalone 的 internal/。
    targets = sorted(entries.items(), key=lambda item: -item[1])
    assert targets and all(size >= LIMIT and not Path(name).is_absolute() and
                           '..' not in Path(name).parts for name, size in targets)
    deadline = time.monotonic() + 30
    partial, observed = {}, {}
    with subprocess.Popen([exe, 'first', '8'], cwd=cwd, env=child, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        try:
            proof = None
            while proc.poll() is None and time.monotonic() < deadline:
                roots = list(temp.glob('ryupy-onefile-*'))
                assert len(roots) <= 1
                if roots:
                    for name, total in targets:
                        try:
                            info = (roots[0] / name).stat(follow_symlinks=False)
                        except FileNotFoundError:
                            continue  # 尚未创建，或正在清理
                        key = (name, info.st_dev, info.st_ino)
                        n = observed[name] = info.st_size
                        assert 0 <= n <= total and n >= partial.get(key, 0)
                        if 0 < n < total * 3 // 4:
                            before = partial.setdefault(key, n)
                            if before < n:
                                proc.send_signal(signal.SIGTERM)
                                proof = dict(path=name, expected_bytes=total, partial_bytes=[before, n])
                                break
                if proof:
                    break
                time.sleep(.0005)
            assert proof, ('missed interruption', arm, observed, targets)
            streams = proc.communicate(timeout=30)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
    assert proc.returncode == 143 and streams == (b'', b''), (arm, proc.returncode, streams)
    assert not (cwd / 'host.json').exists() and not any(temp.iterdir())
    return dict(exit_code=proc.returncode, **proof)


def isolated():
    import resource
    from onnx_cpu import run
    exe, work, tag, oracle, config = json.load(sys.stdin)
    # 创建目标子进程前记录监测器实际驻留，避免把 fork 前继承峰值当作载荷占用。
    before = Path('/proc/self/status').read_text().split('VmRSS:')[1].split()[0]
    assert resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss == 0
    row = first(run, [Path(exe)], Path(work), dict(os.environ), 'onefile', tag, oracle, config)
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    row.update(cpu_us=round((u.ru_utime + u.ru_stime) * 1e6), maxrss_kib=u.ru_maxrss,
               observer_rss_kib=int(before))
    assert row['cpu_us'] > 0 and row['maxrss_kib'] > row['observer_rss_kib']
    print(json.dumps(row))


def measured(api, command, work, env, mode, tag, oracle, config):
    # 不能直接 fork 仍持有大型清单的进程再测 ru_maxrss；每轮 exec 轻量监测器，计时起点在其内部。
    assert mode == 'onefile' and len(command) == 1 and api.ROOT == HERE.parents[3]
    args = [str(command[0]), str(work), tag, oracle, {k: config[k] for k in ('shim', 'library')}]
    code = ('import sys; sys.path.insert(0,sys.argv[1]); '
            'from onnx_cpu.prefetch.experiment import isolated; isolated()')
    result = subprocess.run([sys.executable, '-IBS', '-c', code, HERE.parents[1]],
                            env=env, input=json.dumps(args).encode(), check=True,
                            timeout=210, stdout=subprocess.PIPE)
    return json.loads(result.stdout)


def tools(cli):
    return dict(cli_sha256=hashlib.sha256(cli.read_bytes()).hexdigest(),
                sdk=subprocess.check_output(['dotnet', '--version'], text=True).strip(),
                cpu_affinity=len(os.sched_getaffinity(0)),
                cgroup_cpu=Path('/sys/fs/cgroup/cpu.max').read_text().strip()
                if Path('/sys/fs/cgroup/cpu.max').exists() else None,
                temp_fs=subprocess.check_output(['stat', '-f', '-c', '%T', os.environ['TMPDIR']], text=True).strip())
