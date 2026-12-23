# Linux 显式纯原生单包实验

本入口与实验 JIT 包、普通显式实例 AOT、默认模式互相独立。仅供不需要运行时查找的本地包；没有新增第三方包兼容性结论。不得用此测试替代原始项目入口的兼容性验证。

```sh
ryupy --native --native-aot-package --instance-module invoice build main.py --aot --resources resources.json
```

可将 `--aot` 换为 `--onefile`。只有一个入口目录、一个顶层包和其直接子模块；入口通过 `import invoice` 使用包，包内通过 `from . import rates` 读取普通子模块。每个非入口源码必须具备精确的虚拟资源锚点。例：

```json
{"schema_version":1,"modules":[{"module":"invoice","files":[]},{"module":"invoice.rates","files":[]}]}
```

锚点仅提供元数据，不承诺有可打开的 .py 文件。清单不可声明数据文件，源码不复制到产物。驱动按解析结果检查规范路径、普通单链接源码、包及父子身份、每条静态导入、闭图和执行域。进一步沿用普通 AOT AST 检查、MIR 验证及资源冻结时的源码复核；在 UnitMeta 和最终链接模块上分别核对索引、属主与相对位置。

仅支持包内普通函数、简单赋值和有限表达式；不是解释器沙箱。拒绝额外根、候选、自动来源、provider、子包、动态导入、星号、钩子、类、直接 globals 和数据资源。已有 JIT 实验开关仍拒绝 AOT。另一个未获新开关授权的旧显式实例 AOT 请求仍不能选择包。

Linux 验证：
```sh
cargo test --locked -p ryupy-driver --lib explicit_package
cargo test --locked -p ryupy-cli explicit_native_package
python3.12 tests/validation/native_aot_package/check.py target/debug/ryupy
```
最后的脚本用同一次 CPython 动态计算结果，分别运行两种原生布局。构建后复制到含中文和空格的新目录，删除输入和整个构建树，以空 PATH、无效 Python 环境从其他工作目录各启动三次，对照 stdout、stderr 与退出状态。

本模式仅用旧式显式资源构建入口。应用入口的 `--onefile-symbols detached` 保持独立，两个模式不可组合。

专用 CI 另运行 `dateutil_negative.py`：按项目锁定 SHA256 读取 python-dateutil 2.9.0.post0 原版初始化、版本和 easter 三个文件。原版通过动态导入完成延迟访问，超出单包静态合同，应在 AOT 预检拒绝而非生成一个不完整的产物。该检查不是固定 20 项的原版入口，不属于支持声明。

专用工作流另存 `explicit-package-evidence-<sha>-<attempt>`。先核对本次 CLI、源码锁和实际工具链，再看两种布局各自的测试记录。证据只包含合成用例的结果、文件名、摘要、负例诊断与测试日志，不提供可发行的安装包。失败时可能只有部分记录，缺少任一布局的报告不得计为通过。
