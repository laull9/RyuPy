# RyuPy

将Python项目编译为.NET CIL及NativeAOT独立应用。编译器用Rust编写，运行时用C#编写，
兼容模式复用随包CPython标准库与第三方扩展；本地应用模块进入CIL编译链。

长期方向已规划为[全 CIL 执行与 libpython 底层化](docs/cil-execution-roadmap.md)：
全部 Python 函数体进入 CIL，内部 Python 胶水逐步收敛；C0已完成，C1–C3有已验子合同，
C4业务闭包分切实施。完整阶段与默认晋升分别验收，当前兼容模式继续维护。
RyuPy 不以运行时执行或编译任意新 Python 源码（内建 `exec/eval/compile`）为目标，JIT 也不例外；普通动态对象、模块字典和反射不是同一种能力。CPython 底层接口与必要登记胶水不可作为业务源码执行器。
见 [原生执行边界](docs/adr/0249-native-runtime-source-boundary.md)。

## 使用

RyuPy CLI本身是一个文件，C#运行时、互操作桥、SQLite依赖、许可证和shim源码均内嵌。
将`ryupy`（Windows为`ryupy.exe`）放到PATH后，在已准备好业务依赖的Python项目中执行：

```sh
ryupy main.py                         # 默认自动环境＋单文件AOT
ryupy main.py --onefile               # 显式选择同一形态
ryupy main.py --mode standalone       # 独立运行目录
ryupy main.py --mode jit              # 官方apphost入口＋internal依赖目录
ryupy main.py --native                # 纯RyuPy执行域
ryupy main.py -o release              # 指定输出根，默认./dist
ryupy main.py --cpython-entry --cpython-module web  # 显式委派入口及本地 web 包
```

Linux glibc x64 可选：对合格的自动 PBS 共享发行，构建时只裁剪随包 libpython 的两份副本。
需 GNU objcopy 与 patchelf；不改变基础发行，不裁剪应用、扩展或稳定 ABI 库。
会丢失 DWARF 源码行调试信息，原签名不再适用，请在最终发布产物生成后再签名。减小体积不保证提速。

```sh
ryupy main.py --strip-libpython-debug -o release-one
ryupy build main.py --aot --cpython-provider auto --strip-libpython-debug -o release-dir
```

默认关闭。旧环境变量 `RYUPY_CPYTHON_STRIP_DEBUG=1` 继续可用；与新选项互斥，
即使值为 `0` 或空也需先取消设置。此选项不用于 JIT、纯原生、显式 provider 清单、
原生绑定或分离符号套件；旧 `build` 不会因此自动开启 provider。

普通多文件项目的静态导入自动进入编译图。工具依次探测项目venv、激活环境和PATH中的Python，
核验完整版本和ABI，收齐已安装的第三方依赖、metadata与包资源。无需填写版本号或provider JSON，
构建工具在RyuPy私有缓存准备。`--help`查看常用调用，`--help-advanced`查看开发选项，
`--licenses`查看内嵌组件许可。

单文件应用位于`dist/main.onefile/main`（Windows为`main.exe`），搬走该文件即可运行。
启动时在独占临时目录解包，正常退出及已覆盖的中断后清理。目录发布位于`dist/main.dist`。
非OneFile公开根只保留入口和`internal/`，依赖、配置、资源、接口导出及清单集中在其中；
搬迁时复制整个目录。JIT和原生发布均需要.NET SDK 10及以上，缺失时提供官方下载及
macOS/Linux一键安装命令。原生构建机还需Python环境、平台C工具链、curl及支持
Zstandard的tar或zstd；运行生成的AOT应用无需安装.NET、Python或构建工具。
托管运行需要.NET Runtime 10及以上，生成配置允许向上使用已安装的正式主版本。CLI的帮助、版本和许可查询无需.NET或Python。

### Linux 单文件独立调试套件

Linux glibc x64 可用 `ryupy app.py --onefile --onefile-symbols detached -o out`。
仅分发 `out/app.detached/onefile/app`；同目录层级的 `symbols/` 需私下留存。
已有目标不会被替换。见[符号恢复、限制与交付规则](docs/onefile-detached-symbols.md)。

### 可选的单文件压缩档位

仅 Linux glibc x64：`ryupy main.py --onefile-compression balanced`（旧入口：
`ryupy build main.py --onefile --onefile-compression balanced`）。该档位用 Brotli
质量 6 增加打包时间，目标是缩小交付文件。省略选项仍为 `CompressionLevel.Optimal`。
两者使用相同的归档、解包校验和临时目录策略，不缓存解包结果。

