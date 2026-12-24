# 显式字典上的静态 exec 子合同（候选）

这不是动态 Python 执行器。仅在 Legacy 纯原生编译域，直接调用
`exec("…", globals_dict[, locals_dict])` 的源码字面量可在构建时使用既有 Ruff 解析器生成 HIR。
接受 ASCII 源码的 `pass` 和单目标名称赋值（右侧为另一名称、0–256 整数、布尔或 None），最多 64 条语句 / 16 KiB。
每条赋值在已有 CIL 调用路径上有独立执行点；不向运行时递交 AST 或操作码，不调用 CPython。

- 先从定义模块真实槽（未绑定才读默认内建）取得调用目标，再从左到右求实参；若替换了目标，原字符串和字典原样传给它，不执行冻结体。局部、自由和普通静态函数的同名绑定保持原路径。
- 只在最终链接图出现编译器发出的执行点时，于应用入口、任何用户代码之前发布一次原生 callable；普通产物不增启动引用，不给未实现的运行时能力背书。关闭源码的 Trace V1 域不准入此形状，维持完整 PE 检查。
- 两个字典可不同。读取顺序为 locals → globals → 进入时捕获的 builtins，所有写入作用于 locals。缺失内建表时将实际共享原生表写回 globals。
- 在 `<string>` 的原语句行保存错误；已成功的写入保留，后续语句不执行；正常与失败路径都不泄漏跟踪栈深度。
- 未准入的形状不偷偷求值：任意运行期源码与其代码对象的执行不纳入支持目标（[ADR-0249](adr/0249-native-runtime-source-boundary.md)）；其它未证形状（隐式调用者命名空间、自定义映射、间接调用、函数定义、跨执行域帧）仍不由本合同认证。静态不支持项保留 E0100；运行期未准入的对象明确报不支持。故不能据此宣称 six 或固定 20 项分子提升。
- 常驻验证：`cargo test -p ryupy-hir static_exec::tests`、`dotnet test runtime/RyuPy.Runtime.Tests --filter FullyQualifiedName~PyStaticExecTests`、`tests/e2e/phase3/aot_exec_static_namespace.py`（含跨模块替换）。
