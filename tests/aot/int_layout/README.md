# 整数单基布局独立差分门

只运行显式 `native-int-subclass` 及同源关闭对照。此门的成功条件包含**原包仍被拒绝**，
不是 attrs 已兼容。它读取正式 20 项清单及保护合同，只抽取一行定位诊断；
不写回项目结果，不替代完整 JIT 或 OneFile 项目矩阵。未启用 `native-forward`、
`native-text-abi`、CPython provider 或任意动态执行。CPython 仅为独立对照进程。

## 运行

以仓库根目录为工作目录。完整构建、版本固定及证据收集见
[独立 Linux x64 工作流](../../../.github/workflows/native-int-subclass.yml)。
用 CPython 3.12.13 运行门，另传 CPython 3.9.25 和已锁的 attrs 23.2.0 源码归档。
`ARCHIVE` 指向 `tests/projects/lock.tsv` 对应的原文件。两个构建须用全新、独立目标目录。
`--runtime` 是用于核对 CLI 内嵌运行时的构建证据目录，不是运行时替换开关。

```bash
set -euo pipefail
t=$(mktemp -d)
unset RYUPY_RUNTIME_DIR
run_arm() {
  local arm=$1
  shift
  local -a flags=() dll
  if test "$arm" = candidate; then flags=(--features native-int-subclass); fi
  cargo build --locked -p ryupy-cli --target-dir "$t/$arm" "${flags[@]}"
  mapfile -t dll < <(find "$t/$arm/debug/build" -type f -path "*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
  test "${#dll[@]}" = 1
  "$CP312" -IBS tests/aot/int_layout/gate.py --cp39 "$CP39" --archive "$ARCHIVE" \
    --cli "$t/$arm/debug/ryupy" --runtime "$(dirname "${dll[0]}")" \
    --evidence "$t/results-$arm" "$@"
}
run_arm baseline --baseline
run_arm candidate --onefile
```

省略候选的 `--onefile` 仅跳过三个独立输入的 NativeAOT 搬迁；原包两条编译路径仍必跑。
证据写入全新目录，包括各例原始 stdout、stderr、进程状态及双版本源码形状。不得复用旧输出。

## 合同

- 归档核验 SHA-256后逐文件核对整个展开包；入口不改写。CP 原入口非空 stdout 和空 stderr 是前提。
  两个解释器各以两种哈希种子观测实际 73 对编译和执行：导入阶段 69 次，入口阶段 4 次。
  共 17 个共享命名空间的 tuple 子类及 56 个分离命名空间的方法，其中仅 16 个
  `__hash__` 的源码随种子变化。不能把一次运行生成的哈希常量冻结成通用代码。
- 原包 `--native run` 和 `--native build --onefile` 必须正常退出 1。关闭时精确拒绝
  `attr/_make.py` 的 82:25（整数基类）、803:9（条件类体导入）、2793:13（推导式）、
  317:16（compile）和 318:5（eval）。打开时只消除 82:25，其余四处原样保留。
  超时、工具链错误、缺项或额外诊断均不通过。原包未生成可执行文件。
- 两种 PIC 状态均核对。同名普通用户类 `shadow` 两臂都应输出 `True False`。
  开启时 `entry`、`dispatch`、`bare`、`locked`、`renamed`、`allocation`、`reject_new` 和 `reject_reversed`
  也应与双 CP 的非空 stdout 逐字一致，stderr 为空。最后一个名字来自旧的语法试验；
  本布局保留真实编译方法，故反序返回须执行，而非替换成预设元组。
  装饰器、带副作用默认值、重写 hash/index/init、遮蔽 type、声明 slots 仍须明确拒绝。
- 仅 `entry`、`allocation` 与从原包逐字提取的 `locked` 进入独立 OneFile 搬迁：核对中间 DLL
  身份、公开单文件和私有树，移除原源码和构建目录，清空 PATH 后比对原始两路输出。
  不据此推断 `pickle`、`copy`、`operator.index`、其他平台或整个项目通过。
- Rust 分别检查两项 HIR、一项 MIR、一项 CIL 签名；.NET 使用同源
  `-p:NativeIntSubclass=true`、`RYU_INT39_ORACLE` 和 `RYU_INT312_ORACLE`，
  要求 7 个布局测试与根类型、inspect 测试全部通过。版本相关的
  `operator.index` 列不纳入原生断言，`int.__index__` 仍按实测核验。

- `allocation` 检验真实函数体的 `__new__`：类构造显式传入类，整数根的显式分配跳过
  覆写，实例读取不隐式绑定，允许保留非本类返回值及原异常。类的其它布局守卫未开放。
  不以此计入原包、默认路径或全矩阵。
