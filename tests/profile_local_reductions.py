"""Linux x64 stock NativeAOT 应用诊断。每种产品两臂共用一个文件，禁止换桥和计时插桩。"""
from contextlib import ExitStack
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

from cpython.support import built_product, environment, provider_data, standalone_layout, check_generated_entry
from cpython.onefile_support import audit_onefile_output
from project_cost import deadline, require, sample
from profile_text_coordinates import summarize, DRIFT_LIMIT
from run_projects_gate import ROOT, candidate_identity, run_process, write_json
from run_projects_onefile import sha256
from manifest_verify import image_header, no_duplicate_keys

FIXTURES = ROOT / 'tests/projects/probes/stock_transfer'
SWITCH = 'RYUPY_TEST_LOCAL_REDUCTIONS'
DIST = '917174cecce8bcbbe56ac0d904dbedd06594b21b6f31d5a3ec161d455b0e59f7'
CASES = {
    'original': ([], ['__main__', 'luhn', 'meters', 'meters.serial'], ['sys']),
    'alias': (['alias', '64', '32'], ['__main__', 'luhn', 'meters', 'meters.serial', 'shared_boundary'],
              ['builtins', 'sys']),
    'controls': ([], ['__main__'], ['builtins', 'sys']),
}
REDUCTIONS = {
    'original': [144, 0, 576, 0, 0, 0, 0],
    'alias': [0, 0, 0, 0, 1, 0, 0],
    'controls': [6, 1, 2, 0, 4, 4, 1],
}
CHILD = dict(PATH='', LC_ALL='C.UTF-8', TZ='UTC', PYTHONHASHSEED='0', PYTHON_COLORS='0')
PYTHON = Path(sys.executable).resolve()


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicate_keys)


def package(archive):
    raw = archive.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == DIST, 'luhn 0.2.0 上游归档漂移')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tar:
        module, = [m for m in tar if m.name == 'luhn-0.2.0/luhn.py']
        require(module.isfile() and 0 < module.size < 65536, '模块不是独立源码')
        data = tar.extractfile(module).read()
        require(hashlib.sha256(data).hexdigest() == 'c6e9aadd736116ff52b7e59c0f8e8d753278a85eafcd1ca2b423b2939498ad36',
                '上游成员身份不符')
        return data


def source(root, name, luhn):
    root.mkdir()
    shutil.copyfile(FIXTURES / (name + '.py'), root / 'entry.py')
    if name != 'controls':
        shutil.copytree(FIXTURES / 'meters', root / 'meters')
        (root / 'external').mkdir()
        (root / 'external/luhn.py').write_bytes(luhn)
    if name == 'alias':
        shutil.copyfile(FIXTURES / 'shared_boundary.py', root / 'shared_boundary.py')
    return root / 'entry.py'


def runtime(arm):
    env = dict(CHILD, PYTHONPATH='/absent', PYTHONHOME='/missing')
    if arm == 'B':
        env[SWITCH] = '1'
    return env


def metadata(payload, name):
    cfg = read(payload / 'ryupy-cpython.json')
    provider = read(payload / 'cpython-provider.json')
    plan = provider['dependency_collection']['cil_import_plan']
    _, modules, builtin = CASES[name]
    require(provider['execution'] == 'ryupy_compiled_entry'
            and provider['entry_provider'] == 'ryupy_compiled_source'
            and provider['entry_script'] is None and not provider['delegated_local_modules']
            and provider['python_version'] == cfg['python_version'] == '3.12.13'
            and provider['rid'] == 'linux-x64' and provider['source']['build_id'] == '20260807'
            and provider['build_configuration']['gil'] is True
            and not provider['package_inventory'] and not provider['dynamic_modules'], '入口或 provider 有误')
    require(cfg['schema'] == 2 and cfg['container_transfer'] == 'synchronized'
            and cfg['cil_import_policy'] == dict(schema=1, compiled_modules=modules, builtin_interfaces=builtin)
            and plan['coverage'] == 'static_imports_only' and plan['runtime_complete'] is False
            and plan['dynamic_execution'] == 'unverified' and plan['builtin_imports'] == builtin
            and sorted(plan['source_modules']) == modules, '模块声明有误')
    owners = provider['dependency_collection']['module_namespaces']
    require(owners['profile'] == 'experimental-stock-module-namespaces'
            and sorted(row['module'] for row in owners['modules']) == modules
            and all(row['compiled'] and row['execution'] == 'InstanceGlobals' and row['provider_namespace']
                    and row['reason'] == owners['profile'] for row in owners['modules']), '并非声明的 CIL 命名空间')
    prefix = 'python/ryupy_compiled/'
    virtual = sorted(prefix + ('meters/__init__' if x == 'meters' else x.replace('.', '/')) + '.py'
                     for x in modules)
    policy = provider['compiled_source_payload']
    catalog = provider['interface_catalog']
    require('entry_script' not in cfg and policy == dict(schema=1, mode='metadata_only', physical_source_files=0,
            virtual_paths=virtual, source_reflection='unverified') and not catalog['coverage']['compiled_sources']
            and not (payload/prefix).is_symlink() and not [p for p in (payload/prefix).rglob('*') if not p.is_dir()]
            and not any((p.replace('\\', '/')+'/').startswith(prefix) for p in cfg['search_paths'])
            and not any(row['path'].replace('\\', '/').startswith(prefix)
                        for table in (provider['files'], catalog['files']) for row in table), '出现源码回退')
    require(cfg['library'] == 'python/lib/libpython3.12.so.1.0'
            and cfg['shim'] == 'libryupy_cpython.so', '实际动态库路径变化')
    return dict(plan=plan, source_payload=policy, library=cfg['library'], shim=cfg['shim'])


