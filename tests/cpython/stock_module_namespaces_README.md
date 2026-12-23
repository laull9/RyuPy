# 通用权威模块命名空间

该显式实验profile将本次本地源码图编译为CIL，模块存储统一采用provider实际字典。选择依据是整个源码图和能力字段，生产实现不识别第三方库名、模块名或业务符号。旧显式Instance、默认原生和薄函数路径保留原资格。

```bash
# 先由总控统一冻结Runtime/provider和CLI
python3.12 -B tests/cpython/stock_module_namespaces.py \
  --cli target/debug/ryupy --python /absolute/cpython3.12 --mode all
```

公开选择参数为 `--cpython-provider auto --experimental-stock-module-namespaces`。Runner 的 `--case` 可分别选择下述任一case；`--mode jit` / `standalone` 指定形态，默认两种。

每个产品先用固定CPython即时运行同一套手写多模块输入，再调用真实CLI。读取实际 `cpython-provider.json` 中 `dependency_collection.module_namespaces`，要求源码全部已编译、使用InstanceGlobals/provider_namespace，入口及本地模块没有业务源码委派。随后删除源码、venv和构建树，仅搬迁公开产品，在空PATH和失效Python环境下执行，严格比较退出码/stdout/stderr，并审计实际原生路径与Host关闭计数。日志保存在仓库外 `~/.cache/ryupy/validation/stock-module-namespaces`；临时产品自动清理。

`eager` 验证list/set/dict推导式的词法目标、最左iterable、过滤器、嵌套for、字典key/value顺序、错误身份，以及在模块 `__builtins__` 重绑/删除后继续使用当前frame的builtins快照。普通def仍按定义点捕获；另一个模块原地修改真实D，已保存函数和后续推导式必须读到新值。

`annotations` 验证SETUP_ANNOTATIONS、精确dict类型、右值→目标→注解→当前mapping写入的顺序、注解失败前的已提交绑定、本地注解不执行、属性/下标/括号名称，以及注解回调重绑 `__annotations__` 的晚读取。另一个模块读取这些结果；延迟注解沿既有规范字符串化合同单列验证。输入直接读写 `builtins.__import__` 并恢复原值：临时替换它与 `builtins.object` 后，无显式基类仍使用规范object，内部类桥不会触发业务导入钩子。

`harbor_pair` / `frost_pair` 使用不同名称及数据布局，覆盖真实module/sys.modules/D身份、保存的函数/闭包、外部重绑、builtin回退和动态异常目标。

`generators` 保留真实惰性genexpr与GeneratorFrame，覆盖yield/send/throw/close、finally、
yield-from的完整返回值与再次耗尽、定义点捕获builtins、外部重绑globals，以及源码中
同名callee的求值次数和结果跨暂停的对象身份。双版JIT/NativeAOT四产品通过，
3.12日志`20261117T115007.910822Z.json`，3.13日志`20261117T115742.698468Z.json`。
真实产品曾发现tp_iternext的布尔迭代接口吞掉终值，修复后原输入完整保留；
MIR另有真实恢复体与三个修改来源/槽位的拒绝测试。

`sunrise_context` / `quartz_context` 专门验收函数定义点的CAPI globals/builtins。输入包含定义前后字典替换/删除、字面量dict的既有桥接投影、嵌套定义、不同捕获的重入、异常同对象，以及显式Python函数A→CIL函数B→原生调用后恢复A现场。函数内部检查真实D中缺少 `__builtins__`，约束临时写回业务字典的实现。原始差分输入完整保留为 `sunrise_context/inherited_frame.py`。双版JIT/NativeAOT八产品通过，日志为 `20261117T121951.009514Z.json` 与 `20261117T122126.203157Z.json`。`quartz_context` 另用原版CPython的type/dict验证canonical、foreign和literal三类捕获的f_builtins精确dict类型；auto的Synchronized投影四产品通过，日志为 `20261117T122218.500702Z.json` 与 `20261117T122351.389323Z.json`。

尚未实现的NamedExpr保留完整输入 `tests/cases/stock_module_namespaces/pending/eager_walrus.py`，继续精确E0100。类体handler、PEP695、dataclass及既有类体推导式边界持续由相应预检/降级诊断保护。完整函数locals、逐语句原生frame行号等字段继续按独立frame合同推进。

`courier_hooks` / `marsh_hooks` 使用独立命名及平面/嵌套package布局，验证每条IMPORT_NAME
活读当前捕获builtins中的实际hook：模块传D/D，当前未物化locals的普通函数传D/None；
name/fromlist/level保原语法，返回值可以是任意对象。一次整批fromlist调用后按源码顺序
IMPORT_FROM并立即绑定，后项失败保留前缀；属性缺失才读同一sys.modules缓存，缓存None
与缺项分开，getter其它异常保身份。输入覆盖hook替换、删除/None、dotted-as遍历、相对
层级、错误name/path与副作用轨迹。双版JIT/NativeAOT八产品通过。class import的prepared
namespace、fromlist常量元组身份共享与3.13 shadowing错误提示细节仍按有限合同单列。

`inlet_handlers` / `quarry_handlers` 验证生成器源码动态handler：throw对象身份、暂停后
Name/tuple/属性目标重绑、as局部删除、getter异常越过同级、嵌套handler中的当前异常，
以及for/with的continue和close清理。双版JIT/NativeAOT八产品通过；MIR独立核验实际
物理catch→区间首次匹配→handler PC→Retry槽保存→恢复分派与异常槽读取/清除，含20组
破坏输入。旧Instance的生成器handler资格保持原诊断。详细决定见ADR-0237。

