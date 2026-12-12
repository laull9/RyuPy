"""同一 runner 上比较未裁剪/裁剪产物；原验收结束后再采样，不作饱和吞吐声明。"""
import json
import statistics

MODES = ('standalone', 'onefile')


def product_bytes(executable, mode):
    if mode == 'onefile':
        return executable.stat().st_size
    # 逻辑文件字节；不计目录项，不使用稀疏分配空间。
    return sum(p.stat().st_size for p in executable.parent.rglob('*') if p.is_file())


def run_comparison(output, variants, work, env, live):
    sizes = {mode: {name: product_bytes(variants[name][mode], mode) for name in variants}
             for mode in MODES}
    samples = {mode: [] for mode in MODES}
    for index in range(8):
        # 四种排列重复两次；每形态两政策皆各有四次先启动，且首测形态也交替。
        modes = MODES if index % 2 == 0 else MODES[::-1]
        variants_order = ('stock', 'trimmed') if index % 4 < 2 else ('trimmed', 'stock')
        for mode in modes:
            sample = {'order': variants_order}
            for name in variants_order:
                directory = work / f'strip-compare-{index}-{mode}-{name}'
                directory.mkdir()
                metrics = {}
                with live([variants[name][mode]], mode, directory / 'run', env,
                          directory / 'db.sqlite', [], metrics=metrics):
                    pass
                sample[name] = metrics['startup_ms']
            samples[mode].append(sample)
    summary = {}
    for mode, rows in samples.items():
        summary[mode] = {
            'bytes': sizes[mode],
            'median_startup_ms': {name: round(statistics.median(row[name] for row in rows), 2)
                                  for name in variants},
            'paired_startup_ratio': round(statistics.median(row['trimmed'] / row['stock']
                                                            for row in rows), 4),
        }
    with output.open('x', encoding='utf-8') as stream:
        json.dump({'scope': 'loopback-first-health-warm-cache', 'summary': summary,
                   'samples': samples}, stream, ensure_ascii=False)
    print('STRIP DEBUG A/B', json.dumps(summary, sort_keys=True), flush=True)