def linked_files(data):
    """发布物中所有 Linux 动态库的字节身份；不是系统加载器的全生命周期跟踪。"""
    paths = {str(path.relative_to(data)): path for path in data.rglob('*.so*')
             if path.is_file() and (path.name.endswith('.so') or '.so.' in path.name)}
    require(paths and not any(path.is_symlink() for path in paths.values()), '动态库资产歧义')
    return {name: sha256(path) for name, path in paths.items()}


def prepare(cli, name, mode, work, logs, luhn, *, trim=False, inspect=None):
    # 同一个 mode 仅构建一次，搬迁后撤掉输入。CP 在另一份全新副本上运行。
    logs.mkdir()
    with tempfile.TemporaryDirectory(dir=work) as build:
        base = Path(build)
        entry = source(base / 'src', name, luhn)
        output = base / 'out'
        env = environment()
        venv = entry.parent / '.venv'
        run_process(['uv', 'venv', '--python', PYTHON, venv], base, env, logs/'venv', 90, logs)
        identity = ['-IBS', '-c', 'import sys,sysconfig;print(sys.version,sys.base_prefix,sysconfig.get_config_var("SOABI"))']
        require(subprocess.check_output([PYTHON, *identity], cwd=base, env=env, timeout=30)
                == subprocess.check_output([venv/'bin/python', *identity], cwd=base, env=env, timeout=30),
                'venv 和预言机不一致')
        cmd = [cli, '--cpython-provider', 'auto', '--experimental-stock-module-namespaces',
               'build', entry, '-o', output, '--require-cil-import-plan', '--omit-compiled-sources']
        if trim:
            require(mode in ('standalone', 'onefile'), '只裁剪显式 NativeAOT')
            cmd.append('--strip-libpython-debug')
        if mode != 'jit':
            cmd.append('--onefile' if mode == 'onefile' else '--aot')
        if name != 'controls':
            cmd.extend(['-I', entry.parent / 'external'])
        run_process(cmd, base, env, logs/'build', 720, logs)
        stderr = (logs/'build.stderr').read_bytes()
        data = provider_data(output, 'entry', mode)
        meta = metadata(data, name)
        if mode == 'onefile':
            binary = audit_onefile_output(output, 'entry')
            check_generated_entry(stderr, binary)
            inner = data / 'entry'
        elif mode == 'jit':
            binary = inner = built_product(stderr, output, 'entry', mode).entry
        else:
            binary = inner = standalone_layout(stderr, output, 'entry', 'linux-x64').native
        image_header(inner, 'linux-x64')
        image_header(binary, 'linux-x64')
        expected = {'entry': sha256(inner), **{k: sha256(data/meta[k]) for k in ('shim', 'library')}}
        if inspect is not None:
            inspect(data, inner, binary)
        shipped = work / '搬迁 空格'
        shutil.copytree(binary.parent, shipped, symlinks=True)
        public = shipped / binary.name
        require(sha256(public) == sha256(binary), '搬迁入口变化')
        proof = dict(public=sha256(public), images=expected, meta=meta, libraries=linked_files(data),
                     bytes=sum(p.stat().st_size for p in shipped.rglob('*') if p.is_file()))
    require(not base.exists(), '构建输入尚在')
    return public, proof