`synchronized_maps` 通过真实 `types.SimpleNamespace`、`operator` 与 `json` 跨域共享
字典，不引入业务委派。覆盖大字典不变边界、双向覆盖与删除重插、小字典中原键身份及
子容器别名，并保留缺键异常前已经写入的数据。降复杂度设计见
[ADR-0243](../../docs/adr/0243-linear-synchronized-dictionary-deltas.md)。

`deferred_callbacks` 使用真实 `json` 和 `operator` 驱动未读槽、异常、返回别名、
闭包存活及关键字/变长回退；固定 3.12.13／3.13.3 的 JIT 和目录 AOT 搬迁通过。
完整 Qt 构造回归和借用边界见 [ADR-0244](../../docs/adr/0244-deferred-provider-callback-arguments.md)。

`asyncio_tasks` 是显式候选：先 `cargo build -p ryupy-cli --features native-coroutines`，
然后用本驱动 `--case asyncio_tasks` 单独运行。两版的 JIT 与目录 AOT 都使用真实原版
`asyncio.Task` 与 Future；另外加 `--mode onefile` 验收单文件发布。
搬迁、取消、定义点状态和精确反射的边界见
[ADR-0245](../../docs/adr/0245-stock-cil-coroutine-task-bridge.md)。

## 可选静态导入门与运行时归属表（待三形态验收）

`--require-cil-import-plan` 只给 `--experimental-stock-module-namespaces` 和自动
provider 增加准入检查和运行时导入限制，不改变默认构建。旧 `build/run` 子命令需
显式加 `--cpython-provider auto`。从实际解析的入口和 `-I` 源码出发，静态导入目标
必须在同次 CIL 链接中，或同时具备目标发行的标准库库存、同版本隔离解释器的
`sys.builtin_module_names` 和 `BuiltinImporter` 身份。基础发行仍随包，禁止委派入口、
本地包或安装包；不收集 wheel，未证明的扩展、可选导入、命名空间包和星号导入保守拒绝。
源码需按普通包布局显式供给，使用完整 ASCII 模块名；这不是 wheel 自动转 CIL。
有静态内建证明仍不足以授权；当前仅支持具备运行时对象身份核验的 `sys` 和 `builtins`。

`cpython-provider.json` 的 `dependency_collection.cil_import_plan` 只记录链接和静态导入，
不是函数执行证据。拒绝直接可见的动态入口及部分字面属性；未证明别名、计算属性、反射、
原生扩展间接求值、启动/关闭胶水或回调。`runtime_complete` 固定为 false，
该门不能单独作为全 CIL 晋升条件，也不是安全沙箱。

`--case cil_import_plan --mode all` 和 `--case cil_import_plan --mode onefile` 分别运行
JIT/目录 AOT 与单文件 AOT；同一份外部包源码以 CPython 即时结果为准，移除源树、虚拟环境
和构建目录后再启动，并检查三份源码身份及内建 `sys`。

已链接的两组精确模块名独立生成运行配置 `ryupy-cpython.json`（顶层 schema 2、内层
`cil_import_policy` schema 1），不从可变诊断报告恢复权限；未启用时仍为 schema 1 且不含策略。
旧桥不认识 schema 2，不能静默忽略。完整父包不为任意子模块授权，旧 `modules` 库存也不扩权。
对 JIT 与目录 AOT 的一次性搬迁副本分别移除 `sys` 或 `ledger.rollup`，要求冷启动明确拒绝。
固定 3.12.13 时另外检查逐帧采集状态；不以路径授予权限，也不因未观察到样本源码帧就推断
完整执行覆盖。生效路径与盲区见[运行时导入校验说明](cil_import_policy/README.md)。

固定 3.12.13 的单独样本可加 `--evidence-dir DIR`，每种通过的形态输出 JSON 与
SHA-256，含源码/产品指纹、逐阶段 origin 计数、声明与登记、正反例退出状态。
单文件未改写嵌入配置，反例字段为 null。原始路径、逐帧记录和产物不随 CI 摘要上传。

固定门 CI 另开 `--audit-row-summary`：`audit_row_summary` 保留阶段、观测来源、脱敏文件名、
限定名、首行及次数。顶层 `host_sha256` 为原始宿主报告摘要。公开显示词表之外的文本记作
`unknown`，不混并明细行。未知标签次数为零也不意味着身份已核验；文件名、限定名及首行
都不是授权，普通 Python 帧的代码来源仍待验证。三阶段之和只覆盖已观测部分，盲区不变。

### 编译源码正文与执行归属是两件事

`--omit-compiled-sources` 必须显式搭配 `--require-cil-import-plan`。不带此选项时，
已编译模块仍按既有合同在 `python/ryupy_compiled/` 复制源码，供位置与反射兼容使用；
这不是把源码加入解释器搜索域。开启后仍保留登记名、虚拟位置和 traceback 的文件坐标，
但 **不保证** `__file__` 指向存在的文件、源码行显示、`inspect.getsource` 或 loader
`get_source` 可读。依赖读取自身源码的应用应保留默认载荷。该选项也不删除解释器标准库、
授权数据、编译常量或调试信息，不是源码保护或通用运行沙箱。

固定 `cil_import_plan` 的 JIT、目录 AOT 和 OneFile 分别验证默认与无正文载荷。
先比对部署清单、接口表、真实文件与构建输入，再移除输入和虚拟环境，迁移后与同版 CPython
差分。JIT 与目录 AOT 另起进程，把三份源码位置都换成写标记并抛错的诱饵，确认输出、
生命周期和导入边界不变。OneFile 校验的是封装前私有载荷与迁移后独立运行，不篡改封装体。
即便诱饵未执行，PEP 523 覆盖盲区、直接动态执行、缓存绕过和原生回调也不能据此宣称完整验证。
