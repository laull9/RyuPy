#!/usr/bin/env python3
"""真实 TCP 项目验收。固定 CPython 即时生成预期；每臂启动两次，验证落盘与退出。"""
import argparse
import contextlib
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
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from oracle import ROOT, copy_project
from run import invoke, relocate_product
from support import environment, inspect_host_report, rid

sys.path.insert(0, str(ROOT / 'tests/aot'))
from manifest_verify import image_header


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
def live(command, mode, cwd, env, db, records):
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
            yield port
            finished = time.monotonic()
            assert process.poll() is None
            (cwd / 'stop').touch()
            code = process.wait(timeout=30)
            assert code == 0, (mode, cwd.name, code, f'0x{code & 0xffffffff:08X}')
            print(mode, cwd.name, '启动至首次健康响应 ms', round(1000 * (ready - started), 2),
                  '后续请求合计 ms', round(1000 * (finished - ready), 2), flush=True)
        except BaseException:
            code = process.poll()
            if code is None:
                process.kill()
                process.wait(timeout=10)
            stage = cwd / 'lifecycle'
            milestones = stage.read_text(encoding='ascii').splitlines() if stage.is_file() else []
            host_stages = shutdown.read_text(encoding='ascii').splitlines() if shutdown.is_file() else []
            print(f'{mode}/{cwd.name}: pid={process.pid}, returncode={code!r}, '
                  f'lifecycle={milestones!r}, host_shutdown={host_stages!r}, host_report={report.is_file()}',
                  file=sys.stderr)
            output = log.read_text(encoding='utf-8', errors='replace')
            print(output or '(无子进程输出)', file=sys.stderr)
            raise
    stages = (cwd / 'lifecycle').read_text(encoding='ascii').splitlines()
    assert stages == ['stop-observed', 'uvicorn-returned', 'dispose-started',
                      'dispose-finished', 'event-loop-closed', 'python-atexit'], stages
    assert log.read_bytes().splitlines() == [b'lifespan closed; database disposed'], log.read_bytes()
    with socket.socket() as sock:
        sock.settimeout(2)
        assert sock.connect_ex(('127.0.0.1', port)) != 0, '退出后仍在监听'
    if mode != 'oracle':
        host_stages = shutdown.read_text(encoding='ascii').splitlines()
        assert host_stages == ['entry-native-entered', 'entry-eval-returned', 'entry-python-refs-released',
                               'entry-native-returned', 'entry-module-returned',
                               'finish-entered', 'finish-exit-returned', 'stop-entered',
                               'host-drained', 'gil-acquired', 'module-collection-returned',
                               'gil-released', 'native-stop-entered', 'native-stop-returned',
                               'host-cleared', 'host-report-returned'], host_stages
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


def exercise(command, mode, work, env):
    records = []
    data = work / ('持久 数据 ' + mode)
    data.mkdir()
    db = data / 'players.db'
    player = dict(firstName='兼容', lastName='测试', squadNumber=91, position='Forward')
    squad = '/players/squadnumber/91'
    with live(command, mode, data / 'first', env, db, records) as port:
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
    with live(command, mode, data / 'restart', env, db, records) as port:
        restored = request(port, records, 'GET', squad, 200)
        assert restored['id'] == identity and restored['firstName'] == '更新'
        request(port, records, 'DELETE', squad, 204)
        request(port, records, 'GET', squad, 404)
        assert request(port, records, 'GET', '/players/', 200) == []
    check_db(db, [])
    # 仅替换已跨进程验证的同一随机主键，所有响应体含 OpenAPI 均按原文比较。
    return json.dumps(records, ensure_ascii=False).replace(identity, '<uuid>')


def main():
    if not __debug__:
        raise RuntimeError('验收禁止关闭断言')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--ryupy', type=Path, help='未指定时只执行 CPython 对照')
    parser.add_argument('--mode', choices=['standalone', 'onefile'], action='append')
    parser.add_argument('--expected-rid', choices=['linux-x64', 'osx-arm64', 'win-x64'])
    args = parser.parse_args()
    if (args.mode or args.expected_rid) and not args.ryupy:
        parser.error('--mode 和 --expected-rid 需要 --ryupy')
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
        verify_sigint(oracle, 'oracle', work, env)
        expected = exercise(oracle, 'oracle', work, env)
        if not args.ryupy:
            print('仅 CPython TCP 合同通过')
            return
        options = ['--cpython-entry']
        for name in ('main', 'routes', 'services', 'databases', 'schemas', 'models'):
            options.extend(['--cpython-module', name])
        for name in ('aiosqlite', 'greenlet', 'uvicorn', 'click', 'h11'):
            options.extend(['--cpython-dynamic-module', name])
        products = {}
        for mode in args.mode or ('standalone', 'onefile'):
            output = work / ('build-' + mode)
            result = invoke([args.ryupy.absolute(), entry, '--mode', mode, '-o', output, *options],
                            work, dict(env, VIRTUAL_ENV=str(venv)), timeout=900)
            products[mode] = relocate_product(result.stderr, output, entry.stem, mode,
                                              work / ('搬迁 空格 ' + mode))
            if args.expected_rid:
                image_header(products[mode], args.expected_rid)
            shutil.rmtree(output)
        shutil.rmtree(inputs)
        empty = work / 'empty'
        empty.mkdir()
        polluted = dict(env, PATH=str(empty), PYTHONHOME=str(work / 'missing-home'),
                        PYTHONPATH=str(work / 'missing-path'))
        for mode, exe in products.items():
            verify_sigint([exe], mode, work, polluted)
            actual = exercise([exe], mode, work, polluted)
            assert actual == expected, mode + ' 与 CPython HTTP 记录不一致'
            print(mode, '搬迁后 TCP、跨进程持久化和关闭合同通过')


if __name__ == '__main__':
    main()
