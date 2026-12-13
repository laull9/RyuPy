"""Linux x64 原始 records 单独重建；同件内层与外壳只比较第二层 wait4 的最大高水位。"""
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ('records_memory', 'records_pack')]
import calibrate
from products import PIN, ROOT, SOURCE, digest, products
from benchlib.measure import get_safe_external_dir

STOCK = '1f54fe499e96683227e6f897dbb6cacc5b1f472b'
ROLES = dict(C='CPython', D='relocated inner ELF', A='Optimal embedded repack',
             K='CLI balanced detached')
# 四阶平衡方阵跑三遍；同一进程不能充当另一轮新样本，文件页缓存不受控。
ORDER = ('CDKA', 'DACK', 'AKDC', 'KCAD') * 3


def run_controls(work):
    """重用校准程序和同一个小收集器实例文件；工作负载失败时不得获得有效收据。"""
    assert calibrate.PIN == PIN == digest(SOURCE)
    assert calibrate.creation(calibrate.HERE / 'calibrate.py') == calibrate.creation(
        HERE.parent / 'records_pack/timing.py')
    for src, exe in [('lean_wait.c', 'lean'), ('touched.c', 'target')]:
        subprocess.run(['cc', '-O2', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                        calibrate.HERE / src, '-o', work / exe], check=True, timeout=30)
    data = [json.loads(subprocess.check_output([sys.executable, '-IB', calibrate.HERE / 'calibrate.py',
                                              str(mb), work], timeout=60)) for mb in (0, 128)]
    calibrate.verify(*data)
    bad = work / 'bad'
    for name, key in [('target', 'bad'), ('missing', 'bad'), ('target', 'killed')]:
        r = subprocess.run([work / 'lean', bad, work / name, key], timeout=5)
        assert r.returncode == 4 and not bad.exists()
    return dict(lean_sha256=digest(work / 'lean'), light=data[0], heavy=data[1])


def read_peak(work, cmd, oracle):
    # 同样的受限环境和空目录。只认采样器自己新建的第二层收据，绝不读取外层作为结果。
    with tempfile.TemporaryDirectory(dir=work) as folder:
        root = Path(folder)
        cwd, tmp, receipt = root / '空 目录', root / '临时', root / 'receipt'
        tmp.mkdir()
        cwd.mkdir()
        env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=folder, LC_ALL='C.UTF-8',
                   PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
        out, _ = calibrate.observe([work / 'lean', receipt, *cmd], cwd, env)
        assert not list(cwd.iterdir()) and not list(tmp.iterdir())
        assert receipt.is_file() and not receipt.is_symlink()
        peak = int(receipt.read_text())
        assert peak > 4096 and receipt.read_text() == f'{peak}\n'
        if out != oracle:
            raise ValueError("原始记录输出不一致")
        return peak


def application(work, cli, controls, oracle):
    inputs = work / 'fresh'
    inputs.mkdir()
    tool = digest(cli)
    targets, build = products(cli, inputs)
    arms, proof = build['arms'], build['proof']
    assert build['negatives'] == 20 and proof['rejected_tampers'] == 5
    assert build['inner_sha256'] == proof['hashes']['image'] == digest(targets['D'])
    assert proof['hashes']['onefile'] == digest(targets['K'])
    assert arms['A']['quality'] == 'Optimal' and arms['F']['quality'] == 'balanced'
    # products 已核对 D 与套件、原树、解码器和 F/K 压缩资源的逐字唯一性。
    commands = {k: [targets[k]] for k in 'DAK'}
    commands['C'] = [sys.executable, '-B', SOURCE]
    for k in 'AK':
        assert list(targets[k].parent.iterdir()) == [targets[k]]
    rows = [dict(order=order, **{k: read_peak(work, commands[k], oracle) for k in order})
            for order in ORDER]
    assert digest(work / 'lean') == controls['lean_sha256']
    assert digest(cli) == tool and digest(SOURCE) == PIN
    for k, exe in targets.items():
        assert digest(exe) == build['images'][k]['sha256']
    cp_reference = median(row['inner'] for size in ('light', 'heavy') for row in controls[size]['cp'])
    assert all(abs(r['C'] - cp_reference) < 4096 for r in rows)
    return dict(schema=1, complete=True, unit='KiB',
                metric='inner wait4 ru_maxrss; includes waited descendant maximum, not concurrent total',
                stock=STOCK, harness=os.environ['GITHUB_SHA'], fresh_build=True,
                cli_sha256=tool, sdk=build['sdk'], source_sha256=PIN, kernel=os.uname().release,
                python=sys.version.split()[0], python_sha256=digest(Path(sys.executable)),
                oracle_sha256=calibrate.ORACLE, oracle_stdout=oracle.decode('ascii'),
                roles=ROLES, images={k: build['images'][k]['sha256'] for k in 'DAK'},
                build_id=proof['build_id'], inner_sha256=build['inner_sha256'],
                compressed_sha256={k: arms[a]['compressed_sha256'] for k, a in [('A', 'A'), ('K', 'F')]},
                negatives=dict(archive=build['negatives'], kit=proof['rejected_tampers']),
                controls=controls, rows=rows,
                median_kib={k: median(row[k] for row in rows) for k in ROLES})


def main():
    assert __debug__ and os.uname().machine == 'x86_64' and sys.platform == 'linux'
    assert sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13)
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    with tempfile.TemporaryDirectory(dir=get_safe_external_dir(ROOT)) as tmp:
        work = Path(tmp)
        controls = run_controls(work)
        cmd = [sys.executable, '-B', SOURCE]
        oracle = subprocess.check_output(cmd, cwd=work, timeout=15,
                                         env=dict(PATH='/nonexistent', LC_ALL='C.UTF-8', PYTHONHASHSEED='0'))
        assert sha256(oracle).hexdigest() == calibrate.ORACLE
        assert read_peak(work, cmd, oracle) > 4096
        for other in (oracle + b'!', oracle[:-1]):
            try:
                read_peak(work, cmd, other)
            except ValueError as error:
                assert str(error) == "原始记录输出不一致"
                continue
            raise AssertionError('未拒绝不完整或多余输出')
        if sys.argv[1:] == ['--check']:
            print('校准、原始 CP 和输出负控通过，未执行 NativeAOT')
            return
        cli, out = Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve()
        assert not out.exists() and not out.is_relative_to(ROOT)
        assert os.environ['STOCK_REVISION'] == STOCK
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip() == STOCK
        data = application(work, cli, controls, oracle)
        with out.open('x') as f:
            json.dump(data, f, indent=2)
        print('原始 CP 输出：', data['oracle_stdout'], sep='\n')
        print('内层 wait4 峰值中位数 KiB（含已等待后代最大值，非同时合计）', data['median_kib'])


if __name__ == '__main__':
    main()
