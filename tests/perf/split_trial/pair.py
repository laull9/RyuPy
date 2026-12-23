"""真实 Linux OneFile 配对。逐次启动；不把子进程统计、重定位或构建混入样本。"""
import json
import os
from pathlib import Path
import random
import resource
import shutil
from statistics import median, quantiles
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(ROOT / 'tests')]
from aot_hotspot_pair import execution_orders
from aot_pair_evidence import save_manifest
from benchlib import measure
from benchlib.artifact import image_header, host_rid
from cpython.onefile_support import audit_onefile_output
from cpython.support import check_generated_entry

SEED = 791633
RUNS = 30


def summarize(samples, orders, key):
    def quant(values):
        p = quantiles(values, n=10, method='inclusive')
        return dict(p10=p[0], p50=median(values), p90=p[8])
    values = {arm: [s[arm][key] for s in samples] for arm in ('A', 'B', 'CP')}
    ratios = [b/a for a, b in zip(values['A'], values['B'], strict=True)]
    return dict(arms={a: quant(v) for a, v in values.items()}, ratio=quant(ratios),
                wins=sum(r < 1 for r in ratios),
                order={label: quant([r for r, order in zip(ratios, orders, strict=True)
                                     if order.index(label[0]) < order.index(label[1])])
                       for label in ('AB', 'BA')})


def build(work, output, src, cli, arm):
    name = src.stem
    root = work / ('build-' + arm)
    command = [str(cli), str(src), '--native', '--onefile', '-o', str(root)]
    start = time.monotonic_ns()
    run = subprocess.run(command, cwd=work, check=True, capture_output=True, timeout=1200)
    build_ns = time.monotonic_ns() - start
    exe = audit_onefile_output(root, name)
    check_generated_entry(run.stderr, exe)
    assert not exe.is_symlink() and not exe.parent.is_symlink() and os.access(exe, os.X_OK)
    image_header(exe, 'linux-x64')
    inner = root / (name + '.dist') / name
    image_header(inner, 'linux-x64')
    save_manifest(inner, output / 'manifests', arm, name)
    dest = work / ('搬迁 空格 ' + arm) / name
    dest.parent.mkdir()
    shutil.copy2(exe, dest)
    assert dest.read_bytes() == exe.read_bytes()
    shutil.rmtree(root)
    return [str(dest)], dict(command=command, ns=build_ns, size=dest.stat().st_size)


def case(work, output, src, clis, build_order):
    name = src.stem
    tmp = work / '解包'
    tmp.mkdir()
    env = dict(PATH='/nonexistent', HOME=str(work), TMPDIR=str(tmp), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
    commands = {'CP': [sys.executable, '-B', str(src)]}
    oracle = measure.run_once(commands['CP'], env, work, None)
    assert oracle.exit_code == 0 and not oracle.stderr and oracle.stdout
    (output / (name + '.stdout')).write_bytes(oracle.stdout)
    # CP 持续读取冻结原件；原生产物从副本编译，计时前删除副本和两臂构建树。
    inputs = work / '源码 输入'
    inputs.mkdir()
    entry = inputs / src.name
    shutil.copyfile(src, entry)
    assert entry.read_bytes() == src.read_bytes()
    native_cwd = work / '空 工作目录'
    native_cwd.mkdir()
    builds = {}
    for arm in build_order:
        commands[arm], builds[arm] = build(work, output, entry, clis[arm], arm)
    shutil.rmtree(inputs)

    def check(arm, stats=False):
        def cpu():
            r = resource.getrusage(resource.RUSAGE_CHILDREN)
            return r.ru_utime + r.ru_stime
        start = cpu()
        cwd = work if arm == 'CP' else native_cwd
        sample = measure.run_once(commands[arm], env, cwd, 'RYUPY_STATS' if stats else None)
        used = cpu() - start
        assert (sample.exit_code, sample.stdout, sample.stderr) == (0, oracle.stdout, b''), (
            name, arm, sample.exit_code, sample.stdout[:512], sample.stderr[:1024])
        assert not list(tmp.iterdir()) and not list(native_cwd.iterdir()), '遗留解包目录或运行目录副作用'
        if stats:
            assert {'main_ms', 'alloc_bytes'} <= sample.stats.keys()
            return sample.stats
        assert not sample.stats and sample.max_rss_bytes and used > 0
        return dict(wall_ms=sample.wall_ms, cpu_ms=used * 1000, peak_bytes=sample.max_rss_bytes)

    row = dict(case=name, builds=builds, build_order=build_order)
    warm, *orders = execution_orders(RUNS, balanced=True)
    rng = random.Random(SEED)
    rng.shuffle(orders)
    row['untimed_check'] = {arm: check(arm) for arm in warm}
    if name == 'split_negative':
        return row
    samples = [{arm: check(arm) for arm in order} for order in orders]
    row.update(orders=orders, samples=samples,
               summary={k: summarize(samples, orders, k) for k in ('wall_ms','cpu_ms','peak_bytes')},
               diagnostic=[{arm: check(arm, True) for arm in order} for order in ('AB','BA','BA','AB')])
    print(name, row['summary'], flush=True)
    return row


def main():
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    a, b, out = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    assert not out.is_relative_to(ROOT) and a.read_bytes() != b.read_bytes()
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    report = dict(revision=os.environ['GITHUB_SHA'], seed=SEED, cli=[str(a),str(b)],
                  mode='Linux native OneFile, default compression, new processes; warm pages, not cold disk',
                  peak='Linux wait4 max RSS; not combined tree', stats='instrumented inner app only', rows=[])
    for i, src in enumerate([ROOT / 'tests/benchmarks/records.py', ROOT / 'tests/benchmarks/strings.py',
                             HERE / 'sparse.py', HERE / 'split_negative.py']):
        with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as folder:
            report['rows'].append(case(Path(folder), out, src, {'A': a, 'B': b}, 'AB' if i%2==0 else 'BA'))
        (out / 'pair.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
