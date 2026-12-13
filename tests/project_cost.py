"""原样项目和驻留应用共用的成本诊断。三臂均须经同轮 CP 校验，不做 ADR-0223 晋升裁决。"""
from contextlib import contextmanager
import hashlib
import itertools
import json
import os
import re
from pathlib import Path
import signal
import stat
import statistics
import subprocess
import tempfile
import time

from benchlib.artifact import application_layout
from manifest_files import check_artifacts, files_under
from manifest_verify import image_header, no_duplicate_keys
from project_gate_contract import GateError, stderr_matches, file_state


def require(test, message):
    if not test:
        raise GateError(message)


def product(dist, name, roots):
    """从同次实际产物取编译归属；不能把发射过的模块当作执行过的函数。"""
    layout = application_layout(dist)
    data = json.loads(layout.manifest.read_text(), object_pairs_hook=no_duplicate_keys)
    require(data['schema_version'] in (1, 2, 4) and data['kind'] == 'ryupy-native-aot-artifact'
            and data['target']['rid'] == 'linux-x64'
            and data['toolchain']['sdk_version'] == '10.0.403', '非本轮 NativeAOT 构建合同')
    layout.check_artifact_paths(data['artifacts'])
    files = check_artifacts(dist, data['artifacts'], layout.relative_manifest, allow_omitted=True)
    require([a['relative_path'] for a in data['artifacts'] if a['role'] == 'native_executable']
            == [name], '不唯一的内层原生入口')
    image_header(files[name], 'linux-x64')
    require(not any(p.name == 'cpython-provider.json' or p.name.startswith('libpython')
                    for p in files.values()), '发现 CPython provider，不能计入显式原生对照')
    if layout.canonical:
        layout.check_public_root(files[name])
    ids = {m['id']: m['name'] for m in data['modules']}
    sources = {s['module_id']: s['module_name'] for s in data['sources']}
    require(all(type(i) is int for i in ids) and all(type(m) is str and m for m in ids.values())
            and ids == sources and len(ids) == len(data['modules']) == len(data['sources'])
            and len(set(ids.values())) == len(ids)
            and set(ids) == set(range(len(ids))), '源与发射模块身份不符')
    entry = data['entry']['module_id']
    require(type(entry) is int and entry in ids and any(s['module_id'] == entry and s['logical_source'] == 'entry/' + name + '.py'
                                 for s in data['sources']), '实际入口与清单不符')
    emitted = sorted(value for key, value in ids.items() if key != entry)
    require(set(roots) <= set(emitted), '入口依赖缺少对应发射模块')
    deferred = data['default_source_plan']['deferred_sources'] if data['schema_version'] == 4 else None
    return dict(entry=ids[entry], emitted=emitted, provider_in_dist=False,
                deferred=deferred,
                dynamic_execution='unknown', standalone_bytes=sum(p.stat().st_size for p in files.values()))


def proc_info(pid, expected, native):
    """只在阻塞等输入的独立观察轮采样；exec 后本进程 HWM，非父进程 wait4 继承值。"""
    proc = Path('/proc') / str(pid)

    def identity():
        # comm 可能含空格或右括号。stat 尾部以第 3 列 state 开始，第 22 列是启动标识。
        started = (proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]
        exe = (proc / 'exe').resolve(strict=True)
        require(exe == expected.resolve(strict=True), '观察到非预期进程映像')
        info = exe.stat()
        return [pid, started, info.st_dev, info.st_ino]

    before = identity()
    fields = dict(line.split(':', 1) for line in (proc / 'status').read_text().splitlines())
    rss = {}
    for key in ('VmHWM', 'VmRSS'):
        value, unit = fields[key].split()
        require(unit == 'kB' and int(value) > 0, '无效进程内存计数')
        rss[key + '_KiB'] = int(value)
    maps = (proc / 'maps').read_text()
    require(maps and not (native and 'libpython' in maps), '无进程映射或发现 libpython')
    require(identity() == before, '进程采样期间发生替换')
    return dict(identity=before, libpython_mapped='libpython' in maps, **rss)