def observe_mappings(launcher, binary, mode, tmp, proof):
    """只在审计子进程采样。先确认映射的设备和 inode 并持有 fd，退出清理也不会换文件。"""
    end = time.monotonic() + 45
    while launcher.poll() is None and time.monotonic() < end:
        pid = launcher.pid
        if mode == 'onefile':
            children = set()
            for thread in Path(f'/proc/{pid}/task').iterdir():
                try:
                    children.update((thread/'children').read_text().split())
                except FileNotFoundError:
                    pass
            if not children:
                time.sleep(.002)
                continue
            require(len(children) == 1, 'OneFile 子进程不唯一')
            pid = int(children.pop())
        proc = Path(f'/proc/{pid}')
        actual = (proc/'exe').resolve(strict=True)
        if mode == 'onefile':
            if actual == binary:
                continue
            require(actual.parent.parent == tmp and actual.parent.name.startswith('ryupy-onefile-')
                    and actual.name == 'entry' and os.getpgid(pid) == launcher.pid, '解包映像身份不符')
            anchor = actual.parent
        else:
            require(actual == binary, '目录产品身份不符')
            anchor = binary.parent/'internal'
        files = {'entry': actual, **{k: anchor/proof['meta'][k] for k in ('shim', 'library')}}
        active = {}
        for line in (proc/'maps').read_text().splitlines():
            parts = line.split(None, 5)
            if len(parts) < 6 or not parts[5].startswith('/'):
                continue
            path = Path(parts[5])
            if path.name.startswith(('libpython', 'libryupy_cpython')):
                require(path in files.values(), '出现非预期 Python 或桥映射')
            active[path] = (parts[3], int(parts[4]))
        if not set(files.values()) <= active.keys():
            time.sleep(.0005)
            continue
        with ExitStack() as stack:
            handles = {key: stack.enter_context(path.open('rb')) for key, path in files.items()}
            # OneFile 的退出可能随时清除解包目录，先持有全部目标 fd 再做耗时读。
            libraries = {name: stack.enter_context((anchor/name).open('rb')) for name in proof['libraries']}
            for key, handle in handles.items():
                dev, inode = active[files[key]]
                info = os.fstat(handle.fileno())
                require((os.major(info.st_dev), os.minor(info.st_dev)) == tuple(int(s, 16) for s in dev.split(':'))
                        and info.st_ino == inode, '映射文件已经替换')
            images = {key: hashlib.file_digest(handle, 'sha256').hexdigest() for key, handle in handles.items()}
            require(all(hashlib.file_digest(handle, 'sha256').hexdigest() == proof['libraries'][name]
                        for name, handle in libraries.items()), '动态库载荷变化')
            require(images == proof['images'], '运行入口或动态库不同于本次发布')
            return files, images
    raise ValueError('没有取得该进程的完整 ELF/桥/解释器映射')


def import_witnesses():
    # 对照同版 CPython 的精确代码位置，只筛查已观察到的运行期内部导入帧，不授权启动、缓存命中或退出。
    import _imp
    import types
    admitted = set("""
        ModuleSpec.__init__ ModuleSpec.has_location _BlockingOnManager.__enter__ _BlockingOnManager.__exit__
        _BlockingOnManager.__init__ _ImportLockContext.__enter__ _ImportLockContext.__exit__
        _ModuleLock.__init__ _ModuleLock.acquire _ModuleLock.release _ModuleLockManager.__enter__
        _ModuleLockManager.__exit__ _ModuleLockManager.__init__ _WeakValueDictionary.setdefault
        _WeakValueDictionary.__init__.<locals>.KeyedRef.__init__
        _WeakValueDictionary.__init__.<locals>.KeyedRef.__new__
        _WeakValueDictionary.__init__.<locals>.KeyedRef.remove
        _call_with_frames_removed _find_and_load _find_and_load_unlocked _find_spec _get_module_lock
        _get_module_lock.<locals>.cb _handle_fromlist _init_module_attrs _load_unlocked _verbose_message module_from_spec
    """.split())
    result = set()
    todo = [_imp.get_frozen_object('_frozen_importlib')]
    while todo:
        code = todo.pop()
        if code.co_qualname in admitted:
            result.add((code.co_filename, code.co_qualname, code.co_firstlineno))
        todo.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
    require({r[1] for r in result} == admitted, '固定解释器导入函数集合变化')
    return result


