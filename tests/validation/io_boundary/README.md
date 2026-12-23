# 私验：明确保留负例，不是可合并的运行时变更

仅对 b7142671ee05f8dff7812799f0bf9a29b33eae80 的临时副本运行。A 不改一行运行时，
B 的 isolated.patch 只允许在独立归档、核对前后整棵 runtime 的条件下使用。
没有向原仓库 runtime 注册这组实验。禁止把 B 作为默认构建或项目晋升。

* frozen-clr.txt 是基线 A 确认五个属性都缺失的观测。
* cpython.txt 是 3.9.25 和 3.12.13 在独立进程的真实结果。写入/删除记录的是
  异常类别而非消息；CP 3.9 与 3.12 的只读错误文案不同。
* pre-fix-clr.txt 留存首个否决版本：缓存的 mro 函数可被写入元数据，且后续
  读取可见。不可变 tuple 并不能避免这个问题。该版本不安装。
* private-clr.txt 是 B 的固定不兼容结果。改为新绑定的只读方法，显式校验错误
  参数和不可写原生类型。ABC 仍不是 ABCMeta，用户扩展、ABC 修改语义不对等；
  _io 和 abc.ABCMeta 仍缺失；FileIO 和 BufferedReader/Writer/Random 的实体
  能打开但相应类型未从 io 导出。真实 gzip.open(rt) 读取与 TextIOWrapper
  身份单独核对。写字段及方法属性用 PyObject.SetAttr/DelAttr，项赋值走
  PyOps.SetItem，非可见 CLR 数组直接操作。原生模块读写不等于 CP provider。
* 仅 ancestors.py 的共同子集由 CI 另测 JIT、搬迁后 OneFile；普通命令
  仍需在 A 的特殊基类处失败。CLR 的差异矩阵不能解读为所有 CLI 场景等价。
  继承、构造、析构、注册表及用户流所有权均未开放。
