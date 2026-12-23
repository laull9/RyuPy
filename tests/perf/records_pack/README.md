# Linux x64 records：压缩与符号布局的同件 2×2，非默认变更

基线 1f54fe499e96683227e6f897dbb6cacc5b1f472b、SDK 10.0.403、CPython 3.12.13。
原 60,000 行源码和输出 SHA 均固定。独立 CI 只上传数字、哈希、工具版本及解析计数，
不上传 KIT、程序、原始清单、源码、目录或环境。complete=true 表示完成测量。

- C：CP 原脚本；D：联合选项本次 .dist 内层原件。
- K：实际 `ryupy records.py --native --onefile --onefile-symbols detached --onefile-compression balanced`。
  原生入口、原名符号与原始 SDK native、publish、.dist、KIT 逐字比对，校验 GNU
  debuglink CRC、Build ID、addr2line 源码行及受信 pair 摘要，5 项损坏负控。
  KIT 仅私有留存，不放在运行目录。严格只外置该 SDK 文件和对应清单项，不删除其他 .dbg。
- A/B：含符号树，分别为 Optimal 与 balanced(q6)；E/F：同一树的外置符号版，同样两档。
  四臂用原 Pack.cs 和 Launcher.csproj 独立重封。每档都用正式解码器确认整条 raw 字节和 EOF，
  逐字确认压缩流在相应外壳只出现一次。F 还与 K 的完整压缩资源逐字一致。
  A 不是重新调用默认 CLI；只有 K 是官方联合入口。F/K 校准若同量级或顺序反转，
  不把差异归给档位，更不外推为默认发布提升。构建和打包计时只作探索，不能直接相减。

- 先保留首次运行，不计入 28 组 7 臂平衡顺序；均为新进程，文件页有预热，不清缓存。
  first_byte_ns 是父进程读到首个 stdout 字节，已包含生成、解析和四轮汇总及管道/调度，
  不是“解包完成”。exit_ns 包含清理。Linux wait4 CPU 含已等待子树；
  peak_kib 是单进程最大值，不是运行树合计。块操作不是物理 IO 字节。
- 记号 XY 表示逐对 Y−X 及 Y/X；AB、EF 分离压缩档位；AE、BF 分离保留符号的交付布局；
  AF 比较联合效应，FK 校准重封，CK 和 DK 体现实际用户差距。交互项为每组
  (F−E)−(B−A)。不把上一轮探针解码时间加减到本轮结果，不按同名脚本跨主机相减。
  单个因子受另一个因子、缓存和本次档案结构影响，不能作为推理或用户代码提速证据。
