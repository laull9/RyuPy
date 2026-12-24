# 显式普通嵌套函数所有权（实验）

仅 Linux 原生 `run` 或资源完整的 `build --aot/--onefile`：通过
`--native --instance-module MODULE --instance-owned-closures` 显式选择一份同级硬普通源码。
不自动选择模块，也不能与 `--instance-direct-globals` 混用。

这一能力独立于 `globals()` 语法。实际源码位置、严格同步嵌套语法、
AOT部署锚及真实签名/State/Env 工厂分别验证，随后消费既有原生 owned-cell 收据。
函数 owner 及字典是原本的 `PyModuleExecutionContext.State.View`，公开 cell 是
原本的共享实际 (object[1])，不创建镜像命名空间或双写表。

不提供入口、包、星号、provider、foreign、typed、class/class-cell、generator、
async、lambda、一般旧Legacy函数或 C3 签发的新增权限。原有自动直接globals、
显式普通Instance（未传此实验选项）及旧Legacy的选择和行为均保持。
一般可变全局槽与任意callable重绑仍需要独立统一存储/失效证明；本验证只证明
普通原生实例标量字典和同一代/失败代引用身份，不能据此迁移不明模块。