def snapshot(pid, mode, binary, tmp, *, stats=False):
    """OneFile 壳和直接业务进程分列；不相加冒充进程树峰值。"""
    if mode != 'onefile':
        return {'worker': proc_info(pid, binary, mode != 'oracle')}
    children = set()
    for thread in (Path('/proc') / str(pid) / 'task').iterdir():
        try:
            children.update(int(n) for n in (thread / 'children').read_text().split())
        except FileNotFoundError:
            continue
    if stats and not (Path('/proc') / str(pid) / 'task' / str(pid) / 'children').exists():
        # 未提供 /task/*/children 的 Linux；仅看该次新会话同组、直接父子关系仍可证的 PID。
        for item in Path('/proc').iterdir():
            if not item.name.isdecimal():
                continue
            child = int(item.name)
            try:
                if child != pid and os.getpgid(child) == pid and int(
                        (item / 'stat').read_text().rsplit(')', 1)[1].split()[1]) == pid:
                    children.add(child)
            except (FileNotFoundError, ProcessLookupError):
                continue
    require(len(children) == 1, '不能确认唯一内层进程')
    child = children.pop()
    inner = (Path('/proc') / str(child) / 'exe').resolve(strict=True)
    require(inner.parent.parent == tmp.resolve() and inner.parent.name.startswith('ryupy-onefile-')
            and inner.name == binary.name and os.getpgid(child) == pid, '解包入口身份不符')
    return {'launcher': proc_info(pid, binary, True), 'worker': proc_info(child, inner, True)}


@contextmanager
def deadline(seconds):
    # Linux 单线程驱动：超时打断阻塞 IO，正常轮不用 sleep/poll 等待退出。
    def expired(*unused):
        raise GateError('工作负载超时')
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


BATCH = 64
SEEDS = [11, *range(101, 109), *range(201, 201 + BATCH)]


def inherited_worker(process, binary, tmp, target):
    """仅附加观察轮等待实际解包子进程；普通计时绝不轮询 /proc。"""
    needle = b'RYUPY_STATS=' + os.fsencode(target)
    until = time.monotonic() + 15
    while process.poll() is None and time.monotonic() < until:
        try:
            state = snapshot(process.pid, 'onefile', binary, tmp, stats=True)
        except (FileNotFoundError, ProcessLookupError, GateError):
            time.sleep(.0005)  # 还在解包或 exec；外层 deadline 兜底
            continue
        pid = state['worker']['identity'][0]
        entries = (Path('/proc') / str(pid) / 'environ').read_bytes().split(b'\0')
        require([x for x in entries if x.startswith(b'RYUPY_STATS=')] == [needle],
                '内层未继承本轮唯一 RYUPY_STATS 路径')
        again = snapshot(process.pid, 'onefile', binary, tmp, stats=True)
        require(all(s['identity'] == again[k]['identity'] for k, s in state.items()), '观察期间进程被替换')
        return {k: s['identity'] for k, s in state.items()}
    raise GateError('未捕获 OneFile 内层，分配量未知')


def allocation_record(target):
    info = target.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
            and 0 < info.st_size <= 4096 and list(target.parent.iterdir()) == [target], '统计文件来源不明')
    data = json.loads(target.read_bytes(), object_pairs_hook=no_duplicate_keys)
    counts = {'alloc_bytes', 'heap_bytes', 'gc0', 'gc1', 'gc2', 'jit_methods'}
    times = {'main_ms', 'gc_pause_ms', 'jit_ms'}
    require(type(data) is dict and set(data) == counts | times
            and all(type(data[k]) is int and 0 <= data[k] < 2**53 for k in counts)
            and all(type(data[k]) in (int, float) and 0 <= data[k] < 2**53 for k in times)
            and data['alloc_bytes'] > 0 and data['main_ms'] > 0 and data['gc0'] >= data['gc1'] >= data['gc2']
            and data['jit_ms'] == data['jit_methods'] == 0, '缺失或无效的 NativeAOT PyStats')
    return data


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def allocations(arms, root, streaming, expected, before):
    """对原门完全相同的无参数 OneFile 另起一次进程；不把探针墙钟混入计时。"""
    command, env = arms['onefile']
    source = arms['oracle'][0][-1]
    require(len(command) == 1 and 'RYUPY_STATS' not in env, 'OneFile 观察命令或环境不符')
    require(before == (digest(command[0]), digest(source)), '统计前产品或源已变化')
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        target = Path(scratch) / 'stats.json'
        require(stat.S_IMODE(target.parent.stat().st_mode) == 0o700 and not os.listdir(scratch), '统计目录非私有空目录')
        actual, ids = sample(command, 'onefile', dict(env, RYUPY_STATS=str(target)), root,
                             streaming, stats_target=target)
        require(actual == expected, '统计轮与未插桩的业务流或写文件不同')
        record = allocation_record(target)
    require(not os.path.lexists(scratch) and before == (digest(command[0]), digest(source)),
            '观察期间文件改变或临时路径残留')
    return dict(image_sha256=before[0], source_sha256=before[1], stdin=SEEDS if streaming else 'DEVNULL',
                stop=streaming, identities=ids, worker_env_checked=True, writer_pid='unknown',
                stdout_sha256=hashlib.sha256(expected[0]).hexdigest(),
                stderr_sha256=hashlib.sha256(expected[1]).hexdigest(), process=record)


