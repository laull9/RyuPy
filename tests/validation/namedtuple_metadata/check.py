"""独立 metadata overlay 严格门。CP-only 不等于 CIL；只比原始前缀，不宣称整包通过。"""
import argparse
import json
import os
from pathlib import Path
import runpy
import tempfile

HERE = Path(__file__).resolve().parent
PREFIX = runpy.run_path(str(HERE.parent / 'namedtuple_prefix/check.py'))
check, invoke, same, digest = (PREFIX[k] for k in ('check', 'invoke', 'same', 'digest'))
DISPLAY = runpy.run_path(str(HERE.parent / 'namedtuple_display/check.py'))
packed = runpy.run_path(str(HERE / 'pack.py'))['packed']
LOCATIONS = {
    'version_info.__version__': ({106, 107}, range(108, 115)),
    'version_info.__str__': ({116}, range(117, 118)),
    'version_info.__repr__': ({119}, range(120, 121)),
}
WITNESS = b"""True 0 1 1
A v2 True True
B 2 True 4
read only
no delete
4 1
"""


def native_calls(trace):
    rows = [json.loads(line) for line in trace.read_bytes().splitlines()]
    check(any(r.get('kind') == 'module' and r['module'] == 'pyparsing' for r in rows), '无模块凭据')
    names = []
    for row in rows:
        name = row.get('qualname')
        if row.get('kind') != 'function' or name not in LOCATIONS:
            continue
        first, lines = LOCATIONS[name]
        file = Path(row['file'])
        check(row['module'] == 'pyparsing' and (file == Path('__init__.py') or
              file.parts[-2:] == ('pyparsing', '__init__.py'))
              and row['first_line'] in first and row['statement'] in lines, row)
        names.append(name)
    return names


def measure(args, root):
    args.ryupy = None  # 只复用原五段 CP 合同；不接受旧诊断中的 blocked 判定。
    PREFIX['measure'](args, root)
    versions = [(args.python, '3.12.13'), (args.older, '3.9.25')]
    witness = root / 'edition.py'
    witness.write_bytes((HERE / 'witness.py').read_bytes())
    for exe, version in versions:
        same(invoke([exe, '-IBS', HERE / 'passive.py'], root, args.evidence, 'passive-' + version),
             b'passive:2 inherited:2 custom:2\n')
        same(invoke([exe, '-IBS', witness], root, args.evidence, 'edition-' + version), WITNESS)
    cases = []
    for limit, locked in PREFIX['PREFIXES'].items():
        folder = root / str(limit)
        entry = folder / 'src/entry.py'
        expected = (args.evidence / (str(limit) + '-3.12.13.stdout')).read_bytes()
        oracles = []
        for exe, version in versions:
            tag = str(limit) + '-profile-' + version
            calls = args.evidence / (tag + '.calls')
            same(invoke([exe, '-IBS', HERE / 'profile_calls.py', entry, calls], folder, args.evidence, tag),
                 expected)
            oracles.append(json.loads(calls.read_bytes()))
        names = oracles[0]
        check(names == oracles[1] and set(names) ==
              {name for name, (first, _) in LOCATIONS.items() if max(first) <= limit}, oracles)
        print('CP', limit, names)
        cases.append((limit, locked, entry, expected, names))
    if args.arm == 'oracle':
        print('仅双 CP；未验证 CIL 或 OneFile')
        return
    check(args.tools is not None, '需给 --tools')
    if args.arm == 'stock':
        # 沿用原 display 门的未修改负例判断，且要求 105 成功。
        cache = root / 'stock'
        cmd, env = DISPLAY['compiler'](args, 'stock', cache)
        for limit, locked, entry, expected, names in cases[:2]:
            proc = invoke([*cmd, 'run', entry], entry.parent.parent, args.evidence, str(limit) + '-stock', env=env)
            if limit == 105:
                same(proc, expected)
            else:
                rows = {}
                DISPLAY['observe'](rows, '115', proc, 'pyparsing', True)
                check(limit == 115 and rows == {'115': 'expected-reject:__version__'}, rows)
            check(digest(entry.parent / 'pyparsing/__init__.py') == locked, limit)
        print('旧拒绝未变', DISPLAY['verify_runtime'](args, 'stock', cache))
        return
    receipts = {}
    for arm in ('probe', 'trial'):
        cache = root / arm
        cmd, env = DISPLAY['compiler'](args, arm, cache)
        same(invoke([*cmd, 'run', witness], root, args.evidence, arm + '-edition', env=env), WITNESS)
        for limit, locked, entry, expected, names in cases:
            trace = args.evidence / (str(limit) + '-cil.jsonl')
            current = dict(env)
            if arm == 'probe':
                current['RYUPY_TEST_CIL_ENTRIES'] = str(trace)
            source = entry.parent / 'pyparsing/__init__.py'
            before = digest(entry)
            same(invoke([*cmd, 'run', entry], entry.parent.parent, args.evidence,
                        arm + '-' + str(limit), env=current), expected)
            if arm == 'probe':
                check(native_calls(trace) == names, '原始方法入口序列不符')
            check(digest(source) == locked and digest(entry) == before, '前缀或入口变化')
        receipts[arm] = DISPLAY['verify_runtime'](args, arm, cache)
    print('CLI 凭据', receipts)
    check(receipts['probe']['runtime'] != receipts['trial']['runtime'], '诊断运行时不得进入发布')
    check(limit == 128, '不是 128 前缀')
    packed(args, entry, expected, env, receipts['trial']['runtime'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--arm', choices=['oracle', 'stock', 'candidate'], default='oracle')
    for arg in ('python', 'older', 'evidence', 'archive', 'tools'):
        parser.add_argument('--' + arg, type=Path, required=arg not in ('archive', 'tools'))
    opts = parser.parse_args()
    check(__debug__ and all(p.is_absolute() for p in vars(opts).values() if isinstance(p, Path)), '绝对路径，禁 -O')
    opts.evidence.mkdir()
    with tempfile.TemporaryDirectory() as workspace:
        measure(opts, Path(workspace))