def validate(record, name, arm, ordinary=False):
    policy, audit = record['cil_import_policy'], record['execution_audit']
    require(record['state'] == 'closed' and record['synchronization_failure'] is None
            and record['container_transfer'] == 'synchronized'
            and all(record[k] == 0 for k in ('handles', 'managed_roots', 'pending_releases',
                                            'active_leases', 'late_releases')), '退出或同步不完整')
    require(policy['coverage'] == 'managed_import_and_native_finder_only' and policy['denials'] == 0
            and policy['compiled_declarations'] == policy['compiled_registrations'] == len(CASES[name][1])
            and not any(policy[k] for k in ('startup_covered', 'python_cache_hits_covered', 'runtime_complete')),
            '导入令牌或覆盖范围异常')
    require(audit['enabled'] and audit['hook_installed'] and audit['finalized']
            and not audit['complete'] and not audit['startup_complete']
            and audit['dropped_frames'] == audit['coverage_failures'] == 0
            and audit['python_version'] == '3.12.13', '审计丢失或被误认为全覆盖')
    if ordinary:
        require('experimental_local_reductions' not in record and 'experimental_reduction_pins_released' not in record,
                '普通 CLI 误带实验字段')
        observed = None
    else:
        observed = record['experimental_local_reductions']
        require(all(type(n) is int for n in observed) and record['experimental_reduction_pins_released'] is True
                and observed == ([0] * 7 if arm == 'A' else REDUCTIONS[name]), '实验开关、回落或持有对象释放错误')
    carriers = record['call_carriers']
    require(not any(carriers[k] for k in ('native_live', 'managed_handles', 'code_origin_records',
                                           'code_origin_active')), '载体清理不完整')
    glue, other = 0, 0
    witnesses = import_witnesses()
    for frame in audit['frames']:
        if frame['phase'] != 'runtime':
            continue
        require(type(frame['calls']) is int and frame['calls'] > 0, '缺失调用')
        if frame['origin'] == 'call_carrier_glue':
            glue += frame['calls']
        else:
            require(frame['origin'] == 'python' and (frame['file'], frame['qualname'], frame['first_line'])
                    in witnesses, '业务帧或未经复核的内部调用')
            other += frame['calls']
    require(glue > 0 and glue == carriers['native_calls'] and glue + other == audit['runtime_frames'], '审计计数不符')
    return dict(glue=glue, internal_imports=other, reductions=observed, bridge=record['bridge_calls'])


def observe(binary, name, mode, arm, work, logs, proof, expected, *, ordinary=False):
    report = logs / (arm + '.json')
    require(not report.exists(), '旧审计报告')
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        cwd = Path(tmp)
        scratch = cwd/'tmp'
        scratch.mkdir()
        env = dict(runtime(arm), HOME=tmp, TMPDIR=str(scratch), XDG_CACHE_HOME=tmp+'/.cache',
                   RYUPY_CPYTHON_EXECUTION_AUDIT='1', RYUPY_CPYTHON_REPORT=str(report))
        if mode == 'jit':
            env['DOTNET_ROOT'] = str(Path(shutil.which('dotnet')).resolve().parent)
        with subprocess.Popen([binary, *CASES[name][0]], env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True) as child:
            try:
                with deadline(90):
                    files, images = observe_mappings(child, binary, mode, scratch, proof)
                    out, err = child.communicate()
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        require(child.returncode == 0 and (out, err, {}) == expected and not list(scratch.iterdir())
                and not any(p.is_file() or p.is_symlink() for p in cwd.rglob('*')),
                '观察轮输出、退出或解包清理失败')
    require(report.is_file() and not report.is_symlink(), '审计报告缺失')
    record = read(report)
    require(Path(record['python_library']) == files['library']
            and Path(record['shim_library']) == files['shim'], '报告和运行期映射不一致')
    return dict(images=images, **validate(record, name, arm, ordinary=ordinary or mode == 'jit'))


def paired(commands, work, expected):
    """空环境普通执行，绝不使用审计进程的时钟。"""
    def one(arm):
        args, env = commands[arm]
        result, times = sample(args, 'oracle' if arm == 'cp' else 'native', env, work, False)
        require(result == expected, '普通产品输出、stderr 或写文件与本轮 CP 不符')
        return times
    require(commands['A'][0] == commands['B'][0] and commands['A'][1] == runtime('A')
            and commands['B'][1] == runtime('B'), 'A/B 不是同一入口或参数')
    for arm in commands:
        one(arm)
    orders = list(itertools.permutations(('cp', 'A', 'B'))) * 2
    blocks = [{arm: one(arm) for arm in order} for order in orders]
    return dict(blocks=blocks, process_ns=summarize(blocks, orders, 'process_ns'))


