# 实验普通 ABC 类图验收

这是项目兼容性的一个**文件级**门，不代替固定项目入口和整包验收。运行时只在构造时
进行身份与布局验证。默认纯原生 AOT 只接受结构可核的窄子集：直接稳定的 Mapping/Set
根（含有序双根）和先提交的同模块单基后代，类体限普通方法、字面量槽或隐式字典。
方法签名不含注解或需执行的默认表达式。JIT 仍使用旧路线，显式 feature 单独验证。CPython 仅生成外部差分参考。测试
应用始终使用 `--native`，不启用 provider。

## 复现

使用同一工作树的工具与运行时、CPython 3.12.13（普通 GIL）、.NET 10 和已锁定的
NetworkX 3.3 sdist。下例在 Linux x64/glibc 上运行；输出目录必须全新。
`CilEntryProbe` 是仅限诊断的构建属性，禁止拿该产物做性能测试。

```sh
cargo build --locked -p ryupy-cli --target-dir "$RESULT/ordinary"
cargo build --locked -p ryupy-cli --features native-abc-views
cargo test --locked -p ryupy-driver --features native-abc-views --lib native_abc_views
dotnet build -c Release -p:CilEntryProbe=true runtime/RyuPy.Runtime
export RYUPY_RUNTIME_DIR="$PWD/runtime/RyuPy.Runtime/bin/Release/net10.0"
cli="${CARGO_TARGET_DIR:-target}/debug/ryupy"
gate=tests/aot/ordinary_mi/view_gate.py
python3.12 -IBS "$gate" "$ARCHIVE" --cli "$cli" --mode jit --disabled-cli "$RESULT/ordinary/debug/ryupy" --evidence "$RESULT/jit"
python3.12 -IBS "$gate" "$ARCHIVE" --cli "$cli" --mode onefile --check-loader --evidence "$RESULT/onefile"
```

- `coreviews.py` 取自已锁 sdist 的 `networkx/classes/coreviews.py`，逐字节复核 SHA-256，
  使用完整原文件独立导入，不用伪造的 networkx 包。11 个类覆盖嵌套、并集与过滤，
  保留共享引用、复制、缺键和动态谓词。另用无关例反转 Mapping/Set 的先后顺序，
  验证相等性、父槽和多层子类。不是按包名分流。
- 先比 CP 原运行与 profile 运行的双流，再核对实际 CIL 输入 PE 的精确构造调用点，
  以及执行中首次到达的源码语句。词法名、首行、方法体区间、模块、调用数由
  `tests/projects/compiled_class_graph.py` 的共用检查器校验。模块行不能充当方法行；
  无限定名合成帧另报 unknown，不计作成功。命中选择的方法不等于整个依赖闭包已证明。
- 独立目录和 OneFile 在删掉输入和构建目录后从带中文及空格的新路径执行，清空 PATH；
  先核独立目录，再删除该目录后单独执行 OneFile。
  `--check-loader` 另在仅放独立产物的目录检查 glibc 加载日志；只能证明该次动态加载，
  不推断其他平台、静态链接或所有进程均无 CPython。
- 构造权限只授予稳定导入的真实 Mapping、Set 或同模块同次执行已提交的基类。
  先冻结基值，类体和 C3 成功并完成布局后再提交。仅支持已有空槽合同或精确的普通
  ASCII 字段元组；冲突按 ValueError，重复槽、父槽遮蔽、私有名改写和动态槽暂拒绝。
  不为特殊布局、装饰替换、任意元类或注册协议提供隐式通道。
- 对照应另建无 `native-abc-views` 的 CLI：同一运行时和输入预期在 JIT 拒绝非空槽，
  NativeAOT 的两个已证明布局是正例；另设一般类体字段写入作为发射前 C3 拒绝的负例。真实 Click 的 `io.TextIOWrapper` 不是普通 ABC。
  完整 NetworkX 的动态 Config 替换和装饰器运行时代码生成仍须独立验收。
