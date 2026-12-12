# 精确内建键分派：Linux x64 NativeAOT 对照

基线 `c5e3cf80`。生产差异仅 `runtime/RyuPy.Runtime/PyHash.cs`。
整数（CLR long）、字符串、精确根 tuple 在哈希和相等性分派入口先判型；双方均匹配同一精确类型
才提前比较。保留原哈希算法、Unicode 码点比较、tuple 逐项身份及短路，派生与混合比较走原通用路径。
外层可哈希判定不会提前探测 tuple 成员，实际求哈希仍会按顺序调用用户代码或报错。
不缓存槽位，不删除实体键，不开启 [string-pair 实验](aot-records-host-diagnostic-review.md)。

## 同机对照

Linux x64、.NET SDK 10.0.404、CPython 3.12.13。共用基线 Release CLI，以
`RYUPY_RUNTIME_DIR` 分别提供基线 A、候选 B 的 Release 运行时，逐个
`ryupy build tests/benchmarks/<name>.py --native --aot -o <独立目录>`。
ILLink 在 MSBuild 进程内运行，两臂相同。核对入口和宿主目录的 Runtime DLL 与各臂输入，
托管应用 PE 去除 COFF 时间戳后逐字相同。复制 dist 到含中文和空格的新目录，清空工具链路径、
异目录启动，另跑统计；不是删除全部源输入后的隔离环境认证。

计时用未插桩的原程序，从不同工作目录启动独立进程，含启动、退出和输出采集。同一逻辑 CPU，
预热 CPython 一次、A/B 各两次；AB、BA 交替各十对，首对起每三对追加一次 CPython 参考。
每次校验成功退出、空 stderr 和 stdout 与同次 CPython 完全一致。不删慢样本。
以下为各臂墙钟中位数（ms）；比值取每对 B/A 再求中位数，不等于中位数之比。

| 程序 | CPython | A | B | 配对 B/A | AB / BA 比值 | B 较快 |
|---|---:|---:|---:|---:|---:|---:|
| records | 124.94 | 278.61 | 251.77 | 0.883 | 0.890 / 0.871 | 17/20 |
| set_tuple | 149.27 | 172.59 | 145.55 | 0.861 | 0.861 / 0.861 | 18/20 |
| dict_ops | 117.43 | 127.33 | 116.16 | 0.929 | 0.929 / 0.936 | 14/20 |

单独搬迁统计中 records 托管分配 A/B 为 82,959,224 / 82,959,232 字节，GC0/1/2 均
14/5/2；主可执行文件 12,216,568 → 12,232,952 字节。本次不是分配优化。
records 仍约为 CPython 两倍耗时；共享宿主非独占，不能宣称全程序、跨平台或全部 26 项提速。

## 分段与回归

另建诊断入口，以原 records 源码计时生成、解析、四次 summarize，再追加四组各四轮独立遍历。
分组沿用原 tuple 计数，单键按用户累计 amount，另两组分别累计 weight() 和 amount。
八轮交替新进程，比较所有非时间输出。A→B 中位数（ms）：summarize 175.78→136.05，
tuple 分组 78.03→50.12，单键累计 38.45→26.77，调用累计 34.32→34.66，
字段累计 5.39→5.61。此诊断还观察到生成 24.92→29.30、解析 56.95→79.40 的不利变化。
额外程序的代码布局、调度和 GC 可能影响分段，不将不同程序的差值解释为精确 CPU 归因。

为核查上述不利变化，再独立构建仅在原程序插入四个 `time.perf_counter()` 读数及末尾输出的
版本。CPython、A、B 共六种运行顺序各三轮，18 组三段计时；本轮与其他构建共享主机。
生成 27.50→27.59（配对 B/A 0.995），解析 63.15→67.24（1.044，B 较快 7/18），
聚合 191.59→140.93（0.771，B 较快 14/18）。两次均观察到聚合改善，
解析变化幅度不一致，需在独占机继续检查，不能宣称解析无回退。

- 新增 `tests/e2e/phase3/aot_exact_mapping_keys.py`：码点碰撞、异构元素比较回调、
  覆盖时原键身份、数值别名、不可哈希成员。两臂 JIT 与候选 NativeAOT 均对齐同次 CPython。
- JIT 另核三个原基准、`aot_exact_tuple_comparison.py`、`dict_string_pair_identity.py`。
  后者仅核默认路径，不解除实验 MIR 的 pending。已有 pending
  `aot_dict_unpack_custom_keys.py` 的自定义键解包仍在两臂同处报 NotImplementedError。
- 设置 `PYTHON` 为固定解释器绝对路径，再执行
  `dotnet test runtime/RyuPy.Runtime.Tests -c Release`：3491 通过、0 失败，
  两个专用冻结 ABI 测试和一个专用 dedent 首次初始化测试跳过，未用本轮代签。

## 后续：短 ASCII 十进制解析

独立对照以前述精确键优化为 A，B 仅修改 `PyIntText.Parse`：只对基数 10、
1～18 位纯 ASCII 数字累积机器整数；其余输入仍走原解析器。固定 CPython 3.12.13、
Linux x64、同一冻结 CLI 和 NativeAOT 工具链，验证运行时身份及应用 PE（仅归一化 COFF 时间戳）。

60,000 行数据，24 对交替新进程：十进制求和配对 B/A 中位 0.726（24/24 变快），
解析 0.913（22/24），不调用 int 的字段长度对照 0.995。未插桩 records 另外跑 30 对，
墙钟中位 244.41→232.91 ms，配对中位 0.964（24/30），同轮 CPython 参考 123.23 ms。
两轮优化的百分比不能直接相加；项目样本仍未达到 CPython 耗时。新增边界用例检查前导零、
长整数、符号、空白、Unicode、非法字符及其他基数；针对性运行时测试 63/63。
