"""只在显式 Linux 诊断下运行，同一 FastAPI 发布的 D/S 与私有计时壳 I/T。"""
from hashlib import sha256
from itertools import islice
import json
from pathlib import Path
from statistics import median

from onnx_cpu.stages.pack import republish
from onnx_cpu.stages.trace import contrast, phases, schedule
from tcp_load import check_db, check_process, load, stats, PLAYERS, READS


def digest(path):
    with path.open('rb') as src:
        h = sha256()
        for chunk in iter(lambda: src.read(1024 * 1024), b''):
            h.update(chunk)
        return h.hexdigest()


def prepare(root, work, dist, official, entry):
    assert entry.name == 'probe.py' and official.name == 'probe'
    assert digest(entry) == digest(Path(__file__).with_name('server_probe.py'))
    archive = republish(root / 'runtime/RyuPy.OneFile', dist, official, work / 'mirror',
                        work / '诊断 空格' / 'probe', entry=b'probe')
    archive.update(inner_sha256=digest(dist / 'probe'), entry_sha256=digest(entry),
                   private_provider_sha256=digest(dist / 'cpython-provider.json'),
                   official_sha256=digest(official))
    return archive


def measure(args, work, products, archive, env, expected, live, exercise):
    profile = json.loads(args.profile.read_bytes())
    assert profile['schema'] == 2 and profile['delegated_entry'] and not profile['strip_debug']
    assert profile['entry_sha256'] == archive['entry_sha256']
    assert profile['cli_sha256'] == digest(args.ryupy)
    assert profile['products'] == {mode: digest(exe) for mode, exe in products.items()}
    assert profile['products']['onefile'] == archive['official_sha256']
    assert 'RYUPY_STAGE_TRACE' not in env
    assert not any((work / name).exists() for name in
                   ('inputs', 'mirror', 'build-onefile', 'build-standalone'))
    diagnostic = work / '诊断 空格' / 'probe'
    exe = dict(D=products['standalone'], S=products['onefile'], I=diagnostic, T=diagnostic)
    hashes = {arm: digest(path) for arm, path in exe.items()}
    assert len(set(hashes.values())) == 3
    contract = {}
    log = profile['contract']['oracle']['first']['combined_log_sha256']

    def child(arm):
        return dict(env, RYUPY_STAGE_TRACE='1') if arm == 'T' else env

    for arm in 'IT':
        root = work / arm
        root.mkdir()
        receipt = {}
        trace = exercise([diagnostic], 'onefile', root, child(arm), contract=receipt)
        assert trace == expected
        contract[arm] = receipt['onefile']
        for phase in ('first', 'restart'):
            check_process(contract[arm][phase], log)
            path = root / '持久 数据 onefile' / phase / 'stages.bin'
            assert path.exists() == (arm == 'T')

    rows = []
    for i, order in enumerate(['DSIT', 'TISD', *islice(schedule(), 8)]):
        row = dict(order=order)
        for arm in order:
            cwd = work / f'trial-{i}-{arm}'
            db = cwd / 'players.db'
            stamps, metrics = [], {}
            mode = 'standalone' if arm == 'D' else 'onefile'
            with live([exe[arm]], mode, cwd, child(arm), db, [],
                      metrics=metrics, stamps=stamps) as port:
                final, read, write = load(port)
            check_db(db, final)
            check_process(metrics, log)
            assert len(read['latency_ns']) == READS and len(write['latency_ns']) == PLAYERS
            before, ready, exited = stamps
            timing = dict(first_ns=ready-before, exit_ns=exited-before, metrics=metrics,
                          read=stats(read), write=stats(write))
            path = cwd / 'stages.bin'
            if arm == 'T':
                timing.update(phases(path, timing, archive, stamps))
            else:
                assert not path.exists()
            row[arm] = timing
        if i >= 2:
            rows.append(row)
    assert hashes == {arm: digest(path) for arm, path in exe.items()}
    paired = {b + '_over_' + a: contrast(rows, a, b) for a, b in ('DS', 'SI', 'IT', 'ST')}
    breakdown = {key: median(row['T']['stages_ns'][key] for row in rows)
                 for key in rows[0]['T']['stages_ns']}
    print('仅 T 诊断壳，阶段中位数 ns', breakdown, flush=True)
    for name, pair in paired.items():
        print(name, '首响应比', pair['first_ns']['B_over_A'], flush=True)
    with args.stage_report.open('x', encoding='utf-8') as out:
        json.dump(dict(schema=1, scope='linux-x64-stock-fastapi-D/S-official-I/T-probe',
                       profile_sha256=digest(args.profile), images_sha256=hashes, archive=archive,
                       diagnostics=contract, warmups_excluded=2, rows=rows, paired=paired,
                       diagnostic_median_ns=breakdown), out, indent=2)
