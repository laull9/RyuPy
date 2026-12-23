"""额外的单客户端闭环 HTTP/SQLite 负载。由 check.py 在原验收成功后调用。"""
import contextlib
from hashlib import sha256
import http.client
import itertools
import json
import math
from pathlib import Path
import sqlite3
import statistics
import subprocess
import tempfile
import time
import uuid

PLAYERS = 96
READS = 6 * PLAYERS
HERE = Path(__file__).resolve().parent


def verify_versions(python, env, cwd):
    """固定 3.13.3 和依赖；拒绝只看 uvicorn 版本就接受漂移的 ORM/HTTP 栈。"""
    versions = {}
    for path in (HERE.parent / 'requirements.txt', HERE / 'requirements.txt'):
        for raw in path.read_text(encoding='utf-8').splitlines():
            line = raw.strip()
            if not line or line.startswith(('#', '-r ')) or '; sys_platform == "win32"' in line:
                continue
            name, version = line.split('==')
            versions[name] = version
    code = ('import json, platform, sys, importlib.metadata as m; '
            'assert sys.implementation.name == "cpython" and platform.python_version() == "3.13.3"; '
            'print(json.dumps({key: m.version(key) for key in sys.argv[1:]}))')
    result = subprocess.run([python, '-IB', '-c', code, *versions], cwd=cwd, env=env,
                            capture_output=True, check=True, timeout=30)
    assert not result.stderr and json.loads(result.stdout) == versions, (versions, result)
    return versions


def payload(number, prefix):
    return dict(firstName=f'{prefix}{number:03}', lastName='测试', squadNumber=number, position='Forward')


def encode(player):
    return json.dumps(player, ensure_ascii=False, separators=(',', ':')).encode()


def endpoint(number):
    return '/players/squadnumber/' + str(number)


def batch(conn, requests, status):
    """先建立一条连接，整个批次不许重连。测到读完响应体，JSON 校验在批次外。"""
    sock = conn.sock
    assert sock is not None and len(requests) > 0
    headers = {'Content-Type': 'application/json', 'Connection': 'keep-alive'}
    samples = []
    bodies = []
    started = time.perf_counter_ns()
    for method, path, body in requests:
        start = time.perf_counter_ns()
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        content = response.read()
        samples.append(time.perf_counter_ns() - start)
        assert conn.sock is sock and not response.will_close, '连接意外重建'
        assert response.status == status and response.getheader('X-Cache') is None, (
            path, response.status, content[:250])
        if status == 204:
            assert not content
        else:
            assert response.getheader('Content-Type', '').startswith('application/json')
        bodies.append(content)
    elapsed = time.perf_counter_ns() - started
    return bodies, dict(elapsed_ns=elapsed, latency_ns=samples)


def seed(conn):
    ids = range(1, PLAYERS + 1)
    bodies, _ = batch(conn, [('POST', '/players/', encode(payload(n, '初始'))) for n in ids], 201)
    expected = {}
    for n, body in zip(ids, bodies, strict=True):
        row = json.loads(body)
        assert uuid.UUID(row['id']).version == 4
        assert all(row[k] == v for k, v in payload(n, '初始').items())
        expected[n] = row
    assert len({row['id'] for row in expected.values()}) == PLAYERS
    return expected


def check_reads(bodies, numbers, expected):
    for data, n in zip(bodies, numbers, strict=True):
        assert json.loads(data) == expected[n], ('读取了错误记录', n, data[:250])


def check_db(db, expected):
    with contextlib.closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as con:
        assert con.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        rows = con.execute('SELECT squadNumber, id, firstName, lastName, position '
                           'FROM players ORDER BY squadNumber').fetchall()
    assert rows == [(n, row['id'], row['firstName'], row['lastName'], row['position'])
                    for n, row in sorted(expected.items())], 'SQLite 落盘与 HTTP 结果不符'


def load(port):
    # 不用有十分钟内存缓存的 GET /players/；按球衣号查询会话，单条 PUT 独立事务。
    with contextlib.closing(http.client.HTTPConnection('127.0.0.1', port, timeout=10)) as conn:
        conn.connect()
        expected = seed(conn)
        numbers = [1 + (i * 37) % PLAYERS for i in range(READS)]
        reads = [('GET', endpoint(n), None) for n in numbers]
        warm, _ = batch(conn, reads[:32], 200)
        check_reads(warm, numbers[:32], expected)
        bodies, read = batch(conn, reads, 200)
        check_reads(bodies, numbers, expected)
        batch(conn, [('PUT', endpoint(n), encode(payload(n, '预热'))) for n in range(1, 9)], 204)
        # 每行只测一次，值和预热、种子均不相同，缺一条都无法通过外部只读复查。
        writes = [('PUT', endpoint(n), encode(payload(n, '更新'))) for n in numbers[:PLAYERS]]
        _, write = batch(conn, writes, 204)
        for n, row in expected.items():
            row.update(payload(n, '更新'))
        final, _ = batch(conn, reads[:PLAYERS], 200)
        check_reads(final, numbers[:PLAYERS], expected)
    return expected, read, write


