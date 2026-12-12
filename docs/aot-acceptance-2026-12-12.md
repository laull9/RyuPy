# RyuPy NativeAOT：2026-12-12 实际交付与性能验收

## Matplotlib 3.9.4 上游股票图

[CI 49000733627](https://github.com/laull9/RyuPy/actions/runs/49000733627) 在 `f4494ad` 的四组配置全部通过：

| 系统 | 固定 CPython | 目录 | 单文件 |
|---|---|---|---|
| Linux x64 | 3.9.25 | 通过 | 通过 |
| Linux x64 | 3.12.13 | 通过 | 通过 |
| macOS arm64 | 3.12.13 | 通过 | 通过 |
| Windows x64 | 3.12.13 | 通过 | 通过 |

执行 Matplotlib 官方原样 `stock_prices.py` 和验收入口。删去私有构建源码与虚拟环境后只读搬迁，
默认和调用方 RC 两个独立运行中分别逐像素比对 600×800、480×640 RGBA，检查字体、样式、CSV、
默认配置与原生加载来源。目录副本逐个删除四种资源时按预期失败。Windows 用真实 ACL 反证写入；
macOS 的 Agg 非交互警告只允许现场证明过的来源格式不同，不允许警告缺失或新增。
入口和项目本地模块为 CIL；Matplotlib、NumPy、Pillow 等使用随包固定 CPython/wheel。
这不是 GUI、交互后端或任意第三方包的保证。验收代码见
[matplotlib_agg](../tests/general_projects/matplotlib_agg/README.md)。

## Linux x64：固定 26 项 NativeAOT standalone 基准

[CI 49000498463](https://github.com/laull9/RyuPy/actions/runs/49000498463/job/150715823588)；
源码 `83b6c5761f7b78f5ff1872d5c883e286d58e1171`，CPython 3.12.13 / .NET SDK 10.0.403。
同一 Ubuntu 24.04 共享 runner，每项一次热身、六对交替独立进程；stdout/stderr/退出码先匹配。
峰值 RSS 来自未插桩计时进程，分配和 GC 另测。这里比较每项中位数，不与不同机器的旧表直接换算。

- 26 项全部完成，17 项 AOT 耗时更低；CPython/AOT 耗时几何平均比为 **1.48×**。
- 去掉收益最大的 `str_concat`，其余 25 项仍为 **1.31×**。
- 26 项 AOT 的峰值 RSS 中位数均更高；几何平均 AOT/CPython RSS 比为 **1.76×**。

| 用例 | CPython ms | NativeAOT ms | CPython RSS MiB | NativeAOT RSS MiB |
|---|---:|---:|---:|---:|
| records | 145.83 | 214.30 | 27.55 | 73.18 |
| comprehensions | 82.68 | 126.69 | 22.78 | 52.14 |
| generators | 287.56 | 400.81 | 22.78 | 40.97 |
| list_ops | 150.62 | 133.72 | 32.54 | 91.93 |

优先在真实 records 负载下隔离对象分配、GC 与进程峰值；未设生产吞吐或跨平台速度保证。
FastAPI 的真实服务和缩包 A/B 独立记录于 [三平台 TCP 验收](aot-fastapi-cross-platform-acceptance.md)，
默认原生 JIT 20 项矩阵也不纳入本表。