def benchmark(cli, name, mode, logs, luhn):
    with tempfile.TemporaryDirectory(dir=logs.parent) as temp:
        work = Path(temp)
        oracle = source(work/'oracle', name, luhn)
        env = dict(CHILD, PYTHONPATH=str(oracle.parent/'external') if name != 'controls' else '')
        cp = [PYTHON, '-SB', oracle, *CASES[name][0]], env
        expected, _ = sample(cp[0], 'oracle', env, work, False)
        require(expected[0] and expected[1:] == (b'', {}), 'CP 预言为空或产生副作用')
        binary, proof = prepare(cli, name, mode, work, logs, luhn)
        (logs/'oracle.stdout').write_bytes(expected[0])
        if mode == 'jit':
            # 普通 CLI 反证：即使主动注入环境开关，也不应有测试字段或代码路径。
            check_env = dict(runtime('B'), DOTNET_ROOT=str(Path(shutil.which('dotnet')).resolve().parent))
            require(sample([binary], mode, check_env, work, False)[0] == expected, '普通 CLI 结果变化')
            observation = observe(binary, name, mode, 'B', work, logs, proof, expected)
            return dict(product=proof, observation=observation)
        observations = {arm: observe(binary, name, mode, arm, work, logs, proof, expected) for arm in ('A', 'B')}
        commands = dict(cp=cp)
        for arm in ('A', 'B'):
            commands[arm] = [binary, *CASES[name][0]], runtime(arm)
        if name == 'alias':
            for args in (['idle'], ['alias', '8', '8'], ['alias', '64', '8'], ['alias', '8', '32'],
                         ['luhn', '12'], ['luhn', '24'], ['luhn', '48']):
                gold, _ = sample([PYTHON, '-SB', oracle, *args], 'oracle', env, work, False)
                require(gold[0] and gold[1:] == (b'', {}), '附加 CP 对照异常')
                for arm in ('A', 'B'):
                    require(sample([binary, *args], mode, runtime(arm), work, False)[0] == gold, '规模或别名差分')
        measures = paired(commands, work, expected)
        require(sha256(binary) == proof['public'], '运行期间发布入口变化')
        if mode == 'standalone':
            require(linked_files(binary.parent/'internal') == proof['libraries'], '运行期间动态库变化')
        return dict(product=proof, observations=observations, **measures)


def run(cli, ordinary, archive, out):
    require(__debug__ and sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13)
            and not out.is_relative_to(ROOT), '预言或工作目录不符合要求')
    require(not any(k.startswith(('RYUPY_', 'LD_', 'DYLD_')) for k in os.environ), '宿主含实验或加载器覆盖')
    require(subprocess.check_output(['dotnet', '--version'], text=True, timeout=30).strip() == '10.0.403',
            '匹配固定 SDK 失败')
    identity = candidate_identity(ROOT)
    require(identity['head'] == os.environ['GITHUB_SHA'] and not identity['status'], '提交或源码不洁')
    require(cli == ROOT/'target/release/ryupy' and not sys.gettrace() and not sys.getprofile(), '只接受本次干净 Release CLI')
    luhn = package(archive)
    tools = {key: sha256(path) for key, path in dict(cli=cli, ordinary=ordinary, python=PYTHON, luhn=archive).items()}
    require(tools['ordinary'] != tools['cli'], '构建没有隔离实验 feature')
    out.mkdir()
    report = dict(head=identity['head'], tools=tools, promotion=False, complete=False,
                  timing_status='incomplete', drift_limit=DRIFT_LIMIT, dynamic_coverage='partial', cases={})
    target = out/'reductions.json'
    write_json(target, report)
    report['ordinary'] = benchmark(ordinary, 'controls', 'jit', out/'ordinary', luhn)
    write_json(target, report)
    for name in CASES:
        for mode in ('standalone', 'onefile'):
            key = name+'-'+mode
            report['cases'][key] = benchmark(cli, name, mode, out/key, luhn)
            write_json(target, report)
            print(key, report['cases'][key]['process_ns']['status'], flush=True)
    require(candidate_identity(ROOT) == identity and tools == {key: sha256(path) for key, path in
            dict(cli=cli, ordinary=ordinary, python=PYTHON, luhn=archive).items()}, '试验期间提交、工具或输入漂移')
    failed = [k for k, item in report['cases'].items() if item['process_ns']['drift_failures']]
    if failed:
        for item in report['cases'].values():
            item['process_ns']['paired_B_over_A'] = None
    report.update(complete=True, timing_status='unstable-no-result' if failed else 'diagnostic-only',
                  failed_drift=failed)
    write_json(target, report)


if __name__ == '__main__':
    run(*(Path(value).resolve() for value in sys.argv[1:]))