def stats(sample):
    values = sorted(sample['latency_ns'])
    assert values and min(values) > 0 and sum(values) <= sample['elapsed_ns']
    return {'rps': len(values) * 1e9 / sample['elapsed_ns'],
            'p50_ms': statistics.median(values) / 1e6,
            'p95_ms': values[math.ceil(0.95 * len(values)) - 1] / 1e6}


def summarize(rows):
    summary = {}
    for mode in rows[0]:
        measures = [row[mode] for row in rows]
        values = {key: [item[key] for item in measures]
                  for key in ('startup_ms', 'work_ms', 'stop_ms', 'process_ms')}
        for phase in ('read', 'write'):
            batches = [stats(item[phase]) for item in measures]
            for key in ('rps', 'p50_ms', 'p95_ms'):
                values[phase + '_' + key] = [b[key] for b in batches]
        summary[mode] = {k: round(statistics.median(v), 3) for k, v in values.items()}
        if mode != 'oracle':
            for phase in ('startup', 'work', 'stop', 'process'):
                key = phase + '_ms'
                summary[mode]['paired_' + phase + '_ratio'] = round(statistics.median(
                    row[mode][key] / row['oracle'][key] for row in rows), 4)
            for phase in ('read', 'write'):
                summary[mode]['paired_' + phase + '_rps_ratio'] = round(statistics.median(
                    stats(row[mode][phase])['rps'] / stats(row['oracle'][phase])['rps']
                    for row in rows), 4)
    return summary


def check_process(record, log):
    assert record['exit_code'] == 0 and record['combined_log_sha256'] == log
    phases = [record[k] for k in ('startup_ms', 'work_ms', 'stop_ms')]
    assert min(phases) > 0 and math.isclose(sum(phases), record['process_ms'], abs_tol=1e-6)


def run_profile(output, work, python, env, products, polluted, live, copy_entry,
                contract, cli=None, strip_debug=False):
    versions = verify_versions(python, env, work)
    if products:
        assert set(products) == {'standalone', 'onefile'}
        orders = list(itertools.permutations(('oracle', 'standalone', 'onefile')))
    else:
        orders = [('oracle',)] * 6
    assert set(contract) == set(orders[0])
    log = contract['oracle']['first']['combined_log_sha256']
    for item in contract.values():
        assert item['http_sha256'] == contract['oracle']['http_sha256']
        for key in ('first', 'restart'):
            check_process(item[key], log)
    rows = []
    for i, order in enumerate(orders):
        row = {}
        for mode in order:
            directory = work / f'load-{i}-{mode}'
            directory.mkdir()
            db = directory / 'players.db'
            metrics = {}
            # CPython 用单独、短寿命的源码副本。产品运行期间不存在该副本或构建输入。
            with contextlib.ExitStack() as stack:
                if mode == 'oracle':
                    temp = stack.enter_context(tempfile.TemporaryDirectory(dir=directory))
                    command = [python, '-B', copy_entry(Path(temp) / 'fixture')]
                    child = env
                else:
                    command = [products[mode]]
                    child = polluted
                with live(command, mode, directory / 'run', child, db, [], metrics=metrics) as port:
                    expected, read, write = load(port)
            check_db(db, expected)
            check_process(metrics, log)
            assert len(read['latency_ns']) == READS and len(write['latency_ns']) == PLAYERS
            row[mode] = dict(metrics, read=read, write=write)
        rows.append(row)
    report = {'schema': 2, 'scope': 'loopback-h11-sequential-keepalive',
              'contract': contract, 'strip_debug': strip_debug, 'delegated_entry': bool(products),
              'python_sha256': sha256(python.read_bytes()).hexdigest(),
              'cli_sha256': sha256(cli.read_bytes()).hexdigest() if cli else None,
              'entry_sha256': sha256((HERE / 'server_probe.py').read_bytes()).hexdigest(),
              'python': '3.13.3', 'versions': versions,
              'products': {name: sha256(path.read_bytes()).hexdigest() for name, path in products.items()},
              'orders': orders, 'samples': rows, 'summary': summarize(rows)}
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False)
    print('HTTP/SQLite PROFILE', json.dumps(report['summary'], sort_keys=True), flush=True)
