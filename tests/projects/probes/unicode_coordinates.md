# 文本坐标试验（默认关闭）

只在 `ExperimentalTextCoordinates=true` 编译 Runtime 时启用。语义条件是所需窗口的每个
UTF-16 单元都不是代理项；不依赖包名、方法名、仅抽查前缀或 ASCII 语料。正下标只需确认
前面恰有对应个数的码点，再对目标自身取宽度；负下标仍先求长度。正则整个 subject 均须
满足条件才省略边界表。若含代理项则沿用原分支，既有正则对分离代理的限制不在此处宣称修复。
重复调用仍有检查成本，不能解读为全局常数时间索引。无跨请求强缓存。

触发：仅实验分支 `wip/real-project-aot-20261212` 已命中 frozen-projects-onefile 路径的
push，且提交标题以 `[profile:coordinates] ` 开头。原 20 项仍按默认路径验收；独立
`coordinates.json` 不修改计分。两臂各跑文本、Unicode 和正则 Runtime 测试；使用同一 CLI，
先确认 Runtime DLL 确实不同，再核对 ILC 实际 HintPath 与两份真实 Runtime。只有应用 CIL
可忽略 COFF 时间戳，其它字节必须相同。拆除构建输入后，目录及 OneFile 分别比较同轮
CPython。额外核对同轮原 20 项的版本、工具、输入和报告摘要，docopt、Markdown 的 CP
及产品字节还须与原门一致（仅允许替换 CP SyntaxWarning 的临时源码目录前缀）。
保留实际模块发射清单，不从中推断执行归属。

四项：专门码点反例、锁定 docopt 及 Markdown 原入口、驻留组合。先验证输出，驻留样本的
进程身份和内存另轮观察；计时执行 CP、A（关闭）、B（打开）的全部排列两次，逐臂、逐项
保留配对比、前后半段和 AB/BA 顺序差别。另启动进程采集 RYUPY_STATS，记录其墙钟，
不并入计时样本。alloc_bytes 是整个托管进程累计分配，含启动、全部线程及统计准备；
heap_bytes 是退出时未强制 GC 的堆量，并非可达活对象。此门不认证漂移、不报告 p95，
不得用降低采样分配量代替跨项目收益或直接默认晋升。另保留 Gen0/1/2 和暂停时间，
避免将分配减少误解为所有代都回收更少。

每个指标单独检查 CP、A、B 后半/前半的中位数比、配对比的后半/前半、AB/BA 两种
先后顺序的配对比。任一超出预设的 [1/1.10, 1.10]，则该指标标为
`unstable-no-result`，总体配对值置空，原始诊断保留。任一指标不稳使整个报告
`timing_status` 同样无结果；其余仅为 `diagnostic-only`，不做显著性或推广判断。
`complete` 仅表示取证完成。
