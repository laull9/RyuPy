"""验证真实 Cargo 回执；测试名、运行数、失败与跳过都须精确匹配。"""
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

FEATURE = 'ordered-sibling-contract'
CASES = {
    'ordered_sites_preserve_real_reads_and_rebindings',
    'forged_graph_nodes_are_not_issued',
    'path_is_exact_not_a_stem_or_normalized_alias',
    'ordinary_selection_does_not_widen',
    'wrong_association_same_range_or_changed_owner_fails',
    'only_frozen_current_state_and_order_are_admitted',
    'every_emission_path_stops_before_any_unwired_abi',
}


def check_cli(log):
    seen = set()
    records = [json.loads(line) for line in log.splitlines()]
    for record in records:
        if record['reason'] != 'compiler-artifact':
            continue
        target = record['target']['name']
        if FEATURE in record['features']:
            raise ValueError(('默认构建意外激活试验', target))
        if target in {'ryupy', 'ryupy_driver', 'ryupy_hir'}:
            seen.add(target)
    final = [r['success'] for r in records if r['reason'] == 'build-finished']
    if seen != {'ryupy', 'ryupy_driver', 'ryupy_hir'} or final != [True]:
        raise ValueError(('默认 CLI 构建不完整', seen, final))
    print('默认 CLI、driver、HIR 都没有启用试验')


def check_tests(log, expected):
    cases = re.findall(r'^test (\S+) \.\.\. ok$', log, re.M)
    count = len(expected)
    summary = rf'^test result: ok\. {count} passed; 0 failed; 0 ignored; 0 measured; \d+ filtered out;.*$'
    if (set(cases) != expected or len(cases) != count
            or re.findall(r'^running (\d+) tests?$', log, re.M) != [str(count)]
            or len(re.findall(r'^test result:', log, re.M)) != 1
            or not re.search(summary, log, re.M)):
        raise ValueError(('实际测试名或结果不符合合同', cases, sorted(expected)))
    print('通过精确核验', count, sorted(expected))


def formatted(data):
    # 只向 stdin 输入单个完整源码，不改写测试树，不借格式化更换受测字节。
    return subprocess.run(
        ['rustfmt', '--edition', '2024', '--config', 'skip_children=true', '--emit', 'stdout'],
        input=data, check=True, stdout=subprocess.PIPE,
    ).stdout


def inspect_format(output):
    scope = runpy.run_path(str(Path(__file__).with_name('overlay.py')))
    output.mkdir()
    for key, (_, expected) in scope['HASHES'].items():
        file = scope['path'](key)
        if file.suffix != '.rs':
            continue
        raw = scope['regular'](file)
        code = formatted(raw)
        if (sha256(raw).hexdigest() != expected or not code or code != formatted(code)
                or len(code.splitlines()) > 600):
            raise ValueError(('非原始输入、格式不收敛或文件过长', file))
        if code != raw:
            target = output / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(code)
        print(file, '原文一致' if raw == code else '原文需格式化', sha256(code).hexdigest())


def main():
    mode, location = sys.argv[1:]
    if mode == 'fmt':
        return inspect_format(Path(location))
    log = Path(location).read_text()
    if mode == 'cli':
        return check_cli(log)
    if mode == 'seven':
        return check_tests(log, {'ordered_sibling_tests::checks::' + n for n in CASES})
    if mode == 'disabled':
        if log.strip() != '0 tests, 0 benchmarks':
            raise ValueError(('默认测试集合应为空', log))
        print('默认测试二进制没有实验入口')
        return
    raise ValueError(mode)


if __name__ == '__main__':
    main()
