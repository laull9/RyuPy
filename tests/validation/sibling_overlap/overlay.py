"""仅临时 git worktree 的 HIR 试验。检查初始及最终文件集合，不能覆盖工作分支。"""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = Path('crates/ryupy-hir/src')
MAIN = ROOT / 'legacy_star.rs'
EXPECTED = {'legacy_star.rs': '4eb9821077fcda923ae05fc7520db69ae73edf4d8d28e3a4b02742d6e0e23517',
            'overlap_tests.rs': '385c73904afa70d811648453bac54827b70aea4d5c8db8def278b86c9cccf12c',
            'overlap.rs': '8ec9b5a26c2d6c0dfa69007984c79a8b1f7e0ec0c304c8202088c20e4cf03d5d'}


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def git(*args):
    return subprocess.check_output(['git', *args], text=True).splitlines()


def transform(src):
    def replace(before, after):
        nonlocal src
        check(src.count(before) == 1, before)
        src = src.replace(before, after)

    replace('mod self_read;', 'mod overlap;\nmod self_read;')
    replace('pub struct StarExports {', 'pub struct StarExports {\n    direct: overlap::Imports,')
    replace('        facade: false,', '''        direct: if explicit {
            Default::default()
        } else {
            overlap::direct(&parsed.module.body, None)
        },
        facade: false,''')
    replace('                facade: true,', '                direct: Default::default(),\n                facade: true,')
    replace('\n            facade: true,', '\n            direct: Default::default(),\n            facade: true,')
    replace('''        if plan.names.iter().any(|name| {
            fixed.contains(name)
                || imports.iter().any(|r| {''', '''        if plan.names.iter().any(|name| fixed.contains(name)) {
            continue;
        }
        let conflicts: BTreeSet<_> = plan
            .names
            .iter()
            .filter(|&name| {
                imports.iter().any(|r| {''')
    replace('''                })
        }) {
            continue;
        }
        for n in &plan.names {''', '''                })
            })
            .map(String::as_str)
            .collect();
        if !conflicts.is_empty() {
            if !globals.dataclass_markers.is_empty()
                || !overlap::accepted(parsed, info, range, leaves, &plan.direct, &conflicts)
            {
                continue;
            }
            // 整条边准入后才撤销静态身份；执行时仍对真实叶子逐项写入。
            for name in conflicts {
                globals.exception_imports.remove(&Name::from(name));
            }
        }
        for n in &plan.names {''')
    return src


def main(mode):
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    check(mode in ('apply', 'audit') and Path.cwd() == temp / 'overlap-trial'
          and (Path.cwd() / '.git').is_file() and Path.cwd() not in HERE.parents
          and git('rev-parse', '--abbrev-ref', 'HEAD') == ['HEAD']
          and git('rev-parse', 'HEAD') == [os.environ['GITHUB_SHA']], '非指定临时工树')
    before = subprocess.check_output(['git', 'show', f'HEAD:{MAIN}'])
    check(sha256(before).hexdigest() == 'c22d7fe7715a26112f87b6b362e23a201e80c60a8a13f04bb755665775d9df7c', '源 SHA')
    data = {MAIN: transform(before.decode()).encode()}
    for name in ('overlap.rs', 'overlap_tests.rs'):
        data[ROOT / 'legacy_star' / name] = (HERE / name).read_bytes()
    check({k.name: sha256(v).hexdigest() for k, v in data.items()} == EXPECTED, '变换摘要')
    flags = ('status', '--porcelain', '--ignored', '-uall')
    for p, raw in data.items():
        check(p.parent.resolve(strict=True) == p.parent.absolute() and not p.is_symlink()
              and len(raw.splitlines()) <= 600, p)
    if mode == 'apply':
        check(not git(*flags), '工作区非空')
        for p, raw in data.items():
            check((p.stat().st_nlink == 1 if p == MAIN else not p.exists()), p)
            p.write_bytes(raw)
    expected = sorted((' M ' if p == MAIN else '?? ') + str(p) for p in data)
    check(sorted(git(*flags)) == expected, '非试验文件变化')
    for p, raw in data.items():
        check(p.stat().st_nlink == 1 and p.read_bytes() == raw, p)
        print(p, sha256(raw).hexdigest())


if __name__ == '__main__':
    main(sys.argv[1])
