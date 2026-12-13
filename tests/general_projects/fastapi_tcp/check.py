#!/usr/bin/env python3
"""真实 TCP 项目验收。固定 CPython 即时生成预期；每臂启动两次，验证落盘与退出。"""
import argparse
import contextlib
import filecmp
from hashlib import sha256
import http.client
import json
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from oracle import ROOT, copy_project
from run import invoke, relocate_product
from support import environment, inspect_host_report, provider_data, rid

sys.path.insert(0, str(ROOT / 'tests/aot'))
from manifest_verify import image_header

HOST_STAGES = (['entry-direct-frame'] if sys.platform == 'win32' else []) + [
    'entry-native-entered', 'entry-eval-entered', 'entry-eval-returned',
    'entry-python-refs-released', 'entry-native-returned', 'entry-module-returned',
    'finish-entered', 'finish-exit-returned', 'stop-entered', 'dispose-entered',
    'host-drained', 'gil-acquired', 'module-collection-returned', 'gil-released',
    'native-stop-entered', 'native-stop-returned', 'host-cleared', 'host-report-returned',
]


def stages(path):
    return path.read_text(encoding='ascii').splitlines() if path.is_file() else []


def verify_plain_return(command, mode, work, env):
    "同一包的独立短对照；无 TCP、数据库或第三方导入。"
    cwd = work / ('plain-return-' + mode)
    cwd.mkdir()
    temp = cwd / 'tmp'
    temp.mkdir()
    shutdown = cwd / 'host-shutdown'
    child = dict(env, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    if mode != 'oracle':
        child['RYUPY_CPYTHON_SHUTDOWN_TRACE'] = str(shutdown)
    result = subprocess.run([*command, '--probe-entry-return'], cwd=cwd, env=child,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    lifecycle = stages(cwd / 'lifecycle')
    hosting = stages(shutdown)
    code = result.returncode
    assert (code == 0 and result.stdout.splitlines() == [b'plain delegated entry returned']
            and not result.stderr and lifecycle == ['entry-only-return', 'python-atexit']
            and hosting == ([] if mode == 'oracle' else HOST_STAGES)), (
        mode, '仅返回对照', code, f'0x{code & 0xffffffff:08X}',
        lifecycle, hosting, result.stdout, result.stderr)
    if mode == 'onefile':
        assert not any(temp.iterdir()), list(temp.iterdir())
    print(mode, '仅返回对照通过', flush=True)



def request(port, record, method, path, status, body=None, cache=None):
    """不经过代理或浏览器，核对状态、JSON 和应用缓存响应头。"""
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    try:
        conn.request(method, path, None if body is None else json.dumps(body).encode(),
                     {'Content-Type': 'application/json', 'Connection': 'close'})
        response = conn.getresponse()
        data = response.read()
        assert response.status == status, (method, path, response.status, data)
        if cache:
            assert response.getheader('X-Cache') == cache
        if status == 204:
            assert not data
        else:
            assert response.getheader('Content-Type').startswith('application/json')
        record.append([method, path, response.status, response.getheader('X-Cache'),
                       data.decode('utf-8')])
        return json.loads(data) if data else None
    finally:
        conn.close()


def wait_port(process, cwd, deadline):
    while process.poll() is None and time.monotonic() < deadline:
        if (cwd / 'port').exists():
            port = int((cwd / 'port').read_text(encoding='ascii'))
            assert 0 < port < 65536
            return port
        time.sleep(0.01)
    raise AssertionError(('启动超时或提前退出', process.poll()))


@contextlib.contextmanager
def live(command, mode, cwd, env, db, records, *, metrics=None, observe=None, stamps=None, reap=None):
    """每个进程使用独立临时目录。强杀只用于回收失败用例，不算通过。"""
    cwd.mkdir()
    temp = cwd / 'tmp'
    temp.mkdir()
    report = cwd / 'host.json'
    shutdown = cwd / 'host-shutdown'
    child = dict(env, DATABASE_URL='sqlite+aiosqlite:///' + db.as_posix(),
                 TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    if mode != 'oracle':
        child['RYUPY_CPYTHON_REPORT'] = str(report)
        child['RYUPY_CPYTHON_SHUTDOWN_TRACE'] = str(shutdown)
    started = time.monotonic()
    log = cwd / 'server.log'
    with log.open('wb') as stream:
        process = subprocess.Popen(command, cwd=cwd, env=child, stdin=subprocess.DEVNULL,
                                   stdout=stream, stderr=subprocess.STDOUT)
        try:
            port = wait_port(process, cwd, started + 90)
            assert request(port, records, 'GET', '/health', 200) == {'status': 'ok'}
            ready = time.monotonic()
            if metrics is not None:
                metrics['startup_ms'] = 1000 * (ready - started)
            if observe is not None:
                observe(process.pid)
            yield port
            finished = time.monotonic()
            assert process.poll() is None
            (cwd / 'stop').touch()
            code = process.wait(timeout=30) if reap is None else reap(process, metrics)
            if metrics is not None:
                exited = time.monotonic()
                if stamps is not None:
                    stamps.extend(round(t * 10**9) for t in (started, ready, exited))
                metrics.update(work_ms=1000 * (finished - ready), stop_ms=1000 * (exited - finished),
                               process_ms=1000 * (exited - started), exit_code=code)
            assert code == 0, (mode, cwd.name, code, f'0x{code & 0xffffffff:08X}')
            print(mode, cwd.name, '启动至首次健康响应 ms', round(1000 * (ready - started), 2),
                  '后续请求合计 ms', round(1000 * (finished - ready), 2), flush=True)
        except BaseException:
            code = process.poll()
            if code is None:
                process.kill()
                process.wait(timeout=10)
            milestones = stages(cwd / 'lifecycle')
            host_stages = stages(shutdown)
            print(f'{mode}/{cwd.name}: pid={process.pid}, returncode={code!r}, '
                  f'lifecycle={milestones!r}, host_shutdown={host_stages!r}, host_report={report.is_file()}',
                  file=sys.stderr)
            output = log.read_text(encoding='utf-8', errors='replace')
            print(output or '(无子进程输出)', file=sys.stderr)
            raise
    observed = stages(cwd / 'lifecycle')
    assert observed == ['stop-observed', 'uvicorn-returned', 'dispose-started',
                        'dispose-finished', 'event-loop-closed', 'python-atexit'], observed
    assert log.read_bytes().splitlines() == [b'lifespan closed; database disposed'], log.read_bytes()
    if metrics is not None:
        metrics['combined_log_sha256'] = sha256(log.read_bytes()).hexdigest()
    with socket.socket() as sock:
        sock.settimeout(2)
        assert sock.connect_ex(('127.0.0.1', port)) != 0, '退出后仍在监听'
    if mode != 'oracle':
        host_stages = stages(shutdown)
        assert host_stages == HOST_STAGES, host_stages
        root = temp if mode == 'onefile' else command[0].parent / 'internal'
        host = inspect_host_report(report, root)
        for name in ('uvicorn', 'h11', 'fastapi', 'aiosqlite', 'sqlalchemy', 'pydantic_core._pydantic_core'):
            assert host['module_paths'].get(name), name
        if mode == 'onefile':
            assert not any(temp.iterdir()), list(temp.iterdir())


def verify_sigint(command, mode, work, env):
    """同一包和对照在独立子进程中验证真实中断及 exec 继承忽略设置。"""
    if sys.platform not in ('linux', 'darwin'):
        return
    cwd = work / ('sigint-' + mode)
    cwd.mkdir()
    temp = cwd / 'tmp'
    temp.mkdir()
    child = dict(env, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    for action in ('default', 'ignore'):
        argv = [*command, '--probe-sigint-' + action]
        if action == 'ignore':
            argv = ['/bin/sh', '-c', 'trap "" INT; exec "$@"', 'sigint', *argv]
        completed = invoke(argv, cwd, child, timeout=30)
        assert completed.stdout == f'SIGINT {action}: ok\n'.encode() and not completed.stderr
        if mode == 'onefile':
            assert not any(temp.iterdir()), list(temp.iterdir())


def check_db(db, expected):
    """独立只读连接证明确实写入指定外部库，且两次启动之间 UUID 未变。"""
    with contextlib.closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as con:
        assert con.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        rows = con.execute('SELECT id, firstName, squadNumber FROM players').fetchall()
        assert rows == expected, rows


def exercise(command, mode, work, env, *, observe=None, contract=None):
    timings = {'first': {}, 'restart': {}} if contract is not None else None
    records = []
    data = work / ('持久 数据 ' + mode)
    data.mkdir()
    db = data / 'players.db'
    player = dict(firstName='兼容', lastName='测试', squadNumber=91, position='Forward')
    squad = '/players/squadnumber/91'
    with live(command, mode, data / 'first', env, db, records, observe=observe,
              metrics=timings and timings['first']) as port:
        schema = request(port, records, 'GET', '/openapi.json', 200)
        assert '/players/' in schema['paths']
        request(port, records, 'POST', '/players/', 422, {})
        created = request(port, records, 'POST', '/players/', 201, player)
        identity = created['id']
        assert uuid.UUID(identity).version == 4
        assert request(port, records, 'GET', '/players/' + identity, 200)['firstName'] == '兼容'
        request(port, records, 'POST', '/players/', 409, player)
        for cache in ('MISS', 'HIT'):
            rows = request(port, records, 'GET', '/players/', 200, cache=cache)
            assert len(rows) == 1 and rows[0]['id'] == identity
        player['firstName'] = '更新'
        request(port, records, 'PUT', squad, 204, player)
    check_db(db, [(identity, '更新', 91)])
    with live(command, mode, data / 'restart', env, db, records, observe=observe,
              metrics=timings and timings['restart']) as port:
        restored = request(port, records, 'GET', squad, 200)
        assert restored['id'] == identity and restored['firstName'] == '更新'
        request(port, records, 'DELETE', squad, 204)
        request(port, records, 'GET', squad, 404)
        assert request(port, records, 'GET', '/players/', 200) == []
    check_db(db, [])
    # 仅替换已跨进程验证的同一随机主键，所有响应体含 OpenAPI 均按原文比较。
    trace = json.dumps(records, ensure_ascii=False).replace(identity, '<uuid>')
    if contract is not None:
        contract[mode] = dict(timings, http_sha256=sha256(trace.encode('utf-8')).hexdigest())
    return trace


def verify_products(products, work, env, expected, contract=None):
    failures = []
    for mode, exe in products.items():
        # 已构建和搬迁的模式独立验收。一项失败不跳过另一项，但整次验证仍失败。
        for label, check in [('仅返回', verify_plain_return), ('SIGINT', verify_sigint)]:
            try:
                check([exe], mode, work, env)
            except Exception:
                failures.append((mode, label))
                traceback.print_exc()
        try:
            actual = exercise([exe], mode, work, env, contract=contract)
            assert actual == expected, mode + ' 与 CPython HTTP 记录不一致'
            print(mode, '搬迁后 TCP、跨进程持久化和关闭合同通过', flush=True)
        except Exception:
            failures.append((mode, 'TCP'))
            traceback.print_exc()
    assert not failures, ('产物验证失败', failures)


def verify_stripped(data, mode):
    """必须来自本次真实发布报告；保留两种加载名，核对重定位后均比原件小。"""
    config = json.loads((data / 'cpython-provider.json').read_text(encoding='utf-8'))
    proof = config['libpython_strip_debug']
    assert proof['phase'] == 'before_native_relocation' and proof['source_and_staged_copies_identical'], proof
    assert proof['paths'] == ['python/lib/libpython3.13.so.1.0', 'python/lib/libpython3.13.so'], proof
    before, after = proof['bytes_per_file_before'], proof['bytes_per_file_after']
    actual = []
    recorded = {row['path']: row['bytes'] for row in config['files']}
    for name in proof['paths']:
        path = data / name
        assert path.is_file() and not path.is_symlink(), path
        size = path.stat().st_size
        assert 0 < after <= size < before and recorded[name] == size, (before, after, size)
        actual.append(size)
    assert filecmp.cmp(*(data / name for name in proof['paths']), shallow=False)
    print(mode, 'libpython/别名：', before, '→', actual, '字节（重定位后）', flush=True)


def build_products(args, work, entry, venv, env, options, strip_debug, stage=None, audit=None):
    products = {}
    build_env = dict(env, VIRTUAL_ENV=str(venv))
    if strip_debug:
        build_env['RYUPY_CPYTHON_STRIP_DEBUG'] = '1'
    for mode in args.mode or ('standalone', 'onefile'):
        output = work / ('build-' + mode)
        if audit is not None and mode == 'onefile':
            started = time.monotonic_ns()
        result = invoke([args.ryupy.absolute(), entry, '--mode', mode, '-o', output, *options],
                        work, build_env, timeout=900)
        if strip_debug:
            verify_stripped(provider_data(output, entry.stem, mode), mode)
        products[mode] = relocate_product(result.stderr, output, entry.stem, mode,
                                          work / ('搬迁 空格 ' + mode))
        if args.expected_rid:
            image_header(products[mode], args.expected_rid)
        if stage is not None and mode == 'onefile':
            from tcp_stages import prepare
            stage.update(prepare(ROOT, work, provider_data(output, entry.stem, mode),
                                 products[mode], entry))
        if audit is not None and mode == 'onefile':
            audit(provider_data(output, entry.stem, mode), products[mode], time.monotonic_ns() - started)
        shutil.rmtree(output)
    return products


def main():
    if not __debug__:
        raise RuntimeError('验收禁止关闭断言')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--ryupy', type=Path, help='未指定时只执行 CPython 对照')
    parser.add_argument('--mode', choices=['standalone', 'onefile'], action='append')
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument('--strip-debug', action='store_true', help='Linux x64 构建时裁剪 PBS libpython 调试节')
    comparison.add_argument('--compare-strip', type=Path, help='Linux x64 同机对比两份包体与配对首响应，写入仓库外新 JSON')
    parser.add_argument('--expected-rid', choices=['linux-x64', 'osx-arm64', 'win-x64'])
    parser.add_argument('--release-report', type=Path, help='Linux x64：正式 CLI 裁剪、紧凑报告和压缩档逐步配对')
    parser.add_argument('--stage-report', type=Path, help='Linux x64：对照同压缩流的诊断外壳，须同时 --profile')
    parser.add_argument('--profile', type=Path, help='Linux：原合同结束后另跑六轮独立负载，写入仓库外新 JSON')
    parser.add_argument('--probe-libpython-alias', action='store_true', help='仅在 Linux 裁剪目录副本做加载名三臂诊断')
    args = parser.parse_args()
    if args.probe_libpython_alias:
        if not (args.compare_strip or args.strip_debug) or (args.mode and 'standalone' not in args.mode):
            parser.error('别名诊断需要 --strip-debug 或 --compare-strip，并包含 standalone')
        sys.path.insert(0, str(HERE))
        from alias_probe import run_probe
    if args.profile:
        if sys.platform != 'linux' or args.mode:
            parser.error('--profile 仅限 Linux；产品对照必须同时运行两种形态')
        args.profile = args.profile.resolve()
        if (args.profile.is_relative_to(ROOT) or args.profile.exists()
                or not args.profile.parent.is_dir()):
            parser.error('--profile 须为仓库外已有目录下的新文件')
        sys.path.insert(0, str(HERE))
        from tcp_load import run_profile

        def copy_entry(target):
            return copy_project(ROOT / 'tests/fixtures/projects/fastapi-restful',
                                target, 'fastapi_tcp/server')

    if args.release_report:
        if (not args.profile or not args.ryupy or args.expected_rid != 'linux-x64'
                or args.stage_report or args.strip_debug or args.compare_strip):
            parser.error('--release-report 需要 --profile、--ryupy、--expected-rid linux-x64，禁止混用其他诊断')
        args.release_report = args.release_report.resolve()
        if (args.release_report == args.profile or args.release_report.is_relative_to(ROOT)
                or args.release_report.exists() or not args.release_report.parent.is_dir()):
            parser.error('--release-report 须为仓库外独立新文件')
        from tcp_release import build_release, measure_release

    if args.stage_report:
        if (not args.profile or args.expected_rid != 'linux-x64' or not args.ryupy
                or args.compare_strip or args.strip_debug):
            parser.error('--stage-report 需要 --profile 与 --ryupy --expected-rid linux-x64，限原版双形态')
        args.stage_report = args.stage_report.resolve()
        if (args.stage_report == args.profile or args.stage_report.is_relative_to(ROOT)
                or args.stage_report.exists() or not args.stage_report.parent.is_dir()):
            parser.error('--stage-report 需要独立的仓库外新文件')

    if (args.mode or args.expected_rid or args.strip_debug or args.compare_strip) and not args.ryupy:
        parser.error('--mode、--expected-rid、--strip-debug、--compare-strip 需要 --ryupy')
    if (args.strip_debug or args.compare_strip) and rid() != 'linux-x64':
        parser.error('裁剪对照仅支持 Linux x64')
    if args.compare_strip:
        args.compare_strip = args.compare_strip.resolve()
        if (args.mode or args.profile or args.compare_strip.is_relative_to(ROOT)
                or args.compare_strip.exists() or not args.compare_strip.parent.is_dir()):
            parser.error('--compare-strip 同时验证两种形态，不能与 --mode/--profile 并用；输出须为仓库外的新文件')
        sys.path.insert(0, str(HERE))
        from strip_compare import run_comparison
    if args.expected_rid:
        assert rid() == args.expected_rid, (rid(), args.expected_rid)
        image_header(args.ryupy, args.expected_rid)
    python = args.python.absolute()
    source = python.parent.parent
    assert (source / 'pyvenv.cfg').is_file()
    env = {k: v for k, v in environment().items() if not k.startswith(('VIRTUAL_ENV', 'CONDA', 'UVICORN_'))}
    with tempfile.TemporaryDirectory(prefix='ryupy-web-') as tmp:
        work = Path(tmp).resolve()
        assert not work.is_relative_to(ROOT)
        inputs = work / 'inputs'
        inputs.mkdir()
        entry = copy_project(ROOT / 'tests/fixtures/projects/fastapi-restful',
                             inputs / 'project', 'fastapi_tcp/server')
        venv = inputs / 'venv'
        shutil.copytree(source, venv, symlinks=True)
        private = venv / python.relative_to(source)
        oracle = [private, '-B', entry]
        verify_plain_return(oracle, 'oracle', work, env)
        verify_sigint(oracle, 'oracle', work, env)
        contract = {} if args.profile else None
        expected = exercise(oracle, 'oracle', work, env, contract=contract)
        if not args.ryupy:
            if args.profile:
                run_profile(args.profile, work, python, env, {}, None, live, copy_entry, contract)
            print('仅 CPython TCP 合同通过')
            return
        options = ['--cpython-entry']
        for name in ('main', 'routes', 'services', 'databases', 'schemas', 'models'):
            options.extend(['--cpython-module', name])
        for name in ('aiosqlite', 'greenlet', 'uvicorn', 'click', 'h11'):
            options.extend(['--cpython-dynamic-module', name])
        if args.compare_strip:
            variants = {}
            for name in ('stock', 'trimmed'):
                directory = work / name
                directory.mkdir()
                variants[name] = build_products(args, directory, entry, venv, env, options,
                                               strip_debug=name == 'trimmed')
        elif args.release_report:
            products, release = build_release(args, work, entry, venv, env, options,
                                              build_products, verify_stripped)
        else:
            stage = {} if args.stage_report else None
            products = build_products(args, work, entry, venv, env, options, args.strip_debug, stage)
        shutil.rmtree(inputs)
        empty = work / 'empty'
        empty.mkdir()
        polluted = dict(env, PATH=str(empty), PYTHONHOME=str(work / 'missing-home'),
                        PYTHONPATH=str(work / 'missing-path'))
        if args.compare_strip:
            for name, group in variants.items():
                verify_products(group, work / name, polluted, expected)
            run_comparison(args.compare_strip, variants, work, polluted, live)
        else:
            verify_products(products, work, polluted, expected, contract)
            if args.profile:
                run_profile(args.profile, work, python, env, products, polluted, live, copy_entry,
                            contract, args.ryupy, args.strip_debug)
                if args.release_report:
                    measure_release(args, work, env, polluted, expected, release,
                                    live, verify_products, copy_entry)
                if args.stage_report:
                    from tcp_stages import measure
                    measure(args, work, products, stage, polluted, expected, live, exercise)
        if args.probe_libpython_alias:
            trimmed = variants['trimmed'] if args.compare_strip else products
            run_probe(trimmed['standalone'], work, polluted, expected, exercise)


if __name__ == '__main__':
    main()
