"""只改测试外壳的常宽头读取；正式 ORT 整包只构建一次，逐字核对嵌入资源。"""
import json
import os
import shutil

from ..report_pair import audit, first, orders, same, CONFIG, SEED, summarize
from . import small
from .pack import checks, publish


def run(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64' and 'RYUPY_STAGE_TRACE' not in env
    dest = args.header_report.resolve()
    assert not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work) and not dest.exists()
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    source = api.ROOT / 'runtime/RyuPy.OneFile'
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    report = dict(schema=1, revision=os.getenv('GITHUB_SHA'), seed=SEED, wheels=api.PINS,
                  arms={'A': '正式 CLI', 'B': '相同内层程序和压缩资源，仅临时测试壳改为 13 字节头'},
                  clock='新进程热页缓存；ORT 到首次 session.run，另计退出；小程序计到首行',
                  builds={}, parity=checks(source, work / 'parity'))
    print('基线与候选短读及拒绝合同', report['parity'], flush=True)
    report['small'] = small.run(api, cli, work / 'small', env)
    print('小程序首行', report['small']['paired']['first_ns'], flush=True)
    ref = work / 'D' / '搬迁 产品 standalone' / 'internal'
    (work / 'B').mkdir()
    exe = {'B': work / 'B' / '搬迁 产品 onefile' / 'app'}
    for arm, mode in [('D', 'standalone'), ('A', 'onefile')]:
        root = work / arm
        root.mkdir()

        def observe(data, dist, moved, metadata, stats, ns):
            build = audit(data, dist, moved, metadata, stats, ns, ref, False)
            report['builds'][arm] = build
            if mode == 'onefile':
                package = publish(source, dist, moved, work / 'mirror', exe['B'])
                assert package['file_bytes'] == build['native_dist_bytes']
                assert package['stock_bytes'] == build['outer_file_bytes']
                api.image_header(exe['B'], api.rid())
                report['archive'] = package
                print('同一真实压缩资源', package, flush=True)

        same(frozen, cli)
        exe[arm] = api.build(cli, inputs, root, mode, env, observe=observe)
        same(frozen, cli)
    shutil.rmtree(inputs)
    config = json.loads((ref / CONFIG).read_bytes())
    for a in 'DAB':
        api.verify([exe[a]], work / a, env, 'standalone' if a == 'D' else 'onefile', oracle)
    rows = []
    with api.readonly(exe['A'].parent), api.readonly(exe['B'].parent):
        for i, order in enumerate(['AB', 'BA', *orders(SEED)]):
            row = {'order': order}
            for a in order:
                row[a] = first(api, [exe[a]], work / a, env, 'onefile', f'trial-{i:02d}', oracle, config)
            if i >= 2:
                rows.append(row)
    report['rows'] = rows
    report['paired'] = {k: summarize(rows, k) for k in ('first_ns', 'exit_ns')}
    print('真实 ORT 配对', report['paired'], flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, sort_keys=True, ensure_ascii=False)
