"""固定三模块样例：正文随包是物理事实，不用来证明执行归属，也不承诺反射兼容。"""
import hashlib

PREFIX = 'python/ryupy_compiled/'
SOURCES = {
    PREFIX + '__main__.py': 'entry.py',
    PREFIX + 'ledger/__init__.py': 'external/ledger/__init__.py',
    PREFIX + 'ledger/rollup.py': 'external/ledger/rollup.py',
}


def check_payload(payload, inputs, report, config, omitted):
    """按真实载荷、部署文件表、接口表三方交叉检查，不从静态计划反推物理文件。"""
    paths = sorted(SOURCES)
    assert all(not (p.replace('\\', '/') + '/').startswith(PREFIX) for p in config['search_paths'])
    inventory = report['interface_catalog']
    assert inventory['coverage']['compiled_sources'] is (not omitted)
    expected = [] if omitted else paths
    for table in (report['files'], inventory['files']):
        actual = sorted(row['path'].replace('\\', '/') for row in table
                        if row['path'].replace('\\', '/').startswith(PREFIX))
        assert actual == expected, actual
    folder = payload / PREFIX
    actual = sorted(p.relative_to(payload).as_posix() for p in folder.rglob('*') if not p.is_dir())
    assert actual == expected and not folder.is_symlink(), actual
    if omitted:
        assert report['compiled_source_payload'] == {
            'schema': 1, 'mode': 'metadata_only', 'physical_source_files': 0,
            'virtual_paths': paths, 'source_reflection': 'unverified',
        }
    else:
        assert 'compiled_source_payload' not in report
        for name, source in SOURCES.items():
            assert not (payload / name).is_symlink()
            assert (payload / name).read_bytes() == (inputs / source).read_bytes()
    return {'mode': 'metadata_only' if omitted else 'with_sources',
            'physical_source_files': len(actual), 'virtual_paths': paths,
            'source_reflection': 'unverified'}


def bait_control(payload, label, executable, work, env, run, oracle, inspect_host_report, validate):
    """源码载荷即便存在也不得解释执行；对照另起进程，保留原始宿主报告。"""
    marker = work / 'source-body-ran'
    report = work / 'source-bait-host.json'
    before = {}
    try:
        for name in SOURCES:
            path = payload / name
            path.parent.mkdir(parents=True, exist_ok=True)
            assert not path.is_symlink()
            before[path] = path.read_bytes() if path.is_file() else None
            # 不依赖 open 成功：如有执行，即使写标志失败也必然阻断预期业务输出。
            path.write_text(f"open({str(marker)!r}, 'w').write('ran')\nraise RuntimeError('unexpected body')\n",
                            encoding='utf-8')
        result = run(label + '-source-bait', [executable], work, dict(env, RYUPY_CPYTHON_REPORT=str(report)),
                     check=False)
        assert not marker.exists()
        assert (result.returncode, result.stdout, result.stderr) == (oracle.returncode, oracle.stdout, oracle.stderr)
        observed = inspect_host_report(report, executable.parent)
        validate(observed)
        return {'exit': result.returncode, 'marker_created': False, 'bait_files': len(before),
                'stdout_sha256': hashlib.sha256(result.stdout).hexdigest()}
    finally:
        for path, body in before.items():
            if body is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(body)