[一次同载荷 ONNX CPU 对照](https://github.com/laull9/RyuPy/actions/runs/49022229568)
中，单文件约从 99.52 MB 减至 88.37 MB，单次压缩约从 2.98 秒增至 9.40 秒
（不是整个构建时间）。热缓存新进程到首次推理的中位数约从 1.216 秒降至 1.168 秒。
这是特定样本的压缩实验，不代表其他项目也会更小或更快，不影响推理算法。

## 当前验收

2026-12-24：产品提交 `33ffc0a7` 的 [固定 20 项联合验收](https://github.com/laull9/RyuPy/actions/runs/51576272589) 中，Linux x64 默认原生 JIT 与删除输入后搬迁 NativeAOT OneFile 各 **15/20**（保留 14 项、新增 Click；联合报告 promotion=false，原既定 ID 门不变）。
剩余五项：six 与 attrs 关联故意不支持的任意运行期源码（attrs 默认首墙仍为内建 int 基类）；pyparsing、python-dateutil、NetworkX 仍为普通导入或类协议待修。
分母仍为 20，未通过不改为成功；逐项首诊断及历史记录见 [兼容性清单](docs/compatibility.md)。
CPython provider 的产品功能兼容率继续单独登记。

2026-11-16：显式整模块/入口委派、编译类继承 CPython 类型、Tk 资源与发布旁件处理已接入。
macOS arm64 的真实 FastAPI 和原业务编译 SanBudget 均通过 JIT、standalone、onefile
删除输入后的搬迁行为验收，见[通用项目验收](tests/general_projects/README.md)。
原生 async 状态机与其它平台本轮验收继续单独登记。

2026-11-14：macOS arm64已经用仓库外的唯一CLI文件、全新私有缓存构建普通五文件项目；
四路原生JIT冷缓存并发、深层第三方依赖与资源、删除CLI/缓存/项目全部输入后的唯一AOT搬迁，
三流和文件副作用均与同次CPython一致。三平台运行同一[多文件项目驱动](tests/cpython/multifile_README.md)。
三平台固定CPython standalone和onefile、Linux无Python/.NET/SDK断网容器已通过；
三平台Release单文件CLI、普通/src布局及动态插件已通过独立验收；Python3.9–3.15的21项矩阵全部通过，实际结果见[版本验收](tests/cpython/version_README.md)。

固定20项目CPython provider在macOS的JIT、NativeAOT及输入删除搬迁各通过19项，attrs缺入口
模块活字典。2026-11-14 当时纯RyuPy保留门为13通过、6未支持、1失败；当前纯原生
固定20项以文首 2026-12-24 的 15/20 为准，独立登记。旧 `441c5de1` 的 14/20 保留为历史记录。范围见
[兼容性清单](docs/compatibility.md)、[平台状态](docs/cpython-platform-support.md)和[TODO](TODO.md)。

## 从源码构建

需要Rust stable（2024 edition，MSRV 1.85）和.NET SDK 10及以上。Cargo在隔离输出目录编译C#组件
并嵌入CLI，源码仓库保留源码、手写测试输入、配置和人工文档。

```sh
cargo build -p ryupy-cli
make check     # fmt、clippy、Rust/C#测试与e2e
make build     # Release单文件CLI与仅含该文件的分发归档
```

旧`build/run/probe/dump`开发入口保留原有行为，`build/run`默认纯原生执行域；例如
`ryupy build main.py`生成JIT应用入口和内部托管产物，`ryupy run main.py`编译并运行。
实现与验收合同见[ADR-0190](docs/adr/0190-project-cli.md)、
[ADR-0191](docs/adr/0191-single-file-compiler-cli.md)及[CPython provider](docs/cpython-provider.md)。

## 目录

```text
crates/
  ryupy-base/          源码管理、Span、诊断
  ryupy-syntax/        ruff 解析器封装（唯一依赖 ruff 的 crate）
  ryupy-hir/           AST → HIR：名称解析、去糖
  ryupy-ty/            类型推导与检查
  ryupy-mir/           控制流图 IR、Python 语义改写、优化 Pass
  ryupy-codegen-cil/   MIR → CIL → .dll（dotnetdll）
  ryupy-driver/        流水线编排、产物、调用 dotnet
  ryupy-cli/           `ryupy` 命令行
  ryupy-e2e/           CPython 差分测试
runtime/RyuPy.Runtime/ C# 运行时
tests/e2e/             端到端用例（.py）
docs/                  文档
```

## 文档

| 文档 | 内容 |
| --- | --- |
| [docs/quickstart.md](docs/quickstart.md) | 快速上手与发布架构说明 |
| [docs/roadmap.md](docs/roadmap.md) | CPython provider 主线与历史五阶段 |
| [docs/compatibility.md](docs/compatibility.md) | 80% 目标的计算方式、项目清单与偏差 |
| [docs/stdlib.md](docs/stdlib.md) | CPython 优先覆盖与既有原生 API 清单 |
| [docs/cpython-provider.md](docs/cpython-provider.md) | 随包宿主、对象桥与短期验收门 |
| [docs/repository-layout-plan.md](docs/repository-layout-plan.md) | 代码/测试分层与产物治理计划 |
| [docs/optimization.md](docs/optimization.md) | 各阶段的前瞻优化、守卫与性能验收 |
| [docs/architecture.md](docs/architecture.md) | 分层、依赖规则、各层 IR 设计、测试策略 |
| [docs/semantics.md](docs/semantics.md) | 支持的 Python 子集、类型映射、语义陷阱清单 |
| [docs/workflow.md](docs/workflow.md) | 开发循环、测试选择、调试手段、提交规范 |
| [docs/adr/](docs/adr/) | 架构决策记录 |
| [docs/notes/](docs/notes/) | 学习笔记 |
| [tests/README.md](tests/README.md) | 后续阶段 Python pending 用例与 CPython 基线 |
| [TODO.md](TODO.md) | 按里程碑拆分的任务清单 |


日常CI仅保留单个Linux检查；三平台发布和Python版本矩阵仅由已进入main的`v*` tag触发。
旧专项实验已归档，规则与操作见[CI说明](docs/ci.md)。
