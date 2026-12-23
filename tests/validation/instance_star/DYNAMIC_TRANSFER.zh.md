# 普通实例模块的动态星号传输（内部候选）

这不是新的 CLI 开关，也不改变既有 Legacy / 显式实例星号、包或导入编排。只测
`IMPORT_NAME` 完成后的值传输：两端是预先登记的不同顶层普通源码模块，接收端在初始化，
来源已完成；同时验证活缓存对象、实际代码和执行上下文，不能用同名旧对象替代。

隐式模式先复制实际字典的有序键，再逐项读取值并写入目标。显式名单保留私名与重复项；
精确 list/tuple 或实现普通原生 `__getitem__` 的实例按索引读取。不先调用 `__iter__` 或
`__len__`；替换模块的 `__all__` 不改变进行中的序列。仅索引取名产生的 IndexError
结束，后续错误不撤销既有写入。运行用户索引后重新核验登记，不用可改字段当权限。

- 双版本 CPython：直接运行 `dynamic_export_protocol.py`，不缓存生成预期。
- 托管 Runtime：`dotnet test runtime/RyuPy.Runtime.Tests --filter FullyQualifiedName~DynamicStarTransferTests`。
- 仍拒绝包/相对 fromlist、模块 `__getattr__`、非原生对象协议、非普通执行上下文、未经证明
  可安全覆盖的旧值；名字中的 str 子类和外部对象不被误报为普通非字符串。
- 无 HIR/MIR/CIL 发射、NativeAOT、固定项目或性能声明。可运行产品接线须另过默认星号回归、
  原程序、搬迁 OneFile 和执行归属，不能把此合同的单测换算成项目通过率。
