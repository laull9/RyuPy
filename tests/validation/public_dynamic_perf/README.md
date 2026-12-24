# 普通 Legacy Dynamic 公开直调守卫：一次性性能保护门

冻结旧真实 v15 c1e8d858 与新候选 cdb1d50f。两臂运行时源码相同，实际 ILC 响应引用的 Runtime DLL
也必须同 SHA-256，否则本实验拒绝。Release CLI 分别真实编译，不用 CPython 执行业务。

1. 原仓库自然 `tests/benchmarks/calls.py` 原件逐字不改，同时构建重复暴露驱动（原函数定义不改，
   原循环与输出整体重复 1/2/3 次）。双固定 CPython3.9.25/3.12.13 即时输出；两臂原件和独立 identity
   真实 JIT，重复使用实际 OneFile argv，全部经过真实 ILC 输入 PE、删源删构建目录、单文件搬迁与两类 loader 日志。
2. CLR host 对实际生成 PE 的真实公开 `PyFunction` owner 和实际生成 `hot_identity` delegate：每臂三个独立
   CLR 进程，100,000 次预热，三组各 300,000 次同真实对象返回身份，GC 不强制，无 profiler；读取本线程
   分配计数。实际 hot PE 存在真实直接叶调用；新 guard 必须在实际方法内，无 newarr/newobj/box。
   新臂所有组最大分配不得大于旧臂所有组最小值。
3. CPU 使用严格 80490b731d1216cc459c77440f4a2f8b5c48fcb8 的 initial-cgroup screen（本文件
   screen.py 原样）与 51e3e4bb 的原 Latin 调度及 gate（measure.py 对应函数原样，C=旧，R=新）。
   fresh 同一宿主固定可用 CPU，初筛和各组后真实 snapshots；无 profiling，无历史宿主复用。
   不改变 3 组未计分 pilot 的 20ms–15s 每臂 user CPU 与 ≥500ms 相邻增量，严格失败即退出75 no-score。
   合格才运行12正式均衡块。原/重复两范围 user/CPU/wall 全通过原 gate（10ms底线、250ms slope、AA、
   漂移及线性≤5%等原判据），才检查 R/C 的事先预注册 95% bootstrap 上界≤1.05 非退步。
   任何不合格不换剂量重跑，不报告普通运行时间或整体性能。原始数据写工作区外并作为运行artifact保存。
   本门只保护 no-write 自然 calls.py，不代表总体用户性能；公开重绑语义和固定项目须独立验收。
