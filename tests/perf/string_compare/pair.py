"""原始目录对照与另建的默认 OneFile 对照分开记账；不把内层差异算成打包收益。"""
from collections import Counter
from itertools import permutations
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile

# 调用方已固定 cwd 为干净的 A 树；不借用实验分支上的后续基准或归档器。
ROOT = Path.cwd()
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / 'tests/perf')]
from overlay import BASE, TREE, RESULT, git
from records_profile.attribution import ORIGINAL, build, digest, host_rid, spread
from records_profile.payload import archive, dotnet, unique
from records_pack.timing import sample, contrast, ORACLE
from onnx_cpu.report_pair import summarize

ARMS = 'CABXY'
SEED = 49052161685
CASES = ['bigint', 'fib', 'records', 'strings']


def schedule():
    # 五臂 Williams 方阵加逆序；三组共 30 轮，每臂在各位置、每对有向邻居均出现六次。
    rng = random.Random(SEED)
    orders = []
    for _ in range(3):
        names = list(ARMS)
        rng.shuffle(names)
        block = [''.join(names[(i + j) % 5] for j in (0, 1, 4, 2, 3)) for i in range(5)]
        block += [s[::-1] for s in block]
        rng.shuffle(block)
        orders.extend(block)
    assert all(Counter(col) == Counter({a: 6 for a in ARMS}) for col in zip(*orders, strict=True))
    assert Counter((x, y) for s in orders for x, y in zip(s, s[1:])) == Counter(
        {p: 6 for p in permutations(ARMS, 2)})
    return orders


def package(inner, outer, root):
    # 以发布目录逐字镜像，再用冻结版默认压缩器确认整条资源只出现一次。
    root.mkdir()
    for name in ('Pack.cs', 'Pack.csproj'):
        shutil.copyfile(ROOT / 'runtime/RyuPy.OneFile' / name, root / name)
    info = archive(inner.parent, root / 'payload.raw')
    dotnet(root, 'run', '--project', 'Pack.csproj', '-c', 'Release')
    packed = root / 'payload.br'
    return dict(info, offset=unique(outer, packed), compressed=packed.stat().st_size,
                compressed_sha256=digest(packed))


def directory(path):
    raw = json.loads(path.read_text())
    assert raw['runs'] == 30 and raw['warmup'] == 1
    assert sorted(row['name'] for row in raw['rows']) == CASES
    summary = {}
    for row in raw['rows']:
        orders = row['execution_order']
        assert Counter(map(tuple, orders)) == Counter({p: 5 for p in permutations(('CP', 'A', 'B'))})
        times = {k: [v['ms'] for v in row['samples'][k]] for k in ('CP', 'A', 'B')}
        assert all(len(v) == 30 and min(v) > 0 for v in times.values())
        pairs = [dict(A={'ms': a}, B={'ms': b}, order='AB' if order.index('A') < order.index('B') else 'BA')
                 for a, b, order in zip(times['A'], times['B'], orders, strict=True)]
        summary[row['name']] = dict(ms={k: spread(v) for k, v in times.items()},
                                    paired=summarize(pairs, 'ms'))
    return summary


def run(work, out, clis):
    src = ROOT / 'tests/benchmarks/records.py'
    assert git('rev-parse', 'HEAD') == BASE and git('rev-parse', 'HEAD^{tree}') == TREE
    assert not git('diff', 'HEAD', '--name-only') and digest(src) == ORIGINAL
    data = dict(schema=1, base=BASE, base_tree=TREE, candidate_tree=RESULT, harness=os.environ['GITHUB_SHA'],
                oracle=ORACLE, seed=SEED,
                memory='未测；directory.json 是旧格式，不使用其中的 RSS 字段。',
                source={k: digest(src.with_name(k + '.py')) for k in CASES},
                python=digest(Path(sys.executable)), cli={a: digest(p) for a, p in clis.items()},
                roles=dict(C='CPython', A='A inner', B='B inner', X='A OneFile', Y='B OneFile'),
                directory=directory(out.with_name('directory.json')), builds={})
    assert data['cli']['A'] != data['cli']['B']
    cmd = {'C': [sys.executable, '-B', str(src)]}
    # 目录先 A 后 B；独立单文件反序构建。每个内层是它对应外壳中的同一份 ELF。
    for a, shell in ('BY', 'AX'):
        outer, inner, info = build(clis[a], src.read_bytes(), work, a)
        assert info['source_sha256'] == ORIGINAL
        info['payload'] = package(inner, outer, work / ('核验 ' + a))
        data['builds'][a] = info
        cmd[a], cmd[shell] = [inner], [outer]
    assert data['builds']['A']['inner_sha256'] != data['builds']['B']['inner_sha256']
    out.write_text(json.dumps(data, indent=2))
    tmp, cwd = work / '解包', work / '空 目录'
    tmp.mkdir()
    cwd.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(work), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')

    def collect(order):
        def timed(arm):
            result = sample(cmd[arm], cwd, env)
            result.pop('peak_kib')
            return result
        return dict(order=order, **{a: timed(a) for a in order})

    data['unscored'] = collect(ARMS)
    rows = data['rows'] = [collect(order) for order in schedule()]
    data['levels'] = {a: {k: spread([r[a][k] for r in rows])
                          for k in ('exit_ns', 'cpu_ns', 'first_byte_ns')} for a in ARMS}
    data['paired'] = {x + y: contrast(rows, x, y) for x, y in ('AB', 'XY', 'CA', 'CB', 'CX', 'CY', 'AX', 'BY')}
    assert digest(src) == ORIGINAL
    for a, shell in ('BY', 'AX'):
        assert data['cli'][a] == digest(clis[a])
        assert data['builds'][a]['inner_sha256'] == digest(cmd[a][0])
        assert data['builds'][a]['outer_sha256'] == digest(cmd[shell][0])
    data['complete'] = True
    out.write_text(json.dumps(data, indent=2))
    for name, row in data['directory'].items():
        print(name, '独立目录整程', row['paired'])
    for pair in ('AB', 'XY'):
        print(pair, '同次发布物整程', data['paired'][pair]['exit_ns'])


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    dest = Path(sys.argv[3]).resolve()
    assert not dest.exists() and not dest.is_relative_to(ROOT) and 'RYUPY_RUNTIME_DIR' not in os.environ
    with tempfile.TemporaryDirectory(dir=dest.parent.parent) as tmp:
        run(Path(tmp), dest, {k: Path(v).resolve(strict=True) for k, v in zip('AB', sys.argv[1:3], strict=True)})
