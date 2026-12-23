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
CPython。额外核对同轮原 20 项的版本、工具、输入和报告摘要，五个原入口的 CP
及产品字节还须与原门一致（仅允许替换 CP SyntaxWarning 的临时源码目录前缀）。
保留实际模块发射清单，不从中推断执行归属。

源与工具不变时，保留码点反例、docopt、Markdown，另测同锁 tomli、sortedcontainers、
tabulate 三个原入口与 batch_report 组合。原件只看整进程；组合区分 ready、首请求、
8 次预热、64 次不同输入的稳态批次、退出与整进程。每项两形态都按 CP/A/B 全排列两遍。
A/B 是编译期开关的两份 Runtime 与两套原生产物，不是同一镜像动态切换。

三原件和组合分别在计时外重启 A/B 两形态收取 RYUPY_STATS。目录直启核对独立私有文件；
OneFile 还核对内层继承路径，首个 stdout 写入可能被反压。两者均不声称知道写入者 PID。
alloc_bytes 是整个托管进程累计分配，含启动、所有线程及统计准备；heap_bytes 是退出时
未强制 GC 的堆量，不是可达活对象。保留各代 GC 与暂停；非业务栈或稳态独占分配。
缺失或无效的观察标记 unknown，实验不完整并拒收，不改变原 20 项评分。

逐指标校验 CP、A、B 后半/前半、配对比后半/前半、AB/BA 顺序的中位数比。
任一超出 [1/1.10, 1.10]，整轮标记 unstable-no-result；漂移或不完整时，所有
paired_B_over_A 和 consistent_decrease 均为空。保留原始诊断，不挑选有利时段。
完整且无漂移时，只在组合两种形态的 batch_ns 与 process_ns 前后半、AB/BA
均下降时标记 consistent_decrease=true。仅为方向性诊断，不认证漂移、显著性、p95 或晋升。
