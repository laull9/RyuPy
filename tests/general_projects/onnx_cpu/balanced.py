"""实编 Linux CLI 的默认与 balanced：检查真实内嵌压缩资源、失败重试与应用行为。"""
import json
import os
import shutil

from .brotli.pack import encode, negatives, tool
from .report_pair import audit, first, orders, same, summarize, CONFIG, SEED
from .stages.pack import mirror, unique


FLAG = '--onefile-compression'


def prove(helper, dist, product, root, profile):
    # 不假设独立链接的两个 NativeAOT 入口相同；每个产品单独镜像对应字节。
    root.mkdir()
    archive = mirror(dist, root / 'payload.raw')
    pack_ns = encode(helper, root, profile)
    packed = root / 'payload.br'
    archive.update(profile=profile, repack_ns=pack_ns, compressed=packed.stat().st_size,
                   resource_offset=unique(product, packed), outer_bytes=product.stat().st_size)
    shutil.rmtree(root)
    return archive


def check_cli(api, cli, helper, work, env):
    root = work / 'legacy'
    root.mkdir()
    src, out = root / 'app.py', root / 'out'
    src.write_text('print(101)\n')
    for opts in [[src, '--mode', 'jit'], [src, '--standalone'], [src, '--mode', 'app'],
                 ['build', src, '--aot'], ['build', src, '--onefile', FLAG, 'balanced']]:
        result = api.execute([cli, FLAG, 'balanced', *opts, '-o', out], cwd=root, env=env)
        assert result.returncode and FLAG.encode() in result.stderr and not out.exists(), result
    api.checked(api.execute([cli, '--native', FLAG, 'balanced', 'build', src, '--onefile', '-o', out],
                            cwd=root, env=env, timeout=1200), '旧入口真实发布')
    exe = api.audit_onefile_output(out, 'app')
    archive = prove(helper, out / 'app.dist', exe, root / 'mirror', '6')
    moved = root / '搬迁 单文件'
    shutil.copy2(exe, moved)
    shutil.rmtree(out)
    src.unlink()
    result, _, _ = api.invoke([moved], root, env, 'onefile', 'legacy', 'smoke')
    assert (result.returncode, result.stdout, result.stderr) == (0, b'101\n', b''), result
    return archive


def retry(api, cli, inputs, dist, moved, env, balanced):
    # 两次都在已发布目标上切换档位再故意省略受审 .pth 排除项。
    output = dist.parent
    cmd = [cli, inputs / 'app.py', '--bundle-data', inputs / 'data.json', '-o', output]
    if not balanced:
        cmd.extend([FLAG, 'balanced'])
    owner = output / 'app.onefile.build/owner.json'
    before = owner.read_bytes()
    result = api.execute(cmd, cwd=output.parent, env=dict(env, VIRTUAL_ENV=str(inputs / 'venv')))
    assert result.returncode and '依赖site启动钩子 coloredlogs.pth'.encode() in result.stderr, result
    assert owner.read_bytes() == before
    same(api.audit_onefile_output(output, 'app'), moved)


def run(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64' and 'RYUPY_STAGE_TRACE' not in env
    dest = args.balanced_report.resolve()
    assert not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work) and not dest.exists()
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    helper = tool(api.ROOT / 'runtime/RyuPy.OneFile', work / 'verify')
    report = dict(schema=1, revision=os.getenv('GITHUB_SHA'), seed=SEED, wheels=api.PINS,
                  controls=negatives(helper, work / 'negative'), legacy=check_cli(api, cli, helper, work, env),
                  builds={}, arms={'A': 'default', 'B': '--onefile-compression balanced'})
    ref = work / 'D' / '搬迁 产品 standalone' / 'internal'
    exe = {}
    for arm, mode in [('D', 'standalone'), ('A', 'onefile'), ('B', 'onefile')]:
        root = work / arm
        root.mkdir()
        def observe(data, dist, moved, metadata, stats, ns):
            build = audit(data, dist, moved, metadata, stats, ns, ref, False)
            if mode == 'onefile':
                proof = prove(helper, dist, moved, root / 'mirror', '6' if arm == 'B' else 'Optimal')
                assert build['native_dist_bytes'] == proof['file_bytes']
                assert build['outer_file_bytes'] == proof['outer_bytes']
                build['archive'] = proof
                retry(api, cli, inputs, dist, moved, env, arm == 'B')
                build['retry_prior_unchanged'] = True
            report['builds'][arm] = build
            print(arm, build, flush=True)
        same(frozen, cli)
        exe[arm] = api.build(cli, inputs, root, mode, env, observe=observe, balanced=arm == 'B')
        same(frozen, cli)
    shutil.rmtree(inputs)
    config = json.loads((ref / CONFIG).read_bytes())
    for a in 'DAB':
        api.verify([exe[a]], work / a, env, 'standalone' if a == 'D' else 'onefile', oracle)
    with api.readonly(exe['A'].parent), api.readonly(exe['B'].parent):
        rows = []
        for i, order in enumerate(['AB', 'BA', *orders(SEED)]):
            row = {'order': order}
            for a in order:
                tag = f'first-{i:02d}'
                row[a] = first(api, [exe[a]], work / a, env, 'onefile', tag, oracle, config)
                assert not (work / a / ('onefile-' + tag) / 'stages.bin').exists()
            if i >= 2:
                rows.append(row)
    report['rows'] = rows
    report['paired'] = {k: summarize(rows, k) for k in ('first_ns', 'exit_ns')}
    print('正式产品配对', report['paired'], flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, sort_keys=True)
