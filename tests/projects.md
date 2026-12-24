# 项目级运行（M2.0）

固定项目集的**验收路径**：编译项目的入口样例、真正运行、并与 CPython 基线逐字节比较。
编译成功、`import` 成功都不算通过。

2026-12-24：[ADR-0249](../docs/adr/0249-native-runtime-source-boundary.md) 将任意运行期 Python 源码的 `exec/eval/compile` 明确列为设计限制。原固定 20 的选集、入口、版本、输入、全部状态、保留与默认晋升判据不变；设计限制不算项目通过或从分母移除。最新 [v29 联合门](https://github.com/laull9/RyuPy/actions/runs/51576272589) 两原生模式各 15/20，仍 `promotion=false`。首诊断与待修分类见 [现时兼容登记](../docs/compatibility.md#2026-12-24-纯原生固定-20-项现状)，历史矩阵继续保留。

## 选集

`tests/projects/manifest.tsv` 是唯一事实来源，TAB 分隔 8 列：

| 列 | 含义 |
| --- | --- |
| `id` | 项目标识，也是 `entries/<id>_sample.py`、`baselines/<id>/` 的目录名 |
| `category` | 用途分类：通用库 / 数据结构 / 配置解析 / 文本与数据处理 / 命令行工具 / 终端与文件自动化 … |
| `pypi` | PyPI 包名（来源） |
| `version` | 固定版本，不做「最新版」跟随 |
| `import` | 顶层导入名，用于说明阻塞发生在哪个模块 |
| `entry` | 入口样例，相对 `tests/projects/` |
| `test_scope` | 上游测试范围（当前阶段只跑入口样例，逐 API 的移植测试在 Phase 3 补） |
| `deps` | 传递依赖，`name==version` 逗号分隔；`-` 表示无 |

20 个项目覆盖 6 类用途，全部是纯 Python：依赖 C 扩展的项目放到 Phase 4 的可引入性矩阵，
不进这个分母。入口样例必须与包名不同名（`<id>_sample.py`），否则入口脚本所在目录会先命中
自己的文件名，`import` 到的是样例本身。

## 三个命令

```bash
python3 tests/fetch_projects.py          # 抓 sdist 到 third_party/projects/（不进版本库）
python3 tests/run_projects_baseline.py   # 用 CPython 记录基线到 tests/projects/baselines/
cargo run -p ryupy-e2e --bin projects    # 用 RyuPy 跑同一入口并对照基线
```

- 抓取：`lock.tsv` 记录每个发行包的 URL 与 sha256；sha256 与上一次不一致时直接失败（上游被替换
  属于需要人工确认的事件）。源码目录不进版本库，`--refresh` 才重新下载。
- 基线：每个项目写 `baselines/<id>/stdout.txt` 与 `meta.txt`（解释器版本、日期、退出码、最后一行
  stderr）。基线是「答案」，失败说明入口样例或环境有问题，不是 RyuPy 的能力声明。
- 运行：结果写 `target/e2e/projects/projects.jsonl` 并打印汇总表；`--only id,id` 只跑指定项目。
  M2.9 起 runner 会把项目源码与传递依赖的 `third_party/projects/<包>-<版本>/`
  （含 `src/` 布局）加入模块搜索根，因此「找不到第三方包」不再是统一阻塞，
  首个编译 / 运行错误就是该项目的下一项阻塞。

`make projects-baseline`、`make projects` 是对应的快捷命令。完整项目运行不进入 `make check`：
它需要事先准备的官方源码；提交门禁继续离线可跑，但包含项目门禁本身的离线失败注入测试。

## 状态口径

| 状态 | 含义 |
| --- | --- |
| `native` | 编译 + 运行通过，stdout 与 CPython 基线逐字节一致 |
| `unsupported` | 编译被拒（明确诊断），属于已知未实现能力 |
| `failed` | 编译通过但运行失败或输出不一致 |
| `not-evaluated` | 缺基线或入口样例，未运行 |

`native` 才进入兼容性分子。`unsupported` / `failed` 的 `detail` 字段就是「下一项阻塞」，
兼容性清单按它排序。

## 结果文件

```json
{"id":"six","pypi":"six","version":"1.16.0","status":"unsupported","entry":".../six_sample.py","scope":"...","deps":"-","detail":"[E0100] Error: 不支持普通 import"}
```

一行一个项目，字段固定。`docs/compatibility.md` 的项目矩阵与本文件同源，更新时两边一起改。


## P0：按项目 ID 的保留与默认晋升门禁

`tests/projects/protected.json` 是显式审阅的保护合同，不是第二份可变选集。它记录固定20个ID、
manifest/lock/入口的冻结口径、现有十一项保留集合及历史回归阻断。任何新通过只报告，
不会自动改写该文件。版本、依赖与入口仍来自原 manifest；禁止裁剪源、缩分母或重录答案求绿。

- **保留门**：tomli、docopt、tabulate、texttable、chardet、wcwidth、colorama、termcolor、
  binaryornot、progress、toml 每一项都必须 native。丢一项同时增加另一项仍失败，不能只比较总数。
- **默认晋升门**：保留门通过，而且晋升列表中的 progress 必须 native。历史 db866ead 的真实默认
  矩阵是 **9 native / 8 unsupported / 3 failed**，当时 progress 因显式 super 失败；
  后续已把通过的 progress 与 toml 纳入保留合同。新增逐项目证据不代替完整矩阵复验。
- 两门都运行完整20项原入口并保留每项状态。通过只涵盖这些入口，不等于完整库兼容、16/20目标
  或最终产品发布验收；性能、AOT及其它发布条件另验。显式字体/模块实例配置不混入默认结果。

```bash
make projects-fetch                    # 仅首次准备；门禁本身绝不联网或升级
make projects-preserve                 # 本候选 runtime + runner 构建，独立完整20项
make projects-promote                  # 再跑完整20项，progress未恢复时非0
make projects-preserve PROJECTS_STORE=/absolute/path/to/prepared-store
make projects-promote PROJECTS_OUTPUT=/absolute/path/to/new-evidence-directory
python3 -B tests/test_project_gate.py    # 离线框架单测，已进入make check的python-baseline
```

源码 store 结构沿用 fetch：`_dist/<lock中的归档名>` 和 `<pypi>-<version>/<归档原顶层>/…`。
可复用已准备目录；门禁逐归档核对 lock SHA256，再逐文件对照**全部解压源**，拒绝缺失、
增加、修改或内部链接。只核对被固定项目实际要求的包，lock 中额外登记的包不会改变20项分母。

门禁使用现有 Rust `projects` runner/driver，不复制编译器逻辑；每项唯一输出目录和同轮 run-id，
父进程监管编译+JIT期限并终止整个进程组。CP 使用固定版本、`-S -B`、全部原源搜索根；编译只用
本项目及manifest明示依赖，Session使用默认值。CP与JIT stdout按原字节比较原golden，stderr原样
保存（例如docopt的上游SyntaxWarning，不强求CP与JIT stderr一致）。当前监管实现只验收POSIX。

默认证据写入 `target/e2e/project-gates/<随机ID>/`，可指定不存在的目录。包含：
`run.json`（候选HEAD+工作树、工具hash、合同、完成标记）、`sources.json`、`matrix.json`、
`summary.json`，以及每项目CP/运行器/编译诊断/JIT原流；发布文件在独立的 `jit-product/`，用 canonical
布局和随包 Runtime 字节核验，不把 CPython 原流放进原子发布根。未完成只有partial或invalid摘要，
不能把它当有效矩阵；已存在目录一律拒绝，不覆盖或复用旧结果。退出码0只表示所选门通过，
1表示完整有效矩阵未达所选门，2表示证据/输入/运行器无效。`summary.json`始终分别列出两门结果。

运行前后核对候选文件、源与工具，允许未提交候选，避免“提交前不能测自己”的循环。直接调用
`tests/run_projects_gate.py --runner …`时须提供该候选的真实构建产物；工具hash只标识所用二进制，
不声称证明它由某份源码构建。标准make目标先构建避免误用陈旧产物。hash/run-id用于一致性审计，
不是对同权限恶意篡改的安全保证。

未知/重复/缺失ID、错误模式/旧run-id、半矩阵、缺source/golden、错CP版本、CP失败、无诊断内部编译
错误、运行器失败、信号/超时、截流、任何项目stdout不一致、写盘失败都不能返回绿。编译的正常
源码诊断仍记unsupported；正常Python运行异常仍记failed且不增加分子，受保护/历史阻断按ID判定。
`make projects`仍是进度报告，不是这两个门；其--only定向输出不得拿来宣称默认准入。

通用 CI 在 `make test` 中执行离线门禁测试。实验分支的
[Frozen Python projects JIT](../.github/workflows/frozen-projects-jit.yml)
单独准备锁定原始源码、核验工作树未改合同后运行完整 20 项，日志同时报告保留与晋升结果。
不把默认 JIT 结果混入桥接、NativeAOT 或完整上游兼容性。

### 2026-12-12：默认原生 JIT 复测

[Ubuntu x64 / f58bb08](https://github.com/laull9/RyuPy/actions/runs/48997200783)
使用原 20 项锁定源码、CPython 3.12.13、.NET 10.0.403 和 Rust 1.99.1。
20 个 CPython 对照全部通过；RyuPy 为 **13 native / 6 unsupported / 1 failed**。
11 项保留和默认晋升门均过，额外通过 `sortedcontainers`、`pyfiglet`。
距离 16/20 还差 3 个通过；不计入其他 NativeAOT 项目成果。

未通过的原始首个阻断：six 的 `__import__`，python-dateutil 的 `globals`，
pyparsing / networkx 的星号导入，attrs / click 的 Enum 成员形态；
markdown 编译后在 `find_spec()` 拒绝没有来源元数据的模块注册。
之前 [431ef81 的首跑](https://github.com/laull9/RyuPy/actions/runs/48996616498)
将原流放进原子发布根，触发目录保护；它是无效复测，不是 0/20 兼容结果。

后续审核的受限 catalog 直调与分发元数据快照候选在本机同次 CPython 3.12.13
复测完整 20 项，结果为 **14 native / 6 unsupported**，保护项目无回退。
Markdown 3.5.2 的原入口和原扩展元数据均保留，与 CPython 的 stdout 77 字节、空
stderr 完全一致；仅认证源码直调及明确的字面组生效，局部或模块重绑不生成提示，
不是对任意动态模块、普通包的自动搜寻。独立 CI 复测仍使用相同固定合同。

### 原生 NativeAOT 单文件矩阵（Linux x64，独立观察）

[Frozen Python projects NativeAOT onefile](../.github/workflows/frozen-projects-onefile.yml)
固定相同的 20 个入口、发行归档、依赖和 CPython，但使用发布 CLI 的显式
`--native build --onefile`，不是默认 JIT 或自动 CPython provider 的结果。
每个项目单独构建：校验本轮原生 ELF 及发布布局，仅复制公开可执行文件，
移到中文和空格路径后删除原构建目录及其项目源码副本。使用独立 cwd、
HOME、临时目录和空 PATH 运行，仍依赖正常的 Linux 系统动态库。
仅在退出码和原始输出满足同轮 CPython 合同时记通过；保留每项编译、运行原流。
源码诊断、工具链失败、运行错误和原流不符分别记录；完整报告不等于 20 项通过。
此门不发布文件，不改 JIT 保护合同，也不代表整体项目或跨平台兼容率。

首轮 [Linux x64 / 849d736](https://github.com/laull9/RyuPy/actions/runs/49012283255/job/150754183898)：
原入口的 CPython 对照 20/20；11 项单文件经搬迁后通过原流对照、7 项源码诊断不支持、
`pyfiglet` 运行时缺字体子包、`networkx` 触发自动位置 256 项旧上限。因最后一项被
归为构建失败，完整报告的 `valid` 是 false；独立的 11 个正例已实际运行并保留证据，
不将该行写成全矩阵有效或接受新基线。另有 14/20 默认 JIT，不能等同于原生单文件通过数。

[1bfa2fe / Linux x64](https://github.com/laull9/RyuPy/actions/runs/49016777386)
原生单文件矩阵有效：20 个 CPython 对照全部通过，原生 **13/20**（6 项明确不支持、
1 项运行错误）。新增 `toml` 未改入口，搬迁并删除原构建和源目录后与 CPython
的 34 字节 stdout 一致，双方 stderr 为空。独立 inline TOML、512 次动态基类
对照及真实 282 个自动模块位置的单文件也通过；513 项仍拒绝。该提交的畸形
TOML 异常有单独限制，不属于这 13 项的验收结果。

[7b90091 / Linux x64](https://github.com/laull9/RyuPy/actions/runs/49020632107)
原生单文件矩阵有效：原生 **14/20**，20 个 CPython 对照全过，其余 6 项明确不支持。
新增 pyfiglet 原版入口没有额外参数：默认资源策略冻结分发清单列出的字体，
移走单文件并删除构建目录和项目临时源码后，输出 11 字节与 CPython 完全一致，
两边 stderr 为空。此结果不增加默认 JIT 计数，也不表示其他平台自动资源可用。
