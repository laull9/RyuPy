# 默认四源码 C3：活动根的已验证边界

仅限直接登记的隐式字典普通类；不修改模块写入、删除、provider、JIT 或显式实验的资格。
测试用的 CPython 是 3.9.25 与 3.12.13，GNU/Linux x86-64 的 OneFile 在删源码、删构建目录后单独搬迁运行，另外比对 loader 日志。以下是具体样例，不代表整个包或性能。

|场景|原生默认 JIT|实际默认 OneFile|
|---|---|---|
|不同来源同名 Cell/Twin；以及根刚发布即循环导入|与两个 CP 相同|旧版分别静态拒绝、运行时拒绝；新版两个均与 CP 相同|
|完整模块的根被捕获后，公开名被替换|与 CP 相同|仍使用原捕获对象，结果相同|
|活动根的公开绑定换成另一对象|与 CP 相同|公共绑定未恢复时明确拒绝|
|分支类已经发布，但其模块尚未完成|与 CP 相同|不把未完成的分支当完成模块，明确拒绝|
|第一次根执行失败，两个已完成的臂仍引用旧根；或重试后将旧根写回公开名|与 CP 相同|分别在汇合与尝试建立下一条边时拒绝；不接受陈旧祖先|

首段精确运行 [51347496255](https://github.com/laull9/RyuPy/actions/runs/51347496255)，后段 [51349817223](https://github.com/laull9/RyuPy/actions/runs/51349817223)；两轮各有一个**独立的较早拒绝**，所以作业本身不是全绿：

* 外部 `del source_root.Origin`：旧/新 JIT 和搬迁 AOT 都先停在模块属性删除要求全局槽同步；未探测到类所有权。
* 根自己经 `global Origin; del Origin` 删除：两个 CP 与 JIT 都能完成，AOT 静态分析将可写导出视为不稳定，E0100 且无可运行产物；同样不能计入运行时拒绝。

`PyLinkedAbsentRootTests` 独立在真实 Register/Import 与帧来源中安装测试 getter。存在时接受；PyNameError、PyAttributeError 被翻译为专属拒绝；不相关异常原样传播。这不是上述两种 Python 删除写法的 OneFile 支持证明。`independent_live_graph.py` 是另外一种模块拓扑，交叉检验同名和根循环两项；未独立跑 OneFile 前，只保留 CP 对照。