@contextmanager
def witness_pipe(enabled):
    """仅观察轮在 exec 前填满一根私管道，短 CLI 最迟在首个 stdout write 阻塞，避免 PID 抢跑。"""
    if not enabled:
        yield subprocess.PIPE, None, None
        return
    import fcntl
    read, write = os.pipe()
    with os.fdopen(read, 'rb') as src, os.fdopen(write, 'wb', buffering=0) as dst:
        size = fcntl.fcntl(write, fcntl.F_GETPIPE_SZ)
        require(0 < size <= 1 << 20, '观察管道容量无效')
        prefix = bytes(size)
        require(dst.write(prefix) == size, '观察管道未填满')
        yield dst, src, prefix


def sample(command, mode, env, root, streaming, observe=False, *, stats_target=None):
    """一次 fresh exec。普通 CLI 不伪造 ready/吞吐；驻留协议返回整批完整原始响应。"""
    with tempfile.TemporaryDirectory(dir=root) as folder:
        cwd = Path(folder)
        tmp = cwd / 'tmp'
        tmp.mkdir()
        child = dict(env, TMPDIR=str(tmp), HOME=folder, XDG_CACHE_HOME=folder + '/.cache')
        metrics, snapshots = {}, {}
        with (cwd / 'err').open('wb') as err, deadline(90), witness_pipe(stats_target is not None) as pipe:
            sink, reader, prefix = pipe
            start = time.perf_counter_ns()
            with subprocess.Popen(command, stdin=subprocess.PIPE if streaming else subprocess.DEVNULL,
                                  stdout=sink, stderr=err, cwd=cwd, env=child,
                                  start_new_session=True) as process:
                try:
                    if stats_target is not None:
                        sink.close()
                        snapshots = inherited_worker(process, command[0], tmp, stats_target)
                        require(not os.listdir(stats_target.parent), '业务输出释放前已有统计或其他文件')
                        require(reader.read(len(prefix)) == prefix, '观察管道前缀不符')
                    else:
                        reader = process.stdout
                    if streaming:
                        require(reader.readline(256) == b'ready\n', '驻留入口未就绪')
                        metrics['ready_ns'] = time.perf_counter_ns() - start
                        if observe:
                            snapshots['ready'] = snapshot(process.pid, mode, command[0], tmp)
                        def requests(seeds):
                            mark = time.perf_counter_ns()
                            process.stdin.write(b''.join(b'%d\n' % n for n in seeds))
                            process.stdin.flush()
                            replies = [reader.readline(4096) for _ in seeds]
                            elapsed = time.perf_counter_ns() - mark
                            require(all(x.endswith(b'\n') and len(x) < 4096 for x in replies), '响应缺失或超长')
                            return elapsed, replies
                        metrics['first_ns'], first = requests(SEEDS[:1])
                        metrics['warmup_ns'], warmup = requests(SEEDS[1:-BATCH])
                        metrics['batch_ns'], steady = requests(SEEDS[-BATCH:])
                        require(len(set(steady)) == BATCH, '不同输入应产生不同报表')
                        payload = b''.join(first + warmup + steady)
                        if observe:
                            snapshots['after_work'] = snapshot(process.pid, mode, command[0], tmp)
                            for role, state in snapshots['ready'].items():
                                require(state['identity'] == snapshots['after_work'][role]['identity'],
                                        '工作期间进程被替换')
                        stop = time.perf_counter_ns()
                        process.stdin.write(b'stop\n')
                        process.stdin.close()
                        require(reader.read(1) == b'', '额外输出')
                    else:
                        payload = reader.read(8 << 20)
                        require(len(payload) < (8 << 20), 'CLI 输出超限')
                    code = process.wait()
                    end = time.perf_counter_ns()
                    metrics['process_ns'] = end - start
                    if streaming:
                        metrics['stop_ns'] = end - stop
                    require(code == 0, f'{mode} 退出码 {code}')
                finally:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        require(not list(tmp.glob('ryupy-onefile-*')), '解包树未清理')
        require((cwd / 'err').stat().st_size < 8 << 20, 'stderr 超限')
        # 采样后才检查文件副作用；如 binaryornot 的文本和二进制两个文件。
        written = {name: path.read_bytes() for name, path in files_under(cwd).items() if name != 'err'}
        require(all(v > 0 for v in metrics.values()), '计时分辨率不足')
        if streaming:
            require(sum(v for k, v in metrics.items() if k != 'process_ns') <= metrics['process_ns'],
                    '测量窗口重叠')
        return (payload, (cwd / 'err').read_bytes(), written), snapshots if observe or stats_target is not None else metrics


def summarize(rows):
    """只报诊断值；不足 60 轮不报 p95，不拿 CP 比值代替同合同回退门。"""
    result = {}
    for mode in rows[0]:
        stats = {}
        for metric in rows[0][mode]:
            series = [row[mode][metric] for row in rows]
            ratios = [row[mode][metric] / row['oracle'][metric] for row in rows]
            split = len(rows) // 2
            stats[metric] = dict(median=statistics.median(series),
                                 paired_cost_vs_cp=statistics.median(ratios),
                                 first_half=statistics.median(ratios[:split]),
                                 last_half=statistics.median(ratios[split:]))
        if 'batch_ns' in stats:
            stats['reports_per_second'] = statistics.median(BATCH * 1e9 / row[mode]['batch_ns'] for row in rows)
        result[mode] = stats
    return result


def benchmark(arms, root, streaming, original=None, *, pending=None, case=None):
    """先做正确性/内存独立观察，随后全排列平衡顺序采 12 组，保留每条原始值。"""
    def run(mode, observe):
        output, result = sample(arms[mode][0], mode, arms[mode][1], root, streaming, observe)
        require(output[0] == oracle[0] and output[2] == oracle[2]
                and stderr_matches(output[1], oracle[1]), mode + ' 与 CP 不同')
        if original is not None:
            require(output[:2] == original[mode], mode + ' 与本轮原项目门输出不符')
        return result
    require(next(iter(arms)) == 'oracle' and 1 <= len(arms) <= 3, '先运行 CP，再比较产品')
    def identities():
        return {mode: file_state(command[0]) for mode, (command, _) in arms.items()}
    initial = identities()
    if pending is not None:
        before = digest(arms['onefile'][0][0]), digest(arms['oracle'][0][-1])
    oracle, _ = sample(arms['oracle'][0], 'oracle', arms['oracle'][1], root, streaming)
    if streaming:
        require(oracle[1] == b'', '驻留对照出现 stderr')
    controls = {mode: run(mode, streaming) for mode in arms}
    permutations = list(itertools.permutations(arms))
    rows = [{mode: run(mode, False) for mode in order} for order in permutations * (12 // len(permutations))]
    require(identities() == initial, '测量期间发布入口变化')
    if pending is not None:
        expected = (*original['onefile'], oracle[2]) if original is not None else oracle
        pending[case] = lambda: allocations(arms, root, streaming, expected, before)
    return dict(executables=initial, controls=controls, blocks=rows, summary=summarize(rows))


def cp_arm(python, entry, paths, env):
    return ([python, '-SB', entry], dict(env, PYTHONPATH=os.pathsep.join(paths),
                                         PYTHONHASHSEED='0', PYTHON_COLORS='0'))


def warning_paths(raw, old, current):
    """仅替换本轮临时源码前缀。保留 CP 的 warning 类型、相对位置、正文和所有业务字节。"""
    prefix = os.fsencode(old) + b'/'
    header = re.compile(re.escape(prefix) + rb'[^:\r\n]+\.py:[1-9][0-9]*: SyntaxWarning:')
    return b''.join(os.fsencode(current) + b'/' + line[len(prefix):]
                    if header.match(line) else line for line in raw.splitlines(keepends=True))


def suite(cli, python, store, env, rows, results, archives, output, build, owners, *, profile_allocations=False):
    """原版入口不改。单次进程耗时和驻留吞吐分表；未通过项保留在原分母中。"""
    from run_projects_gate import ROOT, write_json
    from project_gate_contract import audit_sources
    from run_projects_baseline import source_dirs
    import shutil

    report = dict(schema=1, head=json.loads((output / 'run.json').read_bytes())['head'],
                  mode='explicit-native-cost-diagnostic', promotion=False, timing_drift='not-certified',
                  cache='not-flushed; onefile-fresh-extraction', denominator=20, originals=[])
    child = dict(PATH='', LC_ALL='C.UTF-8', NO_COLOR='1')
    target = output / 'cost.json'
    errors = (OSError, ValueError, KeyError, TypeError, AssertionError)
    ids = {'tomli', 'sortedcontainers', 'tabulate'}
    pending = {} if profile_allocations else None
    if profile_allocations:
        report['allocation_audit'] = dict(scope='onefile-process-managed-allocations',
                                          attribution='unknown', timing=False, stdout_backpressure=True,
                                          complete=False, promotion=False)
    for project, result in zip(rows, results, strict=True):
        name = project['id']
        require(result['id'] == name, '原矩阵顺序发生变化')
        item = dict(id=name, version=project['version'], status=result['status'])
        report['originals'].append(item)
        if result['status'] != 'native':
            item['cost'] = 'blocked'
            continue
        try:
            info = owners[name]
            require('error' not in info, info.get('error'))
            entry = ROOT / 'tests/projects' / project['entry']
            binary = output / name / '搬迁 product' / entry.stem
            require(binary.stat().st_size == result['archive_bytes'], '交付物大小不符')
            item.update(build=info, onefile_bytes=result['archive_bytes'])
            arms = {'oracle': cp_arm(python, entry, source_dirs([project], store), child),
                    'onefile': ([binary], child)}
            evidence = output / name / 'evidence'
            original = {mode: tuple((evidence / f'{arm}.{suffix}').read_bytes()
                                    for suffix in ('stdout', 'stderr'))
                        for mode, arm in [('oracle', 'cp'), ('onefile', 'native')]}
            cp_command = json.loads((evidence / 'cp.json').read_bytes())['command']
            copied = Path(cp_command[-1])
            require(copied.parent.parent == evidence.parent and copied.name == entry.name
                    and not copied.parent.exists(), '原门输入位置或清理状态不符')
            stdout, stderr = original['oracle']
            original['oracle'] = stdout, warning_paths(stderr, copied.parent / 'sources', store)
            item['process'] = benchmark(arms, output, False, original,
                                        pending=pending if name in ids else None, case=name)
            item['cost'] = 'measured'
        except errors as exc:
            item.update(cost='invalid', error=str(exc))
        write_json(target, report)

    selected = [row for row in rows if row['id'] in ids]
    workload = report['composition'] = dict(ids=sorted(ids), batches=BATCH,
                                            warmup=len(SEEDS)-BATCH-1, original_project=False)
    try:
        require({r['id'] for r in selected} == ids, '组合输入不全')
        with tempfile.TemporaryDirectory(dir=output) as target_dir:
            destination = Path(target_dir)
            evidence = output / 'composition' / 'evidence'
            evidence.mkdir(parents=True)
            entry = ROOT / 'tests/projects/probes/batch_report.py'
            with tempfile.TemporaryDirectory(dir=output) as work_dir:
                work = Path(work_dir)
                sources = work / 'sources'
                (sources / '_dist').mkdir(parents=True)
                for row in selected:
                    package = row['pypi'] + '-' + row['version']
                    archive = archives[row['pypi'], row['version']]
                    shutil.copytree(store / package, sources / package)
                    shutil.copyfile(store / '_dist' / archive, sources / '_dist' / archive)
                _, paths = audit_sources(ROOT, sources, selected)
                source = work / entry.name
                shutil.copyfile(entry, source)
                detail, outer = build(cli, source, paths, work / 'build', evidence, env)
                workload['build'] = detail
                require(outer is not None, '组合未生成原生产品')
                dist = work / 'build' / (entry.stem + '.dist')
                workload['driver'] = product(dist, entry.stem, ids)
                standalone = destination / '搬迁 directory' / entry.stem
                onefile = destination / '搬迁 onefile' / entry.stem
                shutil.copytree(dist, standalone.parent)
                onefile.parent.mkdir()
                shutil.copy2(outer, onefile)
            require(not work.exists(), '未移除组合构建输入')
            arms = {'oracle': cp_arm(python, entry, source_dirs(selected, store), child),
                    'standalone': ([standalone], child), 'onefile': ([onefile], child)}
            workload['observations'] = benchmark(arms, output, True,
                                                pending=pending, case='batch_report')
            workload['status'] = 'measured'
            if profile_allocations:
                audit = report['allocation_audit']
                key = 'eligibility'
                try:
                    require(set(pending) == ids | {'batch_report'}, '三原件或组合未完成')
                    cases = {}
                    for key, run in pending.items():
                        cases[key] = run()
                    audit.update(order=list(cases), cases=cases, complete=True)
                except errors as exc:
                    # 不保留原始环境、临时绝对路径或未经筛选的进程错误。
                    audit.update(failed_case=key, error=type(exc).__name__)
    except errors as exc:
        workload.update(status='invalid', error=str(exc))
    report['diagnostics_complete'] = (len(report['originals']) == 20 and workload['status'] == 'measured'
                          and (not profile_allocations or report['allocation_audit']['complete'])
                          and all(row['cost'] != 'invalid' for row in report['originals']))
    report['measured_originals'] = sum(r['cost'] == 'measured' for r in report['originals'])
    print('全局诊断：原入口', report['measured_originals'], '/20；组合', workload['status'],
          workload.get('error', ''), flush=True)
    return report
