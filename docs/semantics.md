# 语言子集与语义规范

## 2026-12-23 已合入的原生语义边界

PR #4 已将 12 月产品线收束到 `main`（`f6a7c36a`）。以下描述已合入的行为，旧章节的日期与验收范围不变：

- 模块 `import`、普通类的公开名称允许按执行顺序重新绑定；条件导入保留分支顺序，不把未执行的定义当成已发布对象。
- `range` 作为值的真值、长度及迭代边界已补齐；被遮蔽的 `range` 不走内建计数循环；静态计数循环在运行期拒绝零步长，并正确结束 i64 端点附近的最后一次迭代。任意大整数计数循环不由此项宣称完整支持。
- `itertools.cycle` 惰性缓存并回放，返回规范原生迭代器类型；`iter(callable, sentinel)` 保留回调及哨兵比较行为，单参数公开 `iter` 返回用户迭代器对象本身。推导式最左 iterable 的内部 GET_ITER 与公开 `iter` 分开，避免破坏内部推进。
- `zip` 在推进下一输入前捕获当前值，保留共享游标顺序及真实 `next` 异常；`enumerate` 捕获推进时的值与终止异常；`islice` 保留输入异常并只关闭本切片，不再多读借用游标。此处不表示覆盖所有迭代器参数、反射和长尾协议。
- 默认纯原生路径仍不支持 `globals()`；已有 `--instance-module` 与 `--instance-direct-globals` 对普通模块的显式字典合同，经 [JIT 与删除输入搬迁 OneFile](https://github.com/laull9/RyuPy/actions/runs/51235957034) 验证，未覆盖默认入口、包或任意反射场景。

具体测试与已知缺口见 [TODO](../TODO.md) 和 [兼容性清单](compatibility.md)。固定项目成绩仍以对应提交的实际整入口验收为准，不能由单个 API 通过推断整包通过。

> **C2 默认值元数据首切（2026-11-16）**：`__defaults__` / `__kwdefaults__` 的真实容器、
> 更新与绑定范围见[函数默认值合同](cil-function-defaults.md)及
> [ADR-0212](adr/0212-live-function-defaults.md)。跨模块原无默认值 typed 函数的新增异型
> 默认值缺口保留 pending，原生 `inspect.signature` 与完整 code/frame 仍待后续切片。

> **全 CIL 语义迁移规划（2026-11-16）**：协程、动态对象和反射后续由 CIL/Runtime 承接，
> libpython 仅保留底层能力。详见[分阶段合同](cil-execution-roadmap.md)。新语义尚未实施；
> 已有支持项、pending 和偏差保持现状，逐 API 同次 CPython 验收后再更新本规范。

> **2026-11-16 胶水例外**：[ADR-0223](adr/0223-stock-libpython-bounded-glue.md) 允许原版
> libpython 的必要启动、导入、编码与清理胶水。应用与第三方业务体的 CIL 迁移继续推进，
> 胶水清单、兼容委派和 CIL 覆盖分别记录；现有 Python 语义与差分验收要求保持有效。

> **CPython provider试点（2026-11-13）**：固定3.12.13/PBS20260623，显式provider在macOS arm64
> 已通过21项CP/JIT与NativeAOT/搬迁、原联合应用和六项C#生命周期模式。API与冻结快照范围见
> [验收驱动](../tests/cpython/README.md)。真实错版本ABI、handled异常双向状态、混合栈无陈旧帧均通过；
> 上述完整对象桥矩阵的其他平台及HTTPS待验。新增standalone平台与干净目标结果见
> [平台实测](cpython-platform-support.md#52-平台实测状态)。普通文件入口默认自动环境，旧显式声明入口保留。

> 本文定义 RyuPy **当前支持**的 Python 子集，以及它与 Python 语义的对应方式。
> 常用行为以固定版本 CPython 为准，按项目与 API 验收。已接受偏差明确登记，不支持能力明确报错；运行时才能确定的非法操作抛 Python 语义异常。未记录的差异按缺陷处理。
>
> 80% 目标、项目清单与偏差见 [compatibility.md](compatibility.md)，标准库移植见 [stdlib.md](stdlib.md)。计划状态不能当成已实现。

2026-11-14 交付入口：`ryupy main.py` 默认 onefile 和自动 CPython 环境，`--native` 选择纯 RyuPy。
应用本地模块编译为 CIL，第三方包与标准库由明确的 provider 计划承载；全应用解释回退未接入。
版本探测、依赖收集、发布形态属于 driver 合同，语法及对象行为仍按本文逐项验收。
见 [ADR-0190](adr/0190-project-cli.md) 和 [版本验收](../tests/cpython/version_README.md)。

状态图例：✅ 已实现 · 🚧 进行中 · 📋 计划中（括号内为里程碑） · ❌ Phase 1 不支持（编译期报错）

## 1. Phase 1 语法支持表

| 构造 | 状态 | 降级方式 |
| --- | --- | --- |
| 整数 / 浮点 / 布尔 / 字符串 / `None` 字面量 | ✅ M1.0 / M1.4 | `Literal` |
| `print(a, b, ...)` | ✅ M1.0 | 按类型逐个 `Write*` + `WriteSep` + `WriteNewline` |
| 带完整类型标注的 `def` | ✅ M1.1 | CIL 静态方法 |
| 不写标注的 `def` | ✅ M2.1 | 整函数降级为动态路径（参数 / 返回 / 局部都是 `object`） |
| 标注与实参不符的调用 | ✅ M2.1 | 被调函数降级，运行期按 Python 语义；不再报 `E0203` |
| 异构赋值（`x = 1; x = "a"`） | ✅ M2.1 | 整函数降级为动态路径 |
| 多返回类型（同一函数返回 int / str） | ✅ M2.1 | 返回类型降级为动态 |
| 局部变量（不带标注 / `x: int = …`） | ✅ M1.1 | CIL local，类型由推导决定 |
| `x += 1` 等增量赋值 | ✅ M1.1 | 去糖为 `x = x + 1` |
| 函数调用（含前向引用、递归） | ✅ M1.1 | `call` |
| 位置 / 关键字实参、`*args`、`**kwargs`、`/` 后仅位置、`*` 后仅关键字 | ✅ M2.1 | 静态直调按参数顺序生成；无法静态绑定时走 `PyOps.CallValue` + `PyBinder`（运行时抛 `TypeError`） |
| 参数默认值（定义时求值、可变默认值共享） | ✅ M2.1 | 在定义位置的外层作用域求值；顶层使用模块数组，嵌套 def / lambda 使用各自函数实例的默认值数组 |
| 一等函数（函数对象、作为实参 / 返回值、经变量调用） | ✅ M2.1 | 每个函数生成统一 thunk；顶层使用模块函数对象，嵌套函数在定义位置创建对象；`CallValue` 分派 |
| 算术 / 位运算 / 比较 / `not` | ✅ M1.2 | 见第 3 节 |
| `and` / `or`（短路） | ✅ M1.2 | 基本块分支 |
| `if` / `elif` / `else`、条件表达式 | ✅ M1.2 | 基本块分支 |
| `while`、`break`、`continue` | ✅ M1.2 | 基本块 + 循环目标栈 |
| `while … else` / `for … else` | ✅ M2.4 | 条件变假 / 迭代耗尽进入 else 块；`break` 直接跳到出口跳过 else |
| `for x in range(...)` | ✅ M1.3 | 原生计数循环，不产生迭代器 |
| 通用 `for`（容器 / `iter` / `enumerate` / `zip` / `reversed` / `range` 值）、元组循环目标 | ✅ M2.4 | `IPyIterator` 迭代协议；元组目标先写隐藏局部再解包 |
| `int(x)` / `float(x)` / `abs(x)` | ✅ M1.4 | `Cast` / 运行时函数 |
| `str + str` | ✅ M1.4 | `Builtins.StrConcat` |
| `from dataclasses import dataclass` + `@dataclass` | ✅ M1.5 / M3.6 | 当前默认 PyClass/PyInstance，生成字段方法与守卫构造 |
| `@dataclass(frozen=True)` | ✅ M1.5 / M3.6 | 引用身份不变，外部写入/删除抛 FrozenInstanceError |
| 链式比较 `a < b < c` | ✅ M1.2 | 中间项无副作用时展开，否则 ❌ |
| `import x` / `import x as y` / `from x import y` / 别名 | ✅ M2.7 | 编译期构建模块图，运行时走 `PyModules` 导入缓存 |
| 普通包 `__init__.py` 与包内相对导入 | ✅ M2.7 | 相对导入在 HIR 换算成绝对模块名 |
| 模块级变量、函数读写模块变量、`global` | ✅ M2.7 | 默认模块仍是静态槽位；显式B2实例模式的有限函数/类/闭包/生成器共享真实字典，范围见[合同](module-owners.md)，未选模式仍用静态槽 |
| `__name__` / `__package__` / `__file__`、`__main__` 入口 | ✅ M2.7 | 模块入口开头写入；入口模块名为 `__main__` |
| `from x import *` | 部分 | 仅同图 Legacy 普通源码叶子或纯导入包、模块体直属语句。见 §5 |
| 函数体内 `import` | ❌ | 明确报 `E0100`，当前只支持模块顶层导入 |
| `nonlocal` | ✅ M3.0 | 名字解析到最近外层函数的共享 cell；非法声明报 `E0103` |
| 列表 / 字典 / 元组 / 集合 / frozenset / bytes / bytearray / slice | ✅ M2.3 | 容器表达式统一降级为 `Dynamic`，由运行时 `PyList` / `PyDict` / `PySet` / `PyFrozenSet` / `PyBytes` / `PyByteArray` / `PySlice` 承载 |
| `x[i]` / `x[i:j:k]` / `del x[i]` / `x[i] = v` | ✅ M2.3 | `RuntimeFn::GetItem` / `SetItem` / `DelItem`；切片对象 `PySlice`，负值索引与越界按 Python 规则处理 |
| `a in b` / `a not in b`、`a is b` / `a is not b` | ✅ M2.3 | `RuntimeFn::Contains` / `IsSame` |
| 递归序列解包赋值（含 `a, *b, c = x`）、`for x in 容器` | ✅ M2.3；一般非星号 iterator 有限修复通过 | 受控直接 tuple/list 字面量保 `UnpackCheck` 长度校验；一般非星号源新增 `UnpackSequence` 有界迭代准备。一般星号有限修复使用 UnpackEx 双iter/hint准备（ADR0068，专项及完整门禁通过），直接无展开字面量保旧结构；嵌套目标逐层准备值并按序写入，深层失败保留已有写入。for 的迭代源沿用 `IterStart` / `IterNextOk` / `IterValue` |
| 模块顶层 `del name`、函数显式 `global` 删除 | ✅ 有限 | 默认 typed 绑定位/动态哨兵、显式实例真实字典删键；删除不查 builtin，读取才回退。默认元数据/自定义 builtins 等边界见[合同](module-deletion.md)；局部/cell/class namespace 不由此行扩域 |
| 嵌套 `def`、闭包、lambda | ✅ M3.0 | 定义位置创建 `PyFunction`；按 free 列表捕获共享 cell，保持 late binding 与函数逃逸 |
| list / dict / set 推导式（多层 for / if、解包、闭包） | ✅ M3.1 | 独立隐式函数作用域；最左 iterable 在外层取得迭代器 |
| 普通生成器 | 部分 | 语句 / 表达式 yield、send、if/for/while、return value、共享 cell、next/迭代/耗尽；完整协议待后续 |
| 生成器表达式 | ✅ | 最左 iterable 立即取迭代器，元素 / 过滤 / 内层 iterable 惰性；协议限制同普通生成器 |
| 函数/类装饰器 | ✅ Phase 3 M3.3 | M3.3 定义位置求值/逆序应用、公开替换绑定；见 ADR-0027 |
| `async` / `await`、完整 asyncio、模式匹配 | ❌ | 暂缓，按项目阻塞评估 |
| `raise exc` / `raise exc from cause` / 裸 `raise` | ✅ M2.2 | `Terminator::Raise` + `PyErrors.PrepareRaise` / `WithCause`；裸 `raise` 取运行时「当前异常」 |
| `assert cond[, msg]` | ✅ M2.2 | 去糖为 `if not cond: raise AssertionError(msg)` |
| `try` / `except` / `except (A, B)` / `else` / `finally` / `except … as e` | ✅ M2.2 | CIL 类型化 catch + `finally` 状态机；详见 §4.1 |
| `str(x)` / `type(x)` / 动态属性读取 | ✅ M2.2 | `PyRepr.StrValue` / `PyObject.TypeOf` / `PyObject.GetAttr`（当前覆盖异常与类型对象） |
| f-string（字面量、`!r` / `!s` / `!a`、格式说明符） | ✅ M2.4 | `PyOps.FormatValue`；动态规格按主体、规格、转换、格式化顺序执行 |
| 字符串方法 `split` / `join` / `strip` / `replace` / `find` 等 | ✅ M2.4 | `PyOps.CallMethod`；返回值下标按码点计算 |
| 内建 `len` / `range` / `enumerate` / `zip` / `reversed` / `sum` / `min` / `max` / `any` / `all` / `round` / `sorted` / `isinstance` / `id` / `getattr` / `hasattr` | ✅ M2.4 | `PyOps.CallBuiltin`；`sorted` / `list.sort` 支持 `key` 与 `reverse`，排序稳定 |
| 内建 `ord` / `chr` 直接调用 | ✅ Phase 3 项目驱动 | Unicode码点/单字节、chr整数与`__index__`，范围和参数错误；一等内建函数值已接共享身份与动态调用（M3.3） |
| `print` 的 `sep` / `end` | ✅ M2.4 | 静态路径直接写分隔符与结尾；`file` / `flush` 依赖 M3.4 |
| 普通 class、单继承、方法、绑定方法、`property` / `staticmethod` / `classmethod` | ✅ M2.5 / M2.6 | 运行时 `PyClass` / `PyInstance`；类体在 `class` 语句位置顺序执行 |
| 用户自定义异常（`class E(ValueError)`） | ✅ M2.6 | codegen 生成 CLR 主继承树；io.UnsupportedOperation 的额外父边由 MIR 原位展开 |
| `__repr__` / `__str__` / `__eq__` / `__hash__` / `__bool__` / `__len__` / `__iter__` / `__next__` / `__getitem__` 与常用运算槽 | ✅ M2.5 | `PyObject.TryMethod` 统一分派；未支持的魔术方法不伪造结果 |
| `with` / 多上下文 / `as` / 异常抑制 | ✅ M2.8 | 去糖为 `try` / `except BaseException` / `finally`；`__enter__` / `__exit__` 走普通属性与调用协议 |
| 常用标准库 | 🚧 M3.4–M3.6 | 按独立 API 表开放；不是整个模块兼容 |
| 普通多重继承 | ⚠️ 候选 | Legacy JIT 冷 C3/发布合同已有本地差分，完整保护待；Instance/AOT及特殊布局仍拒，见 ADR0161 |
| 元类、任意描述符、动态代码与 import hook | ❌ | 暂缓，明确拒绝 |
| 继承内建容器（`class X(dict)`） | ❌ | 仍明确拒绝；`class X(object)` 使用普通类路径 |
| 单继承字符串（`class S(str)`） | ⚠️ 有限 | 真实载体/身份、默认值协议与现有常用方法；守卫与未支持域见下文 |
| `async with` | ❌ | 明确报 `E0100`，不退化成同步上下文 |

### bytearray 切片赋值有限候选

仅接精确 bytes/bytearray、现有连续 B/c memoryview、精确 list/tuple/range 整数序列右值。
slice 按 step/start/stop 转换；不同 bytearray 一轮，其余源在两轮之间转换/快照，第二轮
完成后按当前目标长度调整。空右值删除扩展选中项，非空扩展错长先 ValueError。
活动导出允许同长写，真实 resize 才 BufferError，所有别名仍见同一目标对象。
通用 iterable、原生子类、其它 view 布局、复杂 index descriptor 与警告型 index 返回
不计支持，明确 NI；单元素/其它容器旧索引边界不改变。首次24项专项、三unique应用
（首2/3后基础窄迁单独1/1）和正常完整门禁1771C#/228CP/202e2e+30原ignored通过；
算法/成本及首失败来源见 [ADR0098](adr/0098-bytearray-slice-assignment.md)。

## 2. 类型映射

| Python | Phase 1 `Ty` | MIR | CIL |
| --- | --- | --- | --- |
| `int` | `Int` | `I64` | `int64` |
| `float` | `Float` | `F64` | `float64` |
| `bool` | `Bool` | `Bool` | `bool` |
| 已证明的精确字符串（例如字面量） | `Str` | `Str` | `string` |
| `str` 注解的未知值 | `OpaqueStr` | `Dynamic` | `object`（保原对象身份） |
| `None` | `None` | `Unit` | `void` |
| `@dataclass` | `Class` | `Dynamic`（默认） | PyInstance 引用 |
| `@dataclass(frozen=True)` | `Class` | `Dynamic`（默认） | PyInstance 引用（ADR-0009：保留身份） |
| 无法静态定型 | `Dynamic` ✅ M2.1 | `Dynamic` | `object`（装箱 CLR 值） |

### 2.1 静态特化与动态降级（M2.1）

函数按**整体**选择执行路径，不混用：

| 情况 | 路径 |
| --- | --- |
| 标注齐全 + 所有调用点实参一致 + 体内可静态定型 | 静态（Phase 1 的 i64/f64 直算） |
| 缺任一标注、异构赋值、多返回类型、调用点实参不符、超出 i64 的字面量 | 动态（装箱 `object` + `PyOps`） |

降级是**单调**的：一旦无法证明就永久降级，用不动点迭代保证收敛。动态路径的运行时内核见
[ADR-0010](adr/0010-dynamic-value-representation.md)：`PyOps`（算术 / 比较 / 真值）、
`PyInt`（long → BigInteger 升级）、`PyRepr` / `PyNone`、`PyBaseException` 家族、`PyCast`
（流入静态槽位时的拆箱）。

标注只是优化线索：实参类型不符不再产生编译错误，而是让被调函数降级并最终在运行时抛 Python
`TypeError`。`str + int`、`"a" < 1` 等静态可见的错误也不再拒绝编译，交给 `PyOps` 给出与
CPython 一致的消息。

`str` 注解不是实际字符串类型证明。C0 阶段以 `OpaqueStr` 保存任意传入对象，参数、返回、
模块槽和字段不强制转为 CLR string。只复制或返回该值的静态函数仍可保留无关数值循环和
精确字符串局部；比较、真值、属性、调用等未证明安全的消费沿原整函数动态回退，包括结果
为 bool 的表达式。literal-only 的注解返回也使用 object，可能使调用者丢失精确事实；尚无
性能测量。此阶段不实现字符串子类布局，详见 [ADR-0062](adr/0062-opaque-str-annotations.md)。

### 字符串前后缀窗口（候选）

`str.startswith/endswith` 接受单个文本或tuple候选及可选start/end，None使用默认，
类型级 `__index__` 按start→end各一次；先固定原实参引用再进入回调，tuple按序短路。
窗口按码点而非UTF-16下标，超尾start不能夹成有效空窗，匹配不能切开正常代理对。
直接、保存、根描述符保各自绑定错误优先级；bytes既有实现未变。

真实字符串子类所有方法改为实参前捕获属性，getter失败阻止实参求值，返回非callable仍先
求完实参；用户异常不在新入口广catch。普通实例/精确文本保持原派发，但每次资格判定增加
类型检查；子类方法失去原PIC热命中并可能新建实参数组。单参不扫描全串，有界正码点位置
仍可能线性扫描，不加缓存，不宣性能收益。警告型index返回、复杂descriptor及D009保边界。

当前新增23运行时与34旧回归通过，四应用与一结构通过（首次3/5保留），正常完整门禁1630C#/228CP/202e2e+30原ignored通过。首失败是原生异常cause属性
赋值旧债，并非cause读取缺失；详情与后续验收见[ADR-0089](adr/0089-text-affix-window.md)。

### 字符串 partition/rpartition 的有限合同（ADR0108）

只接受一个位置sep，真实str/str子类可用，无隐式转换；空sep报ValueError。根入口self错误
优先，随后keyword、arity、sep类型、空sep。结果为三项tuple，命中中项保原sep身份，
未命中partition首项/rpartition末项保原receiver身份，含真实子类；切出的两侧为exact str。
首/末ordinal搜索拒绝正常代理对内部的端点，失败候选后继续搜索并保重叠；动态孤立代理
可作为输入，独立high+low拼接的来源区分仍属D009，不把UTF16守卫称为表示修复。

候选12项C#、三主CP/JIT与独立30观察通过；继承类对象的实参前属性捕获首项已证失败，
完整CP源单列pending，后续super等项未执行。候选002正常门禁2045C#/240CP/208e2e通过，
36ignored=原33+三新边界；3060性能样本保留，旧rfind根/find预备等回退风险未排除，见
[ADR0108](adr/0108-string-partition.md)。本API通过不意味着docopt原入口通过。

### 字符串子类：有限布局与公共协议

精确字符串仍为 CLR `string`；单继承 `str` 及其用户后代使用带不可变文本载体的真实实例，
保类身份和普通实例属性，不把子类对象悄悄展平成静态字符串。类体与校验、装饰器完成后才
发布候选类的公开绑定；类体或装饰器失败保留旧绑定。实际布局依据基类对象，不依据名称。

- 支持 `S()`、`S(object)`、`object=`、显式 `str.__new__(S, object)` 与有限 `__init__`；
  根 `str.__init__` 与 `object.__init__` 共享身份和参数规则。多继承/混合专用布局不开放。
- 默认长度、真值、迭代、下标、切片、包含、拼接、重复及已有 `%` 子集复用文本算法；
  长度/下标/切片/迭代按码点。默认比较和哈希兼容现精确字符串，用作 dict/set 键可互查。
- 方法范围为 `encode`、`upper/lower`、`strip/lstrip/rstrip`、`split/splitlines/join`、
  `replace`、`find/rfind/index/rindex/count`、`startswith/endswith`，沿各方法已有参数边界。
  支持普通方法覆盖、property、实例属性遮蔽、保存的绑定方法、根方法及 `super()` 调用；
  文本参数直接读取载体，不隐式调用用户 `__str__`。不代表任意自定义描述符已支持。
- `join` 和经共享文本参数转换的 `replace`、`strip`、编码选项也接受 provider 的真实
  `str` 及其子类；读取字符载荷，不调用 `__str__` 或查询 `__class__`。非字符串仍是类型错误。
- 公共 `str()`/`repr()` 保用户协议合法返回的字符串子类原对象身份；普通根文本转换产物仍为
  精确字符串。`str` 仅已证明精确值的单普通位置参数保旧快路，其余完整求值并绑定，不漏多参
  或星号。`ord` 读原文本；`int`/`float` 保各自用户转换、`__index__`、原文本解析的有限优先级，
  `int(text, base)` 不以用户 `__int__` 替代原文本解析。
- 原生 `ascii(value)` 注册真实内建，复用模板!a的一次真实repr及码点转义；ASCII-only保返回的
  原字符串子类身份，非ASCII转义为精确str，独立代理项不合并。参数绑定先于用户槽，
  用户异常/返回类型错误原样传播；不改普通repr/typed文本快路。

当前边界（不能据本节推断完整 `str` 子类兼容）：
- 创建期及后续修改明确拒自定义 `__new__`、布局/属性拦截槽、任意自定义描述符，以及覆盖
  默认 sequence、比较/hash 槽；`__reversed__/__format__/__round__/__length_hint__` 也未开放。
  `add/mul/mod/sub/truediv/floordiv/pow/and/or/xor/lshift/rshift` 的普通、反向和原地运算槽
  均受守卫限制；后九组含既有反向派发顺序债，并非声称这些运算本来都属于字符串协议。
  类 `__name__/__qualname__` 修改、类/实例 `__dict__` 与实例 `__class__` 修改仍明确拒绝。
- `encoding/errors` 解码构造尚未实现；合法解码域明确 `NotImplementedError`，不假作普通
  `str(object)`。路径、JSON 等其它 consumer 未统一接入；正则的有限文本输入支持见下。
- 排序在2026-11-17接入中央码点比较，精确字符串与str子类根slot共用规则；真实补充平面
  字符与独立代理码点保留区别，方法新建结果的剩余传播范围见ADR-0235。
  `tests/fixtures/str_subclass/unicode_order.py.pending` 与 `custom_new.py.pending` 保完整合法
  CP 期待，不计通过；不把旧排序差异改写成错误的 CP 期待。

C0 的 object 参数/返回/槽位及保守动态回退成本仍在；未知对象转换使用现完整动态 binder，
可能增加参数数组/调用开销，不宣称所有字符串快路或性能不变。本轮本地首专项为 runtime
36/36、既有 RuntimeBases 6/6、driver 4/4（1 MIR + 3 CP/JIT 源差分），含根初始化身份。
正常完整门禁本地通过（764 C#、228 CP基线、202 e2e+30原ignored），未发布；
不新增项目、NativeAOT 或性能运行，不宣称 pyfiglet 通过。详见
[ADR-0063](adr/0063-string-subclass-layout.md)。

动态属性访问、容器、异常捕获已在 M2.2–M2.5 接入，模块系统在 M2.7、`with` 在 M2.8 接入；
普通MI候选的精确域见[ADR0161](adr/0161-ordinary-mi-c3.md)；其余元类、任意描述符等暂缓能力仍明确拒绝，不静默降级成占位值。

### 公共 format：独立对象协议与有限规格（候选）

`format(value, format_spec='', /)` 走现Dynamic内建、返回object；先拒关键字，再检查1..2个位置参数，
最后检查真实str/str子类规格。用户槽收到原规格对象；类链上的`__format__`一次绑定调用，
忽略实例同名值与`__getattr__`，返回真实str子类时保原对象。函数、staticmethod/classmethod、
property返回可调用对象及普通callable槽有专用绑定；任意Python自定义descriptor明确NI。
默认object空规格调用str并保结果身份，非空先TypeError而不先str。专门原生布局不乱套object协议。

文本按当前Python码点口径作宽度/精度和fill，支持Unicode15 Nd规格数字；无变换的非空文本
规格可返回原子类对象，空规格子类调用`__str__`。str子类自定义`__format__`守卫尚未开放。
整数支持省略/d/b/o/x/X、符号/对齐/前缀/补零；bool仅真正空规格返回True/False，其余按整数。
新format十进制输出按固定默认4300位，非十进制无该限制；配置API不随切实现。
分组、c/n、整数浮点presentation等合法未实现域明确NI，非法语法/接收类型组合仍ValueError。
浮点阶段2仅空规格；随后阶段3开放显式g/G（默认6、精度0按1），支持符号/宽度/对齐/补零；f/e/%、无typeprecision、z/#/grouping等仍明确NI。
NaN/Inf/±0短结果保符号规则，非零有限值复用固定.NET10显式有效精度；CP的INT_MAX
错误边界与后端实际999999999精度限制分开，后者不限制未调用后端的特殊数/零值。

真实CLR最大字符串容量之外明确NI，与CP资源异常域不同；不设任意一百万上限，
正常可分配请求照常，容量计算覆盖整个UTF16结果。OOM不捕获重试，不偷偷截断。
精确值不查询用户类槽，规格记录为局部值类型；二幂进制按字节线性转换。
公共调用仍有动态参数数组/binder成本，不冒零分配或实测性能提升。

旧f-string继续使用既有FormatValue和string ABI，并未跟此builtin统一；它的bool/浮点/Unicode
规格与单字段子类身份仍有差异。通用重复**键、部分混合*求值顺序、显式object/str/super根format
也未因本切修复。长尾CP正期待在`tests/fixtures/format_builtin/long_tail.py.pending`，不计通过。
当前候选新C#27/27及四项CP/JIT已过；异常链保首次旧nested-caught帧债，再以模块级cause窄迁通过，正常完整门禁877C#/228CP/202e2e+30原ignored通过。
详见[ADR-0073](adr/0073-builtin-format-protocol.md)，不声称tabulate、main、AOT或性能通过。
阶段3首次49项C#（新22+原27）和1项297调用CP/JIT差分通过，正常完整门禁899C#/228CP/202e2e+30原ignored通过；见[ADR-0074](adr/0074-format-float-general.md)。

## 3. 运算规则

### 3.1 算术（`T` 为结果类型）

| 左 \ 右 | `int` | `float` | `bool` |
| --- | --- | --- | --- |
| `int` | `int`（`/` 例外 → `float`） | `float`（左侧提升） | 视 `bool` 为 `int` |
| `float` | `float`（右侧提升） | `float` | 视 `bool` 为 `int` 后提升 |

- `**`：`int ** int` 在指数为非负**字面量**时结果为 `int`；指数为变量时 Phase 1 报错要求写成 float（因为 Python 在负指数时返回 `float`，静态无法确定）。
- 位运算只接受 `int` / `bool`。
- `str` 只支持 `+`（与 `str`）、`==` / `!=`。

#### 原生动态路径的矩阵乘法

`a @ b` 不做数值提升，不内置矩阵布局。普通类函数按类型查找，忽略实例同名属性。
通常先尝试左侧 `__matmul__`，不同类型再尝试右侧 `__rmatmul__`；严格子类提供
不同的反射实现时先试右侧，且不重复尝试。`@=` 先试 `__imatmul__`，缺失或返回
`NotImplemented` 时才回退到上述规则。槽抛错直接传播，所有候选都缺失或拒绝时抛
`TypeError`。当前范围不含自定义槽描述符、外部对象桥接或 NumPy 实现。

### 3.2 比较与逻辑

- 比较运算两侧可以是 `int` / `float` 的任意组合（自动提升），结果为 `bool`。
- `if` / `while` 的条件：`bool` 直接使用；`int` / `float` 视为 `!= 0`；其它类型 Phase 1 报错。
- `a and b` / `a or b`：Python 返回**操作数本身**而非 `bool`。Phase 1 要求两侧类型相同，结果类型即该类型。

## 4. 语义陷阱清单

### 普通控制块类的有限公开绑定

Legacy 普通模块控制语句内、唯一源位置且无基/装饰/注解的独立普通根类，使用实际动态模块槽读取旧名字；类体、方法默认值以及普通类终结均成功后才写入新类。类体抛错不覆盖先前的真实绑定，未绑定时仍由普通 `LoadName` 报错；同一源位置再次执行创建新对象。内部 ClassId 仍独立登记；不更改既有类 cell 和构造终结守卫。

直接模块类、重复定义、动态基/专用类/元类、含静态类型或未证 namespace 反射的模块、实际隐式类单元或 super、instance/provider/外部布局、词法局部类及未证隐式作用域仍沿原路径。该有限修复不承诺这些旧域正确；尤其直接普通类仍可能提前可见，控制块的裸 __class__ 仍可能 NameError，现有 traceback 仍缺少真实类体 activation。二者须独立验收，而不能借公开槽伪造帧。

预编译的显式双字典 exec 仅覆盖[已登记的原生子合同](native-static-exec-slice.md)；不是任意文本执行，也不隐式用调用者的局部变量替代传入的字典。

### 原生异常备注的 CPython 3.12 字段合同

真实本机异常的 `BaseException.add_note` 复用原异常的现有实例字典。未有
`__notes__` 时才创建实际 list；已存在 list（含实际原生 list 子类）时原地追加，
不执行用户 append。字符串子类保留原对象身份。普通用户异常的类成员、实例遮蔽、
根描述符和保存方法绑定保留真实对象；异常链、traceback 与抑制标记不因追加被替换。
无效 note 先于错误 notes 存储报错。此 API 依据 CPython 3.12，3.9 没有该 API。
自定义异常属性/数据描述符协议仍不支持；不修改外部异常授权、异常字典全域、
现有直接方法捕获时序或 traceback 报告格式化。见
[固定版本对照](../tests/aot/exception_notes/README.md)。

### Linux 目录 JIT：内置候选的公开来源

普通目录 JIT 发布时，只有本次令牌和实际交付字节均已验证、已有编译代码的 catalog
候选获得部署相对位置。生成代码的 v4 外层只保存这批位置及原 v1/v2 计划，不改变
导入资格。冷注册时从当前应用程序集所在的 `internal` 初始化 `__file__`、规格和包搜索位置；
`__file__` 重绑不改规格。用户源码仍是编译时绝对路径，来源报告和诊断标识不重写。
删除或改动交付源码不会重新授权、触发解释或阻止已有 CIL 执行；文件访问看到磁盘现状。
不保证目录被并发替换后的完整性，不承诺普通用户源码随包搬迁。旧计划、绑定、无源码、
NativeAOT 与单文件未改变位置协议。

### optparse 追加与常量动作（有限）

`append` 按单值 `store` 的规则消费和转换参数，再调用实际的
`values.ensure_value(dest, []).append(value)`。仅在属性缺失或为 None 时新建列表；
已有可变默认值会跨次解析共享，已有假值不会被静默替换。转换失败时保留此前赋值和已消费的参数。
`store_const` 不消费参数，按原对象身份赋值，未给常量时为 None；显式 `--flag=value` 报错。

仅覆盖普通 `Values` 的字符串属性名。未被遮蔽的未实现类方法和特殊双下划线名称明确拒绝；
非字符串名抛 TypeError，文案按 CPython 3.12，不保证与 3.9 一致。
不扩展 `append_const`、`count`、回调、复杂 `nargs` 或自定义解析器。

### 显式原生整数单基布局（默认关闭）

`native-int-subclass` 只允许模块顶层直接、无装饰器的真实 `int` 单基；禁止动态或
provider 模块、星号导入、`int`/`type` 重绑定、子类再派生及数值槽重写。已知同名用户类
仍按普通类解析。类体允许文档、`pass`、普通无装饰方法和 `__reduce__`，不解释返回表达式。
仅接受无注解的位置/关键字形参，默认值限 None、布尔、字符串、空元组或 type(None)。
布局身份由新冷入口再验，仅在类体终结和原类守卫后公开；不扩大普通动态基类权限。

数值载荷与实例字典独立。算术与排序只在两侧均为已知数值时拆箱，反射方法保留实参身份。
字典相等键保留首键对象。数值哈希与用户返回整型子类的哈希遵从不同的溢出和 -1 哨兵规则。
`int.__index__` 与版本相关的 `operator.index` 不是同一合同；后者仍未导出。未覆盖任意继承成员、
数值扩展槽、类属性后写、自定义元类、复制及序列化。见
[独立差分](../tests/aot/int_layout/gate.py)；锁定原包仅证明剩余诊断位置，不计项目通过。

### 惰性 filter

原生 `filter(predicate, iterable)` 仅接受两个位置实参。构造时取得迭代器，
消费时逐个获取候选，对 `None` 谓词直接测试候选真值，否则测试谓词返回值。
产出的是原始候选，不是测试结果。显式 `next` 保留源或回调的 `StopIteration.value`；
其他异常不会回滚已读元素，也不永久关闭游标。这里不包含 filter 子类和序列化。

### 普通函数内的局部数据类

允许消费由普通函数直接定义、无显式基类、仅含注解字段及默认值的非冻结
`@dataclass` 叶类。每轮定义使用独立的类和字段；默认工厂在构造时执行。
词法来源取自定义前的编译器信息，不信任类体事后写入的 `__qualname__`。
实例属性仍可修改；类属性写入、删除、重复装饰、作为基类均不在本域。

同步生成器仅开放更小的子集：目标必须为当前帧的局部绑定（可由闭包捕获），
仅一个裸名装饰器，不写基类表，类体只含无默认值的简单字段注解（名字或
`...`），不接受方法、类关键字或类型参数。每次执行到定义位置才求值装饰器、
创建类并在装饰成功后发布结果。同帧重新定义更新同一个绑定，其他帧独立。
装饰器身份及结果不由其拼写推断。异步函数仍拒绝词法类。

### 原生模块根与独立构造

原生普通模块以驻留的 `type(sys)` 为类型，`types.ModuleType` 导出同一可调用对象。
不依据用户类名、CLR 类型名、公开别名或 `__dict__` 中的 `__class__` 判断模块身份。
`ModuleType(name, doc=None)` 每次创建独立、未注册的模块，不查找或执行同名源。
`name` 必须为字符串，`doc` 可为任意对象；`__dict__` 不可替换，内容可双向读写。
在本入口创建的实例上重新初始化保留字典和用户属性，成功时重置五个标准元数据键。
按 Python 3.12 规则惰性创建 `__annotations__`，不承诺 Python 3.9 此处行为一致。

仅对当前无 provider 且未进入缓存别名的独立构造模块，缺失且不以 `__` 起头的属性
可调用模块自身字典中的原生 Python 函数 `__getattr__`。只传属性名，不绑定实例，
不缓存结果。字典内已有 `None` 仍是命中；钩子本身为 `None` 时调用抛 `TypeError`。
其余钩子载体、保留缺名与缓存别名仍按既有边界拒绝，不开放导入模块的缺失钩子。

本切不提供模块子类布局、直接 `__new__` 或自定义加载器表示，
不以此入口重新初始化已有的导入模块或外来模块，不改变 `module_from_spec` 的执行权限。

### 普通根类的同名赋值

Legacy 模块直属的唯一无基、无装饰普通类如与模块赋值重名，两者共用动态公开槽。类体执行时可以读到先前绑定，
类定义成功后才写入；后续重绑按右侧成功的顺序替换。方法、其他函数和导入方读到当前槽，
已保存的别名、默认参数和旧实例不随槽重绑改变。内部类身份仍保留；未碰撞类不因此改变静态路径。
同样登记模块直属、无装饰且无类型参数的同步非生成器函数，限其自身声明 `global` 的名字，
且函数体直属语句含单个裸名赋值 `Name = ...`。仅声明、其它作用域局部赋值及属性写入不会触发此选择。
仅有 `global Name; return Name` 的类读取和仅有解包形式的写入仍有旧偏差，分别可能读到未发布的槽和旧类。
此选择不扩展重定义、内建遮蔽、特殊布局、隐式类闭包、多重继承及实例命名空间的支持边界。

### 普通函数赋值表达式

默认原生后端对普通同步函数正文中的 `(name := value)` 使用动态局部槽。先求一次值再写入，
返回同一对象；未执行、短路或求值失败不写。目标在整个函数内为局部，读点独立检查未绑定状态并保留快照。
此快槽路径不写模块、类、闭包或推导作用域，也不用于异步函数、生成器、lambda 与定义位置的默认参数。

在同一普通函数内，列表、字典和集合的急切推导另有受限入口（最多两层，每层一个同步 `for`）。
目标属于外层函数，合成推导函数借用该函数的共享槽，不写循环变量；空迭代与短路不赋值，异常保留已发生的赋值。
读取尚未赋值的同帧名字抛 `UnboundLocalError`。迭代表达式内赋值、循环目标重名、
模块/类、显式 global/nonlocal 与生成器表达式不由此入口放行。

生成器表达式另限由普通同步函数直接拥有的单层单 `for`。最左迭代器在创建时取得，
仅实际消费到赋值表达式时才写外层局部槽；关闭、抛入异常不补做后续写入，已写值继续可见。
这里是延迟闭包读，未赋值槽按 `NameError` 处理，并非急切推导的同帧读。

Legacy 模块正文及其同步急切推导允许向普通模块名写入 `:=`。同一名字在表达式、
模块属性、其他函数和外部赋值中共用动态槽；空循环不创建可见绑定，失败重试按原模块入口重置槽。
内建、双下划线特殊名、导入名、定义名、星号导入及显式自导入不走此路径。
这不是实例级命名空间：Legacy 失败模块若经间接循环逃逸，重试后旧对象仍可能看到新静态槽；
普通赋值也有该限制，不保证跨代隔离或可写的 `globals()` 视图。

### 同步生成器中的词法 NamedTuple

默认原生路径限函数顶层紧邻的绝对 `from typing import NamedTuple`（可有别名和其他导入）
与单根本地类，类体仅允许简单名字字段及名字注解。恢复执行时核实根身份与
`__mro_entries__`，在私有命名空间中依次计算注解，完成原生不可变元组类型后才写入局部槽。
每次执行独立建类；失败不发布。此入口不接收装饰器、默认值、方法、延迟注解、
异步生成器或外部提供者；不扩大普通函数中局部类的基类或复合注解支持。

### 有限 complex 数值

`complex` 作为值、别名、类型判断和构造入口共享同一个内建类型。实例是不可变双 binary64 载体，
支持有限的精确内建 bool/int/float/complex 实参、real/imag 参数、负零、实虚部、共轭、
真值、正负号、绝对值、四则运算、数值比较相等及字典/集合键。混合整数相等比较不先把大整数
舍入成 double。构造参数中含复数时按实部减去第二实参虚部、虚部加上第二实参实部的规则组合。

不解析复数字面量（仍编译诊断），不提供复数子类布局、外部数组标量或 NumPy 接口。
文本构造、用户转换协议、非有限输入或超出有限运算域、复数幂、非空 format 格式说明显式报告
NotImplementedError；分母为零与绝对值溢出分别保留 ZeroDivisionError 和 OverflowError。
未覆盖完整类型描述符、特殊方法反射、跨 provider 传输或所有数学库函数。

### 类体内复制对象文档

普通 Legacy 类体中，`dst.__doc__ = src.__doc__` 要求两个非双下划线开头的名字已在当前类体必定写入。
先从当前命名空间取源对象并读取属性，再取实际目标对象并写属性。装饰器返回值不是底层函数；
不按继承关系解析名字，不触发类成员绑定，不增加类键，也不静态折叠文档。
属性访问与写入抛错时保留原绑定，不提前发布未完成的类。此项不实现标准库装饰器，不开放其他属性写入、全局回退或自定义 prepared mapping。

### 同步生成器的局部删除

Legacy 非嵌套同步生成器在没有捕获槽和自由变量时可删除动态局部或参数。
从左到右逐一检查并清除绑定，失败不回滚前缀，也不执行后缀。删除不改变别名。
只对本帧存在删除目标的局部读取追加绑定检查，避免 `yield` 恢复、循环回边、
`throw` 或 `close` 跳过重绑时泄露未绑定哨兵。不扩展闭包槽、实例模块、
provider 或协程的原有删除权限，也不据此开放 `f_locals`。

### 精确 list 切片赋值的重入顺序

右值表达式仍先求值。写入时先校验切片的步长、起点、终点，再消费右值迭代器，
最后依据迭代结束后的列表长度归一化下标。零步长因此优先于“右值不可迭代”报错，
也不会推进生成器。扩展切片长度不符时保留迭代器自身的副作用，但不写入替换元素。
此处沿用容器内部的机器整数分量范围，不扩展到公开 `slice.indices()` 的任意精度或用户 `__index__` 协议。

### 递归赋值与动态格式（2026-11-17）

每层解包先准备本层值，再逐目标写入，内层仅在轮到该目标时解包。数量/协议失败保留
此前已完成写入，尚未写入的局部仍报UnboundLocalError；目标求值中的yield恢复复用
已准备引用。动态格式规格在值求出后、conversion及__format__之前执行。普通实例
采用类型级__format__协议，原生布局保留其已有格式能力，见[ADR-0233](adr/0233-recursive-unpack-and-dynamic-format.md)。


显式内部 stock 薄函数候选（ADR-0226/0227）采用真实 `f(x)` closure 胶水与 GC owner，
保留 CP binder/活元数据，globals 未命中时查 F 定义时捕获的 builtins。
默认值任意非 None 时调用明确能力失败；已登记 F 的 code setter 赋值前拒绝。
closure cell 写入保留 CP 行为，H 调用验证当前 P 绑定，失效时报 NotImplementedError，
恢复 P 后可用。P/owner/cell 外逃延长 F 与旧环境生命期，最终根释放后循环 GC 回收。
普通 Python __del__ 复活可调用/回流；native DESTROY 在 GC clear 内保活的已清字段对象
是单独原生消费者边界，按同次 stock oracle 仅观察不调用。此候选默认关闭，编译器资格待接。


### C2 默认值反射的 typed 发布边界（2026-11-16）

`__defaults__` / `__kwdefaults__` 的容器身份、替换、删除及字典别名修改从下一次
绑定生效。已有默认值函数与同模块逃逸函数使用 Dynamic 参数，完整实参直调保留。
跨模块的原无默认值 typed 函数被外模块新增不同类型默认值时，仍可触发原 thunk
类型错误；复现保留于 `c2_function_defaults_cross_module_pending.py`。
后续以跨模块发布证明或通用函数核心闭合，见 [ADR-0212](adr/0212-live-function-defaults.md)。

### CPython provider的项目与文本边界（2026-11-14）

- 嵌入解释器固定隔离UTF-8模式，构建期JSON管道同样使用UTF-8；独立CPython oracle以`-X utf8`对齐。
- 历史入口缺少 `__main__.__dict__`，曾阻断 attrs23.2.0；2026-11-17 ADR-0225 的有限
  stock 活字典入口已修复原输入，JIT/AOT/删除输入搬迁通过。含函数模块的所有权迁移继续独立实施。
- 显式`object.__setattr__`、`object.__delattr__`绕过用户同名hook与frozen检查，保留property及槽布局协议；
  默认路径继续沿已有修改/删除守卫。差分用例见`phase3/object_base_mutation`。
- 固定项目stderr保留警告类型、行号和正文，比较时只把已知载荷警告头中的绝对路径映射为部署相对名；
  `docopt0.6.2`的四条原SyntaxWarning逐条保留，stdout及文件副作用仍逐字比较。

### CPython provider的显式边界（2026-11-13）

- 默认`proxy`传递活对象；`container_transfer="synchronized"`在调用边界物化精确list/dict并写回，
  保共享引用、环、回调重入与异常前副作用。两域后台线程并发修改同一容器暂缓，数组保真实ndarray。
- 跨域同一对象与等值不可变键分别保持身份及hash/equal不变量；共享intern参数缓存有原对象作用域。
  生命周期验收先暖机再严格稳态；动态唯一消息显式释放，异常释放不递归破坏共享Args别名。
- 编译异常类导出目前限定纯单继承链，每层无自定义init/new/str/repr、字段或方法，仅允许
  module/qualname/doc元数据；整链预检后建立真实CP类型。类attrs或实例UserAttributes超出该域时报NI。
  首次成功导出后该native类SetAttr/DeleteAttr报NI，CP heap type设IMMUTABLETYPE；未导出类保持原语义。
  CP派生异常沿真实MRO选择最近Runtime ExceptionFactory建立catch壳，实际type仍来自ForeignObject。
  该边界及拒绝路径已通过独立JIT/NativeAOT/搬迁验收，结果见验收矩阵。
- handled异常状态按调用/回调作用域双向保存恢复；sys.exception与裸raise使用同一真实异常。
  CP正常返回后修改的cause/context/suppress/args保持最新值，同handler再次进入CP和重抛均已差分通过。
- 混合traceback按域标记并保持各域帧次序；outer包装异常保编译调用点且无已退出callback陈旧帧，
  总帧limit0/1/-1经原traceback公开入口验收。set/frozenset跨域混合比较在两种传输模式均明确报NI。


> 每一条都应该有对应的 e2e 用例。新发现的陷阱请追加到这里。

| # | 现象 | Python | CIL / .NET 原生 | RyuPy 处理 |
| --- | --- | --- | --- | --- |
| 1 | 负数整除 | `-7 // 2 == -4` | `div` 得 `-3`（向零截断） | `PyMath.FloorDivI64` |
| 2 | 负数取模 | `-7 % 3 == 2` | `rem` 得 `-1` | `PyMath.ModI64` |
| 3 | 真除法 | `7 / 2 == 3.5` | 整数 `div` 得 `3` | 先 `Cast` 为 f64 再 `div` |
| 4 | 整数溢出 | 任意精度，永不溢出 | `add` 静默回绕 | 动态路径按 ADR-0010 升级 BigInteger；静态特化仍是 i64：`add.ovf` 等触发时由入口包装器转成 Python `OverflowError`（带 traceback，不泄漏 .NET 异常与调用栈），`//`、`%`、`abs`、`**` 在运行时函数里显式转换。去掉标注即可走动态路径 |
| 5 | 浮点打印 | `1.0`、`1e+16`、`1e-05` | `1`、`1E+16`、`1E-05` | `PyFormat.FloatRepr` |
| 6 | 布尔打印 | `True` | `True` | 一致，但不要依赖 `bool.ToString()` 的区域设置 |
| 7 | `print` 换行 | 总是 `\n` | `WriteLine` 在 Windows 是 `\r\n` | 统一写 `'\n'` |
| 8 | `range` 负步长 | `range(10, 0, -3)` → 10 7 4 1 | — | 计数循环的比较方向随步长符号变化 |
| 9 | `range` 步长为 0 | `ValueError` | 死循环 | 字面量 0 编译期报错，变量运行时检查 |
| 10 | 先读后写的局部变量 | `UnboundLocalError` | CIL local 默认为 0 | 动态槽位初始化为「未赋值」哨兵，读取时检查并抛 `UnboundLocalError`；静态槽位（i64/f64）无法表示哨兵，仍编译期报错 |
| 11 | 深递归 | `RecursionError`（默认 1000 层） | 栈溢出直接崩溃进程 | 原生 `sys.getrecursionlimit()` 返回 `PyTraceback.CheckDepth` 的进程级帧数上限；初次初始化读取 `RYUPY_RECURSION_LIMIT`（正 int32，否则 1000）。达到上限后再压帧抛可捕获的 `RecursionError`。不提供动态设置或线程隔离；provider 接管的 `sys` 仍读其自身上限 |
| 12 | 除以零 | `ZeroDivisionError` | 整数抛 `DivideByZeroException`；浮点得 `inf` / NaN | 真除法与 `//` `%` 全部走运行时检查，抛 `ZeroDivisionError`；未捕获时按 Python 形式退出（M2.2） |
| 13 | `int(nan)` / `int(inf)` | `ValueError` / `OverflowError` | `conv.i8` 结果未定义 | 运行时函数检查 |
| 14 | 字符串长度 / 下标 / 切片 / 迭代 | 按码点 | `string.Length` 与下标按 UTF-16 code unit | M2.3 起统一走 `PyText`：`len("😀a") == 2`，`s[0] == "😀"`，切片与迭代按码点推进 |
| 15 | 浮点 NaN 比较 | `nan < 1` 为 `False`，`nan != nan` 为 `True` | `clt` 正确；`!(a < b)` 式的取反实现会出错 | 比较指令不得用「取反」实现 `>=` 等 |
| 16 | `-0.0` | 打印 `-0.0` | 打印 `-0` | `FloatRepr` 处理 |
| 17 | `frozen=True` dataclass 语义 | 对象仍有稳定身份，字段还能指向可变对象 | .NET valuetype 传参 / 赋值为值拷贝 | M2.5 起改为引用类型：禁止字段写入，但传参 / 赋值只复制引用，身份稳定（ADR-0009） |
| 18 | 回收与析构时机 | CPython 多数对象按 refcount 回收；Python 语言不保证即时析构 | .NET GC 延迟回收 | 明确不复现 refcount / 析构 / 弱引用回调的具体时机，见 D001；资源用 with / finally / close |
| 19 | 类型标注 | Python 不据函数 / 变量标注强制运行时类型 | 静态签名会限制实参类型 | M2.1 起改为「标注只作优化线索」：实参不符时被调函数降级为动态，不再报编译错误 |
| 20 | 字典键与顺序 | 相等的数字键保持一致哈希，dict 保持插入顺序 | .NET 集合默认行为不能直接等同 Python | M2.3 统一 Python equality / hash 与顺序，覆盖 bool / int / float 混合键 |
| 21 | 模块初始化 | 按首次导入执行，循环中可见部分初始化对象 | .NET 静态构造时机不等同 Python import | M2.7 独立模块对象、缓存与初始化入口，不依赖静态构造自动复现 |
| 22 | 方法与属性重绑定 | 后续查找须看到新绑定 | 缓存会保留旧目标 | M2.5 起类属性查找缓存携带全局修改版本，任意增删 / 替换立即失效；M2.7–M2.9 再扩展模块与 PIC |
| 23 | 生成器清理 | close / throw 与 finally / with 联动 | 简单 IEnumerator 不覆盖全部协议 | M3.2 保存异常和清理状态；析构触发关闭的时机仍受 D001 限制 |
| 24 | 整数与浮点相等 | `9007199254740993 == 9007199254740992.0` 为 `False` | 先转 `double` 后两者同值，得到 `True` | `PyHash` 的混合数值比较一律走 `PyInt.CompareWithDouble` 精确比较 |
| 25 | NaN 作为字典键 | `nan == nan` 为 `False`，但同一个 nan 对象能在字典里查到自己 | — | `PyHash.Equal` 不含身份兜底，`PyKeyComparer` 含（见 §4.3） |
| 26 | 实参求值顺序 | 全部实参先求值，再进入被调者 | 逐个下发 `Write*` 会边求值边输出 | M2.3 起先生成所有实参的临时量，再统一输出（见 §4.4） |
| 27 | 序列比较 | 只在同族内字典序，跨族抛 `TypeError` | — | tuple / list / bytes 系列分族；错误写的是元素类型而非容器类型（见 §4.3） |
| 28 | 静态 i64 上限（RyuPy 偏差） | 任意精度 | — | 静态特化路径的 `+ - * // % abs ** <<` 结果超出 i64 时抛 `OverflowError`，消息注明「RyuPy static integer limit」。动态路径无此限制（D003） |
| 29 | `int ** int` 的结果类型 | 指数为负时返回 `float`（`2 ** -1 == 0.5`） | — | 指数是确定的非负字面量时走静态快速幂；否则整表达式降级为动态，由 `PyInt.Power` 按真实指数返回 int / float |
| 30 | `for` 循环变量与 `range` 参数 | 循环变量可被循环体重写而不影响迭代；`range(...)` 参数只求值一次 | 用循环变量当计数器会破坏迭代 | 静态计数循环使用隐藏计数器：每轮开头才写用户变量，边界复制进局部变量 |
| 31 | 排序稳定性 | `sorted` / `list.sort` 稳定；`reverse=True` 仍保持相等元素的原始顺序 | `List.Sort` 不稳定，且「排完再反转」会颠倒相等元素 | `PySort` 二分插入 + 自底向上归并（只用 `<`，见 #43）；降序通过反转「先后」判断实现 |
| 32 | 空容器真值 | `[]`、`{}`、`""`、`set()` 为假 | 引用类型默认非空 | `PyOps.Truthy` 显式列出每种容器类型（含 dict 视图、bytes / bytearray） |
| 33 | 解包数量不符 | 少了报「not enough」，多了报「too many」 | — | 受控序列保 `UnpackCheck(length, required, hasStar)`；非星号一般源的修复为 `UnpackSequence(source, required)`：读取 N 项后仅多探测一次，不取 len / length_hint；普通实例仅缺少 `__iter__` 时可按整数 `__getitem__` 回退。先冻结本层值再写目标，失败不回滚已完成的目标写入。一般星号候选见ADR0068：两次iter、向首iterator取len/hint、耗尽第二iterator再冻结后缀，中段始终新list；嵌套目标未扩展。既有非星号12项运行时与4项driver（3应用差分＋1结构）及正常完整门禁本地通过（ADR-0064） |
| 34 | 指数 / 移位量上限（RyuPy 偏差） | 任意大的指数会尝试构造巨大整数 | — | `PyInt.MaxBitShift = 1_000_000`：超过时报 `OverflowError`，避免一次运算耗尽内存；`2 ** 100`、`1 << 100` 等常用规模不受影响 |
| 35 | 参数绑定错误 | 运行时 `TypeError`：缺少 / 过多 / 重复绑定 / 未知关键字 / 位置-only 当关键字 | — | `PyBinder` 按 CPython 规则绑定并生成相同措辞的消息；编译期只判断能否走静态快路径，**不**把绑定错误变成编译错误 |
| 36 | 默认值求值时机 | 在 `def` 执行时于模块作用域求值、只求值一次；可变默认值跨调用共享 | — | 默认值在定义位置（`FunctionDefaults` 语句）写进模块静态数组；`def f(x=[])` 的所有调用共享同一个 list |
| 37 | f-string 格式说明符 | 支持嵌套插值（`f"{x:{width}}"`） | — | 动态规格已接入递归HIR与MIR，保留暂停、异常和转换时序；纯字面量保持常量快路。格式子集：宽度 / 对齐 / 补零 / 精度 / 进制 / 百分比 |
| 38 | `id(x)` | 返回对象地址（CPython 内部细节） | — | 返回运行时的稳定身份哈希；不伪造地址，登记为 D002 的内部观测差异 |
| 39 | 序列拼接与重复 | `[1] + [2]`、`(1,) + (2,)`、`"ab" * 3`、`3 * [0]`；只允许同类拼接，次数 ≤ 0 得空序列 | — | M2.12：`PySequenceOps` 实现 list / tuple / str / bytes / bytearray 的 `+` / `*`，错误消息按 CPython（`can only concatenate list (not "tuple") to list`、`can't multiply sequence by non-int of type 'float'`） |
| 40 | 增量赋值的原地语义 | `a += b` 对 list 原地 `extend`，别名可见、`a is` 原对象；对 int / str / tuple 生成新对象 | 去糖成 `a = a + b` 会丢失别名 | M2.12：HIR `Binary { inplace }` → 操作码标记位 → `PyOps.InPlaceBinary`；覆盖 list / bytearray / set（`\|= &= -= ^=`）/ `__iadd__` 等，错误消息写 `+=` |
| 41 | 增量赋值目标只求值一次 | `a[f()] += 1`、`g().x += 1` 中 `f` / `g` 只调用一次 | 读、写各降级一次会执行两遍 | M2.12：`aug_assign.rs` 把除不可变字面量外的子表达式（含名字）先求值进隐藏局部，冻结原对象/索引并跨暂停保存 |
| 42 | `True` / `False` 与小整数的 `is` | `True` 是单例；[-5, 256] 的 int 被缓存，`x is 0` 为真 | 每次 `box` 都是新对象 | M2.12：bool 装箱复用单例、小整数装箱走缓存；`PyOps.Is` 对 bool 与 [-5, 256] 的 int 按值判定（不依赖装箱来源）。范围外的 int 仍按对象身份，与 CPython 一样不应依赖 |
| 43 | 排序只用 `<` | `sorted` / `list.sort` 只调用 `__lt__`，不调用 `__eq__` | — | M2.12：`PySort` 改为只用「小于」的二分插入 + 归并；此前每次比较先 `==` 再 `<`，会多调用用户 `__eq__` |
| 44 | `%` 字符串格式化（有限子集） | `"%d-%s" % (1, "a")`、`"%(name)s" % mapping` | — | M3.7 支持无修饰 `%s/%r/%a/%d/%i/%u/%%` 与映射键，逐项求值；d/i/u 的 ASCII flags/literal width 已实现候选、待产品验证；字符串宽度/precision/其它转换及 bytes 仍未支持，详见 [string-percent.md](string-percent.md) |
| 45 | 类体内引用同类定义的函数名 | `v = property(getv, setv)` 读到类体刚定义的原始函数 | 不能提前绑定 self，也不能把类命名空间捕获进方法正文 | 既有 ClassScope/ClassNamespaceGet 路线经专用真实差分确认；别名、defaults/decorator、条件 fallback、方法与内部闭包的模块 late 名及 getter super 均有断言。旧 E0106 记录已过期，本轮仅补证，见 ADR0067；不外推任意 descriptor 或失败类发布 |

| 46 | 闭包 late binding 与默认值 | 闭包读调用时的变量；默认值保留定义时的结果 | 复制捕获值会丢失共享修改 | M3.0：一个绑定对应一个 cell，多闭包共享，默认值在 def / lambda 位置求值 |
| 47 | 空 cell 的异常 | 本地 cell 抛 `UnboundLocalError`，外层自由变量抛 `NameError` | null / 默认零值无法区分 | M3.0：cell 放未赋值哨兵；读取时按作用域选择异常，被捕获的 except 绑定在正常、返回、循环跳转和异常退出时都清空 cell |
| 48 | 推导式作用域 | 目标不泄漏，闭包共享该次推导式的循环绑定 | 普通内联循环会覆盖外层变量 | M3.1 三类急切推导式使用独立隐式函数与共享 cell；见 §4.7 |
| 49 | `__iter__` 的返回值 | 必须是迭代器，不再调用返回值的 `__iter__` | 递归获取会重复副作用、误接收仅可迭代对象 | M3.1 修复 `PyIter.CreateFromObject`，无 `__next__` 立即抛 `TypeError` |

### 4.1 未捕获异常与退出码（M2.2）

入口编译成两层：`Main(string[]) -> int` 是包装器，先 `PyTraceback.SetFile(...)`，再
`try { __main(); return 0; } catch (PySystemExit e) { return exitCode(e); } catch (PyBaseException e)
{ Report(e); return 1; } catch (Exception e) { ReportClr(e); return 1; }`。最后一层是兜底：
静态 i64 算术仍可能抛 CLR 的 `OverflowException`，`ReportClr` 把它映射成 Python 的
`OverflowError` 并按同样格式退出，**不会**打印 "Unhandled exception" 与 .NET 调用栈。
所有路径汇合后先 `Builtins.Flush()` 再返回退出码，保证带缓冲的 stdout 在 stderr 之前写全。
未捕获异常因此表现为：

```text
Traceback (most recent call last):
  File "x.py", line 3, in fail
  File "x.py", line 9, in <module>
ValueError: source

The above exception was the direct cause of the following exception:

Traceback (most recent call last):
  File "x.py", line 5, in <module>
RuntimeError: outer
```

stderr 上是 traceback，最后一行是 `Type: message`，退出码 1。`raise ... from ...` 用
「direct cause」分隔，处理期间再抛出的异常用「During handling of …」分隔。

显式原因：先按从左到右的顺序保存两边表达式的值，再依次实例化本地异常类。
只有原因合法时才写入 `__cause__` 并准备抛出；原因表达式或构造失败不能给原目标追加传播帧。
`from None` 仍保留隐式上下文。这里不扩展外部异常类或动态执行；six 原包的别名、模块缓存与
`exec` 仍未验收。六个 S2a 传播探针只属于 `trace-adapter-test`，该模式仍以 E0305 拒绝显式原因。

**栈帧是怎么来的**：编译器在函数入口调 `PyTraceback.PushFrame`、每条语句前调 `SetLine`、
统一返回块调 `PopTo`；异常被捕获时处理入口再补一次 `PopTo`，把被展开的帧弹掉。
抛出前 `PyErrors.PrepareRaise` 把当前栈快照挂到异常对象上。

### 4.2 `try` 的编译方式（M2.2）

- **纯静态目标 `except`** 保留 CIL 的**类型化 catch**。CLR 按「类型及其基类」匹配；CLR 主继承树之外的已登记额外父边（目前仅 io.UnsupportedOperation → ValueError）由 MIR 在原 handler 位置展开独立 catch，见 io-unsupported-operation.md。用户异常内部按所属模块限定身份，不以显示名覆盖其它模块或内建异常。
  `except (A, B)` 为每种类型各生成一条记录；每条记录配一个**独立的两指令处理入口**
  （`stloc` 取下异常 + `leave` 跳出），因为 CLR 会把「try 与 handler 区间完全相同」的
  两条记录当成重复子句直接拒绝。
- **异常表顺序**必须内层（更早结束）在前，否则 JIT 判 `InvalidProgramException` 且不报原因。
- **`finally`** 不用 CIL 的 finally 处理器：CLR 的 finally 不能用 `leave` 离开、也无法抑制
  正在传播的异常，而 Python 的 `finally` 必须支持 `return` / `break` 与吞掉异常。
  实现改为「catch-all 异常通道 + 状态码 + 分派块」：所有离开路径（正常落下 / return /
  break / continue / 异常）先把状态码写进局部变量再跳进 finally 体，执行完由分派块决定
  下一步。`finally` 里 `return` 会覆盖待返回的值，与 CPython 一致。
- **裸 `raise`** 取运行时保存的「当前异常」，没有则抛 `RuntimeError`。
- **`except … as e`** 的分支结束后 `e` 被标记为未赋值，之后再读抛 `UnboundLocalError`。

**用户自定义异常**：M2.6 起 `class E(ValueError)` 也会生成对应的 CLR 子类，codegen 在模块入口
初始化异常工厂委托；`except E` / `except ValueError` 因此仍由类型化 catch 完成匹配。
traceback 的
帧来自编译器插桩，`__traceback__` 属性暂时是 `None`，完整 frame 对象与 `sys._getframe`
属于暂缓能力。

### 4.3 容器与相等性（M2.3）


容器表达式在类型层**统一降级为 `Dynamic`**：元素类型、键类型都不是编译期概念，`[1, "a"]`
也不再分两种 Python list 类型。这不禁止 MIR 在有证明/守卫的热点采用内部特化表示；
M3.10 的数值列表岛已按 ADR-0039 完成有界验收，不能将其冒称通用容器已经完成特化。

- **相等性与哈希**集中在 `PyHash`：`Equal` 负责 `==`，`Of` 负责 `hash`。字典与集合通过
  `PyKeyComparer` 把两者映射成 CLR 的 `IEqualityComparer<object>`。
- **`==` 与键查找的身份语义不同**（有意）：`nan == nan` 必须为 `False`，但同一个 `nan`
  对象作为字典键时必须能查到自己。前者对应 CPython 的 `PyObject_RichCompare`，后者对应带
  指针快判的 `PyObject_RichCompareBool`；因此 `Equal` 不含身份兜底而 `PyKeyComparer` 含，
  两边不能合并。
- list/tuple 元素相等以及 list 成员查询也需先认同一对象，再调用元素相等协议；
  共享 NaN 可在容器内认同自身，直接 `nan == nan` 仍为 False。既有字典**值**比较
  尚缺同一身份短路，独立欠账见 `m3_shared_nan_dict_pending.py`，未算本数值岛支持范围。
- list 整数下标支持一次 `__index__` 调用，并在回调完成后按当前长度处理负下标；
  超出宿主索引范围为 IndexError。自定义 `__index__` 返回 bool 的弃用警告协议仍明确
  NotImplementedError，不将原生 bool 下标与该返回值边界混淆；此窄修不代表其它序列已同步支持。
- **int / float 混合比较必须精确**：`9007199254740993 == 9007199254740992.0` 在 CPython 是
  `False`，而把整数先转成 `double` 再比较会静默得到 `True`。统一走 `PyInt.CompareWithDouble`。
- **数字键三元组**：`True`、`1`、`1.0` 互为相同键且哈希一致（即 `hash(True) == hash(1)`）。
- **序列比较**只在同族内成立：tuple / list / bytes 系列各自做字典序比较，跨族（如
  `list < tuple`）抛 `TypeError`；元素不可排序时诊断里写的是**元素**类型而非容器类型。
- **字典布局**：`PyDict` 用「键 → 槽位下标」的索引加平行的键 / 值数组，删除留墓碑，墓碑过多时
  压缩；删除是 O(1)，迭代按槽位顺序即插入顺序。`Version` 只在增删 / 清空时递增，**覆盖已有键
  不递增**（CPython 允许迭代中给已有键赋新值）。
- **迭代期间修改**：精确字典及普通键、值、项视图的正向游标首次返回耗尽后永久结束；仅交付末项还不是耗尽。
  耗尽前仍按结构 `Version` 拒绝增删，覆盖值可见。两次推进间删增恢复原大小仍保守抛 `RuntimeError`，
  不模拟 CPython 同大小替换时的槽位重排、跳键或延迟键变化错误。视图本身保持活性，新游标独立。
  可变集合候选仍保O(n)
  快照，但独立游标按初始size检查变化并粘滞报错，真正耗尽后不复活；非空clear后恢复同size明确NI，
  CP正例保pending。无clear的同size变异仍是快照旧债，不能把CP所有修改行为笼统称未定义（ADR0090）。
- **字符串按码点**：`PyText` 提供 `Length` / `At` / `Slice` / `Items`，下标、切片、迭代与 `len`
  都按码点而不是 UTF-16 code unit 计数。
- **排序稳定**：`sorted` / `list.sort` 使用 `PySort` 的稳定归并排序，`reverse=True` 通过反转
  比较实现，相等元素保持原始顺序。
- **循环引用**：`PyRepr` 用「正在处理」集合保护，自引用 list 打印 `[[...]]`、自引用 dict 打印
  `{'a': {...}}`，不会无界递归。

### 4.4 `print` 的实参求值顺序

`print(a, b)` 必须**先求值全部实参，再统一输出**。早期实现边求值边写（`Write*` 逐个下发），
使 `print(x, x.pop())` 写出的是调用前的内容，且实参里嵌套的输出会插到中间。现已改为先生成
全部实参的临时量，再按序 `WriteSep` / `Write*` / `WriteNewline`。

### 4.5 普通类与属性协议（M2.5 / M2.6）

普通类不生成 CLR 类型：类体是运行时语句，MIR 在 `class` 语句位置调用 `PyOps.MakeClass`，
然后按源码顺序执行属性赋值、方法定义与表达式副作用。因此类体顺序、方法默认值求值时机和
模块语句的相对顺序都与 CPython 一致。

- **查找优先级**：`property`（数据描述符）→ 实例字典 → 类链；方法与 `staticmethod` /
  `classmethod` 在读取时绑定。`del obj.attr` 只删除实例字典中的值，类属性继续可见。
- **绑定方法与super**：`PyBoundMethod` 记录定义类与接收者。默认直写零参仍用旧方法上下文，
  不把lookup owner/进入时self当作完整CP词法规则；显式实例普通函数改用真实类cell与当前首参，见S1。
- **缓存失效**：类属性查找带缓存，条目记录全局修改版本。任何类属性增删 / 替换都会让缓存
  失效（陷阱 #22）；条目超过 256 条整体清空，容量有界。
- **魔术方法**：`__repr__` / `__str__` / `__eq__` / `__hash__` / `__bool__` / `__len__` /
  `__iter__` / `__next__` / `__getitem__` / `__setitem__` / `__delitem__` / `__contains__`
  与常用一元 / 二元运算槽接入统一入口。默认对象身份仍在：没有 `__eq__` 时按引用相等，
  类链完全缺失 `__hash__` 槽时按身份哈希；None 槽拒绝，其他非可调用值报调用错误。普通类创建期抑制规则的有限修复已通过本地专项及完整门禁，见 ADR0066。
- **身份**：普通对象始终是引用；`frozen=True` dataclass 也改为 .NET 引用类型，装箱 / 传参
  只复制引用，满足 ADR-0009 的默认身份要求。
- **默认类读取**：普通实例没有用户类链同名项时，`__class__` 返回实际类引用并压过
  实例同名字段；存在用户同名项时保留 None、property、普通值及方法绑定优先级。
  普通类对象读取真实元类，不取自身字典同名值；PyType 载体补 type 固定点。
  PIC 根身份值不接受字段遮蔽，仍按全局类版本失效。详见 ADR0109；这不是动态换类、
  一般描述符/元类、全载体反射或真实 str/list/dict 派生用户覆盖的全面支持。
- **暂缓能力**：除ADR0161普通MI候选域外的继承、元类、自定义 `__getattribute__` 保持拒绝，
  不静默降级。

### 4.6 闭包作用域（M3.0）

赋值与参数创建当前函数绑定；被子函数引用的绑定变为 cell。`nonlocal` 跳过只转发环境的
中间函数，指向最近的外层函数绑定。`global` 指向模块，并截断子函数对该名字的向外查找。
模块变量不创建 cell。分支和循环里的 def 保留原来的执行位置，多个工厂调用各有独立 cell。

声明与参数冲突、同时 global / nonlocal、先使用或赋值后声明、没有外层绑定以及模块级
nonlocal 都报 `E0103`。嵌套 async def 报 `E0100`；嵌套 def 装饰器沿定义位置的外层作用域求值。
类体lambda的默认值读取定义点类命名空间，body仍读取外层而不捕获类命名空间。
函数内 class、`del` 局部名和 cell 的反射接口仍未支持，不能据闭包用例推定可用。
共享环境的容量和 GC 生命周期见 [ADR-0015](adr/0015-shared-closure-cells.md)。

### 4.7 list / dict / set 推导式（M3.1）

最左 iterable 在外层求值并只取一次迭代器；循环目标、后续 iterable、if 与元素表达式属于
独立隐式函数作用域。多层循环从左到右嵌套，每层条件按源码顺序短路，元素只在所有条件成立
时求值。循环目标支持单个名字及已有的平坦序列解包，不泄漏到外层，异常退出也不覆盖外层同名值。

推导式里的 lambda 共享该次推导式的循环 cell，保留 late binding；默认参数仍在创建 lambda
时求值。不同次推导式各有独立 cell。嵌套推导式可捕获外层推导式或函数绑定。
字典在每轮先求 key 再求 value，最后才进行哈希与插入；重复键保留首次位置但更新值。
字典插入用单次索引查找，避免重复调用自定义键的 `__hash__`；覆盖已有键仍保留位置和结构版本。
集合通过正常 add 协议去重，元素表达式仍逐次执行，不为去重跳过副作用。
类体推导式、async for、海象表达式明确拒绝。生成器表达式复用独立作用域与 M3.2 状态机：
最左 iterable 立即求值并取得迭代器，其余 iterable、条件和元素延迟到 next；没有急切结果容器。
生成器表达式内零参 super 暂拒绝；send 的值被其内部语句 yield 忽略，throw/close 等限制同普通生成器。
独立作用域设计见 [ADR-0016](adr/0016-comprehension-scopes.md)。已证明的私有列表收集器
直接调用ListAppend，保留接收者/元素顺序、捕获与异常路径；固定CP/JIT、NativeAOT及搬迁通过。
有限默认与性能数据见 [ADR-0196](adr/0196-private-list-comprehension-append.md)；既有额外异常帧见§4.17。

此外，用户 `__iter__` 的返回值必须已具备迭代器协议，不再递归对其调用 `__iter__`；返回 list
等仅可迭代对象立即抛 `TypeError`。入口 Main 的真实 PE 方法头启用局部清零，保证成功退出 0，
不依赖平台上未初始化栈内存的偶然内容。

### 4.8 函数限定名与定义来源（ADR0119）

已支持的def/lambda保真实词法限定名，global定义重置、nonlocal保持词法路径，类体
改名不改变方法默认限定名。公开精确字符串__qualname__是真实可变成员，普通字典
同名项不能遮蔽；无效写入和删除按CP TypeError。运行时隐藏推导式函数不决定公开
限定名：按CP3.12，list/dict/set推导式中的lambda沿外层名，genexpr用<genexpr>。

首行来自首decorator expression、无装饰器def或lambda真实源行，随共享签名冷存，
只供内部消费者，不提供公开代码对象。__code__读写删、真实str子类限定名赋值及
未知native代码来源均明确NI；不假存代码替换、不用FuncId造行号或剥离str子类身份。
已有genexpr目标外部自由名捕获边界仍pending，不因只读来源扫描修复而声称解决。
完整函数反射仍未完成；overload三API有限注册另见下节与[ADR0120](adr/0120-typing-overload.md)，来源前置见[ADR0119](adr/0119-function-definition-metadata.md)。

### 4.9 typing.overload 有限注册与查询（ADR0120）

真实 overload/get_overloads/clear_overloads 与统一 dummy 保稳定身份；注册只解一次
__func__，按当前 module/qualname/真实定义首行将原参数强引用写入公开真实三层字典。
同首行覆盖保位置，查询返回新 list 快照，miss 返回新空 list；clear 清当前 registry
但不使旧快照失效。method/static/class wrapper 的只读 __func__ 保底层真实身份。

键接受 None、精确文本/bool/int/float；已知不可哈希容器报 TypeError，未知键协议、
自定义 mapping/factory/helper 与未知 native 来源在实际消费处明确 NI。已建前缀桶
遇错不回滚；clear 不 hash 旧键。真实公开 code、完整 wrapper 元数据、自定义属性
拦截仍未开放。API 改写 __qualname__ 后错误前缀仍为 canonical 名，partial 的 registry
repr 与 CP 不同，两个完整正例保持 pending，不能称完整兼容。性能、强引用增长与
门禁范围见 [ADR0120](adr/0120-typing-overload.md)。

### 4.10 原生 ABI 输入编码与孤立代理项源码字面量（ADR0173）

v3 声明的 utf8 参数严格编码实际字符串，嵌入 NUL 原样保留，长度为编码后的字节数；
输入包含孤立 UTF16 代理项时抛 UnicodeEncodeError。`"a" + chr(0xd800) + "b"`
在真实 JIT/NativeAOT ABI 测试中均走到该错误路径。

2026-11-17真实ABI产品发现源码字面量 `"a\ud800b"` 经Ruff常量链后成为替代字符。
现由[ADR-0235](adr/0235-unicode-codepoint-constants.md)的源码码点旁表与专用常量工厂修复，
普通串、隐式拼接、f-string片段/规格和对象桥保留原码点。原始字面量已在两份独立C ABI
声明的JIT/NativeAOT四产品重验，严格编码继续报UnicodeEncodeError，早期失败日志保留。

与上述 ABI 分开，原生 str.encode 仅支持 UTF-8、ASCII、Latin-1 的基本名称与有限别名。
直接、保存方法、继承和根描述符共用 encoding/errors 绑定；普通模式在真正遇到
不可编码的码点时才解析错误策略，支持 strict、ignore、replace、xmlcharrefreplace。
严格异常的 object 保留原接收者，start/end 按 Python 码点，独立代理项不与补充字符混同。
未实现完整别名表、注册表、自定义处理器及 -X dev 的提前查验；未知编码或处理器
按未注册处理，已知但不支持的标准处理器遇错显式拒绝。不改变 bytes.decode、文件流或标准流。

### 4.11 zlib/gzip 原生容器与有界解压（ADR0176）

`zlib.compress/decompress/adler32/crc32` 与 `gzip.compress/decompress/open` 使用 .NET
成熟压缩流；gzip 头尾、多成员和截断由运行时独立验证。zlib 单次解压只取首流并忽略尾随数据，
gzip 解压处理全部成员与末尾零填充，拒绝非零垃圾尾部。每次解压或每个文件累计输出上限
64 MiB，gzip 名字/注释头字段各限 1 MiB，超限 `MemoryError`。

压缩 level 支持 -1..9；wbits 支持 15/-15/31，解压另支持 0/47，小窗口明确报错。
gzip MTIME 显式保真，默认当前时间；负数、非有限数、uint32 越界用 `OverflowError` 拒绝，
部分错误类别与 CPython 3.12 不同。gzip 完整压缩字节允许因 OS/XFL/块布局等实现细节不同，
合同保留标准容器、跨解压正文、MTIME、CRC32 和 ISIZE。

gzip 文件支持真实上下文关闭、追加成员、有限 strict 文本；seek/truncate/text tell 明确
`UnsupportedOperation`。流式 zlib 对象、fileobj 和小窗口暂未提供。
完整 API/性能取舍和验证步骤见 [ADR0176](adr/0176-zlib-gzip-native-compression.md)
与[独立验收记录](validation/zlib-gzip.md)。

### 4.12 网络标准库的强验证与有限适配（ADR0177）

`urllib.parse` 保留 Python 字符串语义，HTTP 请求目标保留点段、百分号路径与 query，
不发送 fragment。`urlopen` 使用系统 TLS 验证；自定义 SSLContext 仅允许加载可信 CA，
拒绝 verify_mode/check_hostname 等未实现配置。跨源重定向移除凭据、HTTPS 降级重定向
抛 URLError；这是有意采用的安全差异。环境代理与自动 cookie/auth handler 未开放。

HTTP 超时、证书失败、状态错误和截断响应走真实 Python 异常层次；平台连接错误文本
归一化，errno、TLS 握手阶段的专用超时包装尚未开放。read() 以原始 bytes 返回，
解码和解压由调用者显式执行；资源通过 close/with 释放。
逐 API 范围、CPython 差分和真实 HTTP/TLS/AOT 搬迁命令见
[网络验收](validation/network-stdlib.md)。安全差异的可运行负例在 `tests/network/fixtures/client.py`。

### 4.13 二进制编码与有限 BCL 密码合同（ADR0178）

`base64/binascii/hashlib/hmac` 按 [ADR0178](adr/0178-binary-crypto-stdlib.md) 的逐 API
合同开放。严格消费真实连续 buffer，解码只接 ASCII str；Base64 strict/permissive
padding 和跨参数回调的导出租约有 CPython 3.12.13 差分及真实 NativeAOT 搬迁覆盖。
摘要和 HMAC 由 BCL 保有界增量状态、非破坏 digest 和独立 copy。

算法集合只公布实际四种 SHA256/SHA512/SHA1/MD5，其他名字 ValueError；任意自定义
HMAC digest callable、HMAC 元数据写入及 binascii.Error 重绑定明确 NI。usedforsecurity
不绕过宿主密码策略。compare_digest 的恒时性质限于同类型同长度字节的最终 BCL 比较，
参数检查和转换另行执行。未导出的长尾 API 正常 AttributeError；完整清单及平台边界见 ADR。

### 4.14 有限字符串累加的资源边界（ADR-0193）

精确字符串初值、常量后缀、无观察的 +1 range 可使用内部 holder 延迟物化，普通结果、
初值/空追加身份、已有别名及非字符串用户协议保留。实例模块、EH、动态调用/活字典观察
回退原路径。该有限实现已通过即时CPython/JIT、真实NativeAOT搬迁差分、完整make check与异构复审，默认启用。

该优化改变分配数量与资源耗尽时刻；宿主OOM及checked容量溢出沿既有宿主异常边界，
接受资源耗尽期间的部分模块绑定差异：即使外层捕获该错误，目标槽位可能仍为初值。
普通可达用户回调和非资源错误保持既有合同。完整准入与测量见 [ADR-0193](adr/0193-bounded-string-accumulator.md)。

### 4.15 sum流式消费及既有参数边界

`sum` 通过一次通用迭代器创建逐项消费，每次取值后立即执行二元加法语义；
加法或迭代失败即停止，保留加法回调中的活列表变更、空输入start身份及__add__/__iadd__区分。
即时CPython/JIT、真实NativeAOT和输入隐藏搬迁差分通过；完整门禁与性能验收状态见
[sum专项](aot-sum-optimization.md)。

连续精确long通过原生累计减少中间装箱，正负溢出、异构项及用户协议前正确物化，
bool/float/foreign保持普通加法。空显式start和无后续原生加法的回调返回值保留原引用；
默认空输入返回规范小整数0。CP/JIT/真实NativeAOT与NumPy混合域搬迁通过，
性能与分配取舍见[ADR-0199](adr/0199-sum-native-integer-accumulator.md)。

当前仍有既有参数偏差：str/bytes/bytearray start缺少CPython专门拒绝，位置与关键字重复start缺少特化报错。
上述两项登记后独立修复，流式消费沿既有参数解析路径。

### 4.16 模块重绑定list的内建值回退待验

当前模块中稍后赋值给list时，先前 `original_list = list` 的未绑定读取会触发
`NotImplementedError: builtin fallback for unbound module name 'list' is not supported`。
CPython会返回内建list对象。原始反例保留为 `phase3/aot_list_comp_builtin_rebinding` pending；
该名字回退路径独立修复，私有列表收集器采用已绑定的同名全局验证隔离。

### 4.17 急切推导式的既有异常帧边界

本轮固定CPython3.12.13的元素/过滤异常路径没有listcomp用户帧；RyuPy沿ADR-0016独立函数作用域保留一条`<listcomp>`帧。
私有列表追加特化需保持旧/新RyuPy完整异常流一致，并逐项核对CP的退出码、用户函数帧与异常消息。
该额外帧作为兼容性欠账单列，后续结合作用域方案修复。

### 4.18 列表重复的用户计数对象入口差异

现有 `source * count_obj` 对自定义计数对象未进入 `__index__`，直接抛出TypeError；
CPython会调用一次该方法后使用它返回的整数。原始回调修改source的反例保留为
`phase3/aot_boolean_repeat_index_operator` pending。root `list.__mul__(source, count_obj)`
已按现有协议调用一次并观察回调后的source，布尔存储用例先沿该入口覆盖时序。
保存实例 `source.__mul__` 属性入口也尚缺覆盖，后续与运算符入口分别修复。

### 4.19 布尔重复列表紧凑存储

单元素精确bool的正次重复可使用内部紧凑背板，读取返回规范True/False单例。
异构写与公开Items访问永久物化；PyList身份、别名、活迭代及数值列表原合同保留。
两种重复入口各自参数行为保留，§4.18的用户计数缺口仍独立pending。
已通过CP/JIT、真实NativeAOT/搬迁和NumPy双向同步；分配几何和资源失败时点边界及性能取舍见
[ADR-0197](adr/0197-boolean-repeat-list-storage.md)。

### 4.20 生成器只读形参与观察边界

仅已证明绑定不变、factory已初始化的普通Dynamic形参可省去挂起写回，恢复读取继续保留。
参数重绑定、send覆盖、cell/EH和trace product保持全量；CP/JIT/NativeAOT与搬迁通过。
生成器locals()仍明确不支持，隐式销毁时机沿既有refcount边界，observation反例保留pending。
未捕获throw注入在旧/新AOT均出现生成器line0，CPython3.12为yield行；这一行号欠账后续修复。
性能及有限准入见[ADR-0198](adr/0198-generator-readonly-param-spills.md)。

### 4.21 精确列表布尔写入快循环

闭合、无观察点的局部`while j <= bound`布尔写入可在精确long/列表/范围守卫后合并执行。
零轮、非long、协议对象、越界及数值背板保留原循环，正溢出返回准确BigInteger终值。
资源耗尽可能在最终装箱而非逐次步进发生，此时j尚未发布且行号停留while预头；这一低影响
分配失败诊断取舍见[ADR-0200](adr/0200-guarded-list-false-loop.md)。普通结果、身份与协议顺序保留。

### 4.22 未捕获异常的既有诊断差异

原生列表越界赋值当前输出`IndexError: list index out of range`，CPython3.12.13为
`IndexError: list assignment index out of range`。`mark(flags,0,2,1)`写入长度2列表时，
错误前两个False写入、退出码与异常类型一致；外层try/finally打印列表的未捕获路径中，
当前原生stderr还缺少CPython的回溯帧。ADR-0200旧新冻结AOT完整双流相同，这两项既有诊断
欠账继续待修；另一个未绑定局部用例的异常消息正确，原生stderr也缺少CP回溯帧。
本次性能优化保留原错误路径。

### 4.23 精确tuple的不同长度比较

ADR-0201修复精确tuple相等比较的共同前缀规则：`(a,) == (b,c)`仍须先执行a与b的
元素比较，再按长度返回False。旧实现提前按长度返回，遗漏用户`__eq__`的副作用或异常。
元素身份捷径、NaN身份、短路顺序与嵌套比较保留；派生tuple继续采用既有协议路径。
同次CP/JIT与NativeAOT删除输入搬迁用例为`aot_exact_tuple_comparison`。

### 4.24 受控的原生文本接口不统一托管标准流身份

仅在 `native-text-abi` 特性构建且显式 `--native --experimental-native-text-abi` 时，
`io.TextIOWrapper` 来自真 C 类型，派生类的直接基类具有该身份。托管标准流仍由
`PyTextStreamIdentity` 表示；`type(sys.stdout) is io.TextIOWrapper` 和
`sys.stdout.__class__ is io.TextIOWrapper` 都为假，非 CPython 等价，不能把托管对象
假装成具有 C 实例布局的对象。参见 `tests/validation/typed_io_layout/limitations.py`。
只有 `codecs.lookup("utf-8")` 的引导缓存被授权；其他拼写及冷查找显式拒绝。
本门不认证任意编码器、流和代理，不改变默认路线。

### 4.24.1 默认原生 I/O 的类级声明合同

原生 `io.TextIOWrapper`、`StringIO`、`BytesIO` 按真实驻留对象建立物理
`__bases__`/`__mro__`，与 `io.TextIOBase`、`BufferedIOBase`、`IOBase`
的虚拟注册边分开；实际物理祖先不冒充虚拟 ABC。编译器已延后发布的单基类声明可保留
TextIOWrapper 的真实基身份及继承链。类体的实际普通函数、纯实值属性和类级身份读取
可用；未认证的描述符回调、类字典反射、实例构造、原生描述符借用、继承布局装饰以及
混合布局仍明确拒绝。任何此类对象分配都不能退回普通 PyInstance，也不模拟 GC 或
CPython 的析构时点。未实现的流构造仍按能力边界拒绝，不把仅声明算成流协议通过。

### 4.25 原生 itertools.tee 的游标边界

非零份数时依 CPython 3.12.13 先取原迭代器，再对结果取一次迭代器；两次
`__iter__` 的副作用均可见。只在真实 `_tee` 上扁平化，返回新游标，不调用用户
`__copy__`。同位置的成功值按身份共享，异常和耗尽不进缓冲；前沿重入报错，
已发布的值仍可读取。缓冲按 57 项分段，依据固定版本的弱引用观察，不推及其他版本。
只由慢游标向前持有尚未消费的段；回收遵循托管可达性，不承诺引用计数或析构时刻。

位置构造、浅复制和普通用户迭代器见 `tests/e2e/phase3/m3_6_itertools_tee*.py`。
不涵盖私有序列化状态、深复制、跨线程共享、外部迭代器适配和 Python 弱引用 API；
游标数受托管数组容量限制。`tests/validation/itertools_tee` 只测已核验的原函数区间
及协议与旧用例，不代表整个第三方包通过。先 `from ... import` 后再定义同名类时，
较早的构造调用仍可能误读尚未就绪的类绑定；旧 `starmap` 同样可触发，见
`tests/validation/itertools_tee/rebind_pending.py`，不计入本次通过项。

### 4.26 未再次装饰的数据类直接子类

纯原生模式下，已完成的可变、无槽根数据类可作为普通类的唯一直接基类。
子类不重新生成方法或字段：基类是定义处读取的实际对象，子类实例保留自己的类型；
生成的初始化方法、字段映射、repr 和比较按实际继承关系运行，子类注解不增加构造参数。
同模块和导入基类分别回归。全部字段参与 init 时，继承的原始初始化方法按字段顺序逐实例调用
缺参工厂；显式值不调用工厂，异常终止后续工厂，含工厂的类不进入直接写槽快路径。
只接受原生装饰器生成、无 post-init 的原根构造；冻结、孙类、再次装饰、自定义布局、类创建钩子和外部 provider 不在
本合同内。固定槽数据类与实验模板沿用各自入口。本合同不代表支持完整第三方项目。

## 5. 模块与入口

- 顶层语句按顺序组成隐式 `main`，入口模块名为 `__main__`；模块顶层代码编译成独立的初始化函数，由运行时导入机制触发，**编译期不执行副作用**。
- 顶层定义的变量是**模块级槽位**（M2.7）：模块顶层代码与函数体读写同一份存储；函数里的 `global` 声明不是必需，但声明后名字解析仍落到模块命名空间。
- 模块变量类型由顶层赋值提示保守推断；入口整体降级为动态执行时，槽位也统一装箱，避免 BigInteger 等值写回静态槽位。
- 模块搜索顺序：入口文件所在目录 → 命令行 `-I/--search-path` 给出的额外根（按给定顺序）。编译期只加载可达模块；未登记的模块名在运行时抛 `ModuleNotFoundError`。
- 普通包按 `__init__.py` 初始化；相对导入在 HIR 换算成绝对模块名。导入点分模块时先初始化父包（`a.b.c` → `a` → `a.b`），成功后把子模块挂到父包属性上。
- 导入前先登记「初始化中」的模块对象，循环导入能看到部分初始化状态；重复导入复用同一对象；初始化失败移除失败模块条目，已成功依赖保留。 同一原生源码域的 `from pkg import child` 可在重入时返回真实半成品，但只由外层初始化成功时挂接，不提前写入父包。此修复不改已有父属性、解释器桥接与完成后的缓存命中行为。
- 模块体直属 `from x import *` 仅支持默认原生同图的 Legacy 用户源码叶子或下面的纯导入包。来源、目标和普通父包都须通过编译期身份检查。叶子来源有字面量 `__all__` 列表或元组时，运行期核对项目、顺序和重复次数，包括显式私名；无 `__all__` 时只接受已证明绑定的直线导出，排除下划线开头的名字。
- 在语句处初始化一次，逐项活读后写入目标原生槽；叶子缺少显式成员抛 `AttributeError`，已写前缀保留，不走子模块回退。空序列仍初始化。未证明的静态形状、模块体间接位置、内建或静态定义冲突等报 `E0100`；运行期改变导出形状、来源仍在初始化、`__getattr__` 或相对包名变化等报 `NotImplementedError`。不支持包的 fromlist 扩展、自定义 import hook、namespace package 与热重载。回归入口：`tests/e2e/phase2/m2_7_star_leaf.py`。

- 隐式导出包须无 `__all__`，包体仅可含可选文档字符串和直属 `from` 语句，内部星号只读字面量 `__all__` 叶子或已认证的直系纯导入子包。子包导出的公开键按当时的首次发布顺序写入父包，不会因为后来挂接或重绑定而追溯修改父包。编译图仅预留同图直系子模块等候选槽；初始化时由真实模块 setter 记录公开名字首次写入顺序，覆盖不移动顺位。未挂接的候选不触发导入，也不覆盖目标已有值。额外动态键、冒名或未初始化的模块、路径被改写等在发布前拒绝。此路径不实现通用 `globals()` / 模块字典或任意包星号依赖图。回归：`tests/e2e/phase2/m2_7_star_facade.py`、`tests/e2e/phase2/m2_7_star_nested.py`。

- 普通同包源码模块的直属星号导入，可以覆盖先前已绑定的同名无别名导入，但仅限两边经同样的 `import name` 或 `from .peer import name` 形态声明的普通名字。重名不证明值相同：每条语句按原顺序读取真实叶子并更新模块槽，对这些名字撤销静态异常身份。基类、装饰器、额外写入、条件别名及带 `__all__` 的来源不在此准入内；不支持的导入钩子和 `reload` 仍拒绝。
- 已认证的隐式包从直系隐式子包星号导入后，可对其中的普通名做一次绝对、无别名的单名自导入。两次写同一个动态模块槽；语句执行时先读现有属性，不因有同名子模块就提前加载。首次成功初始化子模块后才挂接新对象，失败或直接命中已缓存子模块均不强制重挂。逆序、重复自读、多名、别名及其它来源的冲突不在此准入内。回归：`tests/e2e/phase2/m2_7_star_self.py`。

- 显式导出包可以在可选文档字符串和一组直属 `from` 语句后，用一次列表或元组字面量赋值 `__all__`。仅筛选由同图直系来源导入的公开普通名，内部星号须来自已认证的显式来源。每次执行按当前普通名单的顺序和重复次数读取活值，允许重排、改变重复次数，但不改变成员集合。不自动导出已挂接子模块或未列出的导入。属性缺失可能触发包的 fromlist 扩展，故与普通叶子不同：缺项、名单集合改变或出现未认证来源均在写目标前拒绝，不自动加载子模块。回归：`tests/e2e/phase2/m2_7_star_named.py`。

- 纯导入包星号目标中的 all、any、sum、min、max 槽仅在裸名未绑定时查询默认内建字典。已绑定的 None、零值和子模块优先；未绑定不向模块属性发布内建值。替换默认内建字典、覆盖静态声明或其它导入仍拒绝。显式包名单仍不开放内建名。回归：tests/e2e/phase2/m2_7_star_builtin.py。

- **有序实例星号（显式原生 JIT）**：`--experimental-instance-star-plan` 可选定来源和一个非元数据私键，顺序取自源码。命名先行时，从倒数第二个直系来源先执行 `from .issuer import _key`，紧接着执行 `from .issuer import *`。登记时不执行正文；首次命名导入在该语句处初始化来源，成功后才挂接来源并发布该键。星号复用同一实例和字典，核对键的对象身份后再按插入顺序逐项活读公开值。最后一个直系读者可在本次冷加载中从尚未完成的父包读一次该键。
- `PublishedInstanceStarTests` 实测：来源初始化抛错时原异常类型与消息向外传递，移除失败的来源和父包缓存；来源已完成后缺键或改绑被拒，不撤销该来源，也不提前复制公开键。父包重试不重挂已缓存的子模块，已完成的读者仍保留原引用。命名先行仅限父包无预写、无候选模块且无可选来源的闭图；不回退到同名子模块、`__getattr__` 或 provider，不开放通用循环导入、命名空间包或 AOT。`tests/validation/instance_star/named_first.py` 验证独立样例，不代表 pyparsing 整包通过。默认模式和旧顺序的准入不变。

### 5.1 `with` 的展开

`with ctx as x: body` 在 HIR 去糖为：

```text
mgr = ctx
enter = context_method(mgr, "__enter__")
exit = context_method(mgr, "__exit__")
value = enter()
x = value
handled = False
try:
    body
except BaseException as exc:
    handled = True
    if not exit(type(exc), exc, None):
        raise
finally:
    if not handled:
        exit(None, None, None)
```

多上下文按源码顺序嵌套，外层 `try` 包住内层的 `__enter__`；`finally` 状态机保证
正常落下、`return`、`break`、`continue` 与异常路径都只调用一次 `__exit__`。
`__exit__` 返回真值抑制异常；清理时再次抛出会替换原异常（与 CPython 一致）。

`context_method` 按类型解析并绑定，先获取 enter、再获取 exit、最后调用 enter。
普通类继承方法和 property、已有原生上下文均走此入口；实例字段及 `__getattr__` 不参与查找。
显式 `cm.__enter__()` 继续采用普通属性协议。D008 已修复，差分见
`tests/cases/resources_as_file/protocol`；异常 traceback 参数仍沿现有 None 边界。

## 6. 兼容范围与性能实现

Phase 2 优先动态核心、容器、普通类、异常、模块与 `with`；Phase 3 增加闭包、生成器、推导式、装饰器和标准库。完整协程生态、元类、任意描述符、多重继承、内建容器继承和解释器内部观测暂缓，Phase 5 汇总清单，不承诺最终全部补齐。

保留求值顺序、异常传播、可变别名、普通对象身份和容器行为的优化可默认采用。低影响偏差经 ADR 接受并公开登记后，也可选高性能默认实现。固定宽度整数、可观察的值拷贝、浮点重排等影响常用结果的扩展由用户显式选择；这些扩展目前尚未实现。refcount 与 GC 时机属于已接受架构边界，不代表其它差异也可省略。

原生扩展回调的临时包装还有可观察的类型边界：提早持有构造阶段的包装，可能使扩展在
完成构造后继续返回旧包装。显式 stock 模块命名空间现在对合格的固定位置回调按读物化；
未读的槽不增加引用，逃逸值使用通常的 owned 生命周期。实际
[Cocoa 菜单回归](../tests/general_projects/github_large/explorerpro_qt_wrapper_probe.py)
已通过三种发布搬迁；读取后的对象仍不承诺即时析构，旧 ABI、关键字与变长调用保持原行为。
见 [ADR-0244](adr/0244-deferred-provider-callback-arguments.md)。

动态运算 / 方法调用使用**有界 PIC**（[ADR-0012](adr/0012-bounded-dynamic-pic.md)）：每个调用点最多四条形状，全局站点数有上限；未命中完整走通用路径。类属性替换、实例属性增删会让方法缓存失效，模块属性不缓存。`RYUPY_PIC=0` 可整体关闭，用于 A/B 对照。

M2.11 在不改变「动态值 = 装箱 object」的前提下消除了大部分固定分配（[ADR-0013](adr/0013-dynamic-hot-path-allocations.md)）：纯位置小参数调用复用调用点数组，thunk 对参数个数正确的调用直接取参，`long` 数值字面量装箱一次后进入静态字段，实例属性改为按类槽位存放并由属性 PIC 直接读写，方法不调用 `super()` 时跳过上下文维护。未命中仍然回到同一套通用路径。

原生、桥接和带偏差结果分别登记。单个 e2e 用例只能证明其覆盖范围，不能证明常见项目或整个标准库已经可用。

### 生成器当前原生范围（M3.2）

调用生成器函数只绑定参数并创建状态，不执行函数体；即使 yield 不可达也返回生成器。
每次 next 恢复局部、临时量、循环迭代器和共享 cell 引用，yield None 与正常耗尽分离。
完成或异常后永久耗尽并释放保存引用；重入抛 ValueError，意外逃逸的 StopIteration 转 RuntimeError 并保留原因。
每次恢复独立登记 / 清理 traceback，暂停不会把调用栈留在线程状态里。
支持语句 / 表达式yield、send、return value、现代单参throw、close、yield from及try/except/finally/with跨暂停清理；
生成器内零参super仍报E0100（尚未保存方法上下文），旧式throw(type,value,tb)明确TypeError。
表达式 yield 的结果为 send 实参，next / send(None) 接收 None；新建生成器拒绝非 None send 且不启动。
闭合生成器 send 任意值均耗尽，重入仍抛 ValueError；send 恰好接受一个位置参数。
lambda 中的 yield 也创建生成器；默认值在外层执行，复合表达式先前求值结果保存到帧。
推导式内部不允许 yield；最左 iterable 属于外层，允许外层生成器在此暂停。
完成值由触发首次结束的 next 以 StopIteration.value 暴露，args 保留非 None 终值作为单个原对象；
异常构造不提前调用终值 __str__，仅实际格式化时读取最新内容。
再次耗尽为 None / 空 args。for、list、next(default) 消费结束时不缓存终值，之后 next 不会再次领取。
此处不表示一般 StopIteration(...) 构造已完整支持；通用异常构造 ABI 的无参 / 显式 None / 多参保真仍待补齐。
现代throw接受异常实例或类型；新建throw不执行函数体，已关闭throw直接抛参数异常。close新建不执行body，
暂停后注入GeneratorExit并运行清理；若仍yield则RuntimeError但保留新暂停点。自动GC触发close不承诺（D001）。
yield from逐项转发next/send/throw/close，消费委托StopIteration.value；自定义迭代器终值不经MoveNext吞掉。
显式StopIteration单参也保留原对象和延迟str；无参/显式None及多参构造差异仍单列待做。
异常上下文用每生成器节点链保存，暂停后恢复调用者；普通运行时错误在Retry清栈前挂context并保存原traceback。
状态机首版保存全部局部，存在装箱与数组读写代价，尚无性能收益测量，见 ADR-0017。

属性 / 下标增量赋值现保存原对象、索引或切片，再读取旧值、求RHS、原地运算并写回；
RHS重绑定或暂停不改变写回位置，写回失败也不撤销已发生的原地修改。property setter本身仍未支持。
字典字面量现支持yield：按固定CPython 3.12基线，≤15对先按key/value顺序求全部表达式再插入，
16–17对逐对求值插入；故小字典后值异常前不hash，16–17对首hash异常则阻止后续求值。
超过17对的全标量字面量键继续直接插入；动态键在每对key/value各求值一次后，
由运行时精确检查真实int/bool/str/float/None值（含CLR BigInteger），再插入尚未公开的字典。
非标量键（包括tuple、bytes、用户对象）在hash/eq/repr之前明确NotImplementedError；
用户键的分块缓存hash合并仍未实现。原E0100范围收窄为运行时守卫，不为无用户回调的
标量键模拟CPython内部临时字典；不改变<=17项及字典`**`的既有边界。
暂停调用现支持`*`位置实参：多个位置项时逐个star立即展开快照，唯一位置项为star时
保留源至关键字准备结束后的最终调用才展开；位置组先于关键字组求值，无论源码关键字写在何处。
当前还对带`**`展开的调用实参内yield报E0100，映射快照/重复键时序留待独立竖切。
可以先把 yield 的接收值赋给局部，再进行这些操作；不把该限制冒称完整表达式兼容。

tuple / set 星号展开现支持暂停和普通路径：tuple从构建列表冻结为tuple；set首star前先求全部前缀元素再建set，后续逐元素插入。
普通iterable的set展开交错next与hash，不先物化列表。若源本身是set/frozenset且包含用户实例/用户异常
（含tuple/frozenset嵌套），缓存hash复制尚未实现，提前抛NotImplementedError而不重新运行用户hash。

支持的暂停调用现已在参数求值前绑定目标：函数/普通类对象保存到临时局部，方法立即取属性。
property和缺属性错误在参数yield前发生；非callable属性在参数求完后才报TypeError。
内建方法绑定固定接收者和类型静态入口，参数恢复后先校验支持的arity再执行副作用。
ADR0070 将 list.clear/pop/reverse/copy 的直接/PIC、保存和暂停路径统一为关键字优先的窄绑定：
实参完整求值后拒绝错误数量，失败不执行容器正文，仍保实参自身副作用。14项C#、3项真实应用和1项结构及完整门禁已通过；未测性能。
其它方法维持既有路径；ADR0070 当时保留的 pop 用户 __index__ 与宽整数索引旧债，
后由 ADR0071 窄切接线：绑定后只转换一次，转换先于空表、按回调后当前长度在 long 域判界；
失败不截断删除或物化数值背板，用户回调副作用保留。三个新应用、新7项C#及1项结构和完整门禁通过。
返回 bool 的弃用警告及真实 int 子类未闭，不宣称全部索引消费者完成。
旧静态dataclass暂停构造专用ABI仍报E0305；M3.6默认动态dataclass走普通类绑定/调用。int/float/str/type/异常及bool/bytes/bytearray的暂停构造
目前仅接受单位置参数，super暂停调用仍拒绝，未宣称完整内建构造签名支持。

### 用户 hash 返回与整数值 hash

ADR0072 候选严格区分：用户 __hash__ 返回实际整数，fits-i64保原值但-1→-2，超界才按整数hash归约；
整数自身hash始终按2^61−1有符号归约并规范-1，等值整数double复用同规则。常用long增边界/哨兵分支，
宽值才取模，不宣零成本；非整数double/随机化/空表有效键调用次数不扩。新11项C#、3项真实应用及完整门禁通过；没有性能测量。

托管用户槽返回外部整数时，仅当前 provider 可读取自己持有的真实整数（含子类）。
按原解释器的哈希宽度处理，超界走内建整数槽；不执行返回值的 `__int__`、`__index__`
或 `__hash__`，不替换代理。此合同不提供原生 `class C(int)` 构造、复制或序列化支持。

### Unicode内建的表示边界

2026-11-17核心表示已修复D009的独立代理拼接：`ord(chr(0xD800)+chr(0xDC00))`
按两个码点报TypeError，旧最小输入`m3_builtins_surrogate_pair.py`已差分通过并转正。
字面量、核心索引/切片/迭代、比较/键、拼接/重复和对象桥共同保留码点边界；方法新建
结果逐项迁移，`m3_8_surrogate_replace_pending.py`记录replace结果传播的剩余差异。
历史D009专项的原验收范围继续保留，完整方法生态见ADR-0235。

### 4.9 装饰器与元数据（M3.3）

装饰器表达式按源码顺序先求值，随后默认值/函数创建或基类/类体执行，最后逆序应用；
只有全部成功才替换公开绑定。跨模块读取同一最终结果，不能按原函数/类静态直达。
函数 __name__/__doc__/__annotations__ 和用户属性字典可读写；包装不自动复制元数据。
M3.6 注解保存定义时的真实对象，functools.wraps 已开放限定元数据复制；完整反射仍未完成。
M3.3 曾仅对混合装饰器 dataclass 使用动态 PyInstance；M3.6 默认统一为该引用表示，
字段、frozen 与身份遵守装饰顺序，并扩展默认值/factory 与限定字段对象（见 stdlib-metadata.md）。property的
getter/setter/deleter复制描述符；classmethod绑定实际访问类。详细边界见
[ADR-0027](adr/0027-definition-time-decorators.md)。

### 系统、流与路径（M3.4）

当前原生 API 与参数范围见 [stdlib-system.md](stdlib-system.md)，设计见 ADR-0028。
标准流可替换；print 捕获单次目标，flush 的真值转换先于任何写入；input 只去末尾 LF。
正常退出和 SystemExit 都尝试刷新当前 stdout/stderr；一个目标失败不跳过另一个，
失败退出 120，不自动 close 用户重绑定流，不保证 CPython finalization 的重复刷新次数。
文本 cookie、编码、换行和关闭后错误有差分；显式 with/close 清理不依赖 GC。
sys.path为受控只读视图；sys.modules仅准入ADR0131的受限新模块别名，不是可写dict。不支持动态import hook；环境与模块keys/items仍为快照。
Path.absolute 保留 ..，os.path.abspath 归一化；POSIX 实机验证与 Windows 限定入口测试分开记录。Windows os.path.dirname/join 支持普通盘符相对、根重置与 UNC 词法规则；设备命名空间、需要非 ASCII 盘符/UNC 大小写等价判断的 join 明确未支持。basename/split/splitext/normpath/abspath 仍保原 Windows 拒绝，不视为完整 ntpath。
Windows 实机文件行为与 C-long 退出边界未验收，不能宣称跨平台完整兼容。
io.UnsupportedOperation 已通过 CLR 主树、Python 额外父边及原位 typed catch 展开，支持
OSError/ValueError 两父捕获；无参/单参构造、既有流能力错误和内存流 fileno 的准确范围见
[io-unsupported-operation.md](io-unsupported-operation.md)，该增量修订 ADR-0028 的旧边界，见 ADR-0031。
完整文件描述符、编码错误策略、复杂 glob 等长尾仍未支持；StringIO 非零相对定位仍为普通 OSError。
文本逐码点实现优先语义，未声称性能提升。
M3.4 当时发现正整数字面量仅支持到 u64::MAX；M3.7 已扩展到下文有界 BigInt token 路径。int(十进制字符串) 也可创建更大整数，
不把后者的运行时 BigInteger 能力误写成任意大小源码整数字面量支持。

### 数值、JSON 与正则（M3.5）

原生声明范围见 [stdlib-numeric.md](stdlib-numeric.md) 与 ADR-0029，不代表完整模块。
math显式适配域/溢出/NaN和数值协议，宿主libm有限结果按容差验收；time单调时钟无固定锚点承诺。
JSON保留大整数/插入顺序/hook，dump按块读取当前write，编码失败保留已写前缀；
源码码点错误位置与真实ValueError子类分开于宿主UTF16位置。自定义cls/真值flag与bytes surrogatepass
仍有明确拒绝及独立pending；深度256与默认4300位十进制转换是公开容量边界。
仅以 MSBuild 显式设置 RyuPyNativeCodecFile=true 的独立 Runtime 实验增加原生 codecs.open；
默认仍只有 BOM 常量，未开启 Rust 发布或任意 Python、环境变量运行期切换。不同于 CP，
未知编码和所有未认证参数先拒绝，不能先创建或截断目标。仅支持原生标准绑定下的精确字符串
文件名，r/rb/w/wb、默认缓冲、显式 UTF-8/utf8/utf_8/u8（大小写不敏感）和 strict，写另支持
xmlcharrefreplace；保留 CR/LF。read() 沿用底层一次读取全部剩余内容的内存限制，显式正 size 上限 1 MiB，
按码点返回，可多次请求同样的字节上限，跨调用保留未完成序列与多余字符。编码失败前不
提交该项，底层 I/O 失败不提供回滚。stream 是可直接 seek 的原二进制流，不重置解码余量；
关闭后 __enter__ 仍返回包装器。拒绝模块动态覆盖和非标准绑定，未实现原生模块 __dict__。
包装器 seek、迭代、混合模式、注册表、读写器反射及通用
操作系统错误文字不在合同内；不代表完整 codecs 或标准输出流支持。
re只接收经过Python子集解析的模式，Unicode分类固定3.12.13/Unicode15，不采用.NET默认分类/组编号。
模块和普通 Pattern 的文本匹配、查找、拆分及替换允许以原生 str 子类作 subject。
按真实布局读载体，不调用用户 __str__；Match.string（包括替换回调）保留原对象，命中组、
拆分文本和替换结果是精确 str。不扩大 pattern、替换模板和回调返回值、escape、Scanner 或
provider 的范围。子类输入若含有边界旁表标记的相邻独立代理码点则明确拒绝。
CPython 3.9.25 组引用替换与 Match.expand 可调用 subject[:0]，3.12.13 未观察到该调用；
本切仅支持两者一致的默认下标布局，已有类发布和修改守卫禁止自定义 __getitem__。
空匹配后同位置非空重试、回调None空替换、达到count立即停止均有回归；
模式长度/译后体积/嵌套256/单次匹配2秒保护与64项缓存见API表，未支持语法明确拒绝。
不可变 bytes 域已接现有匹配、捕获、替换及 escape API，40专项与四应用通过、正常完整门禁通过；身份、ASCII、模板两阶段拼接及可变输入边界见 ADR-0080，不代表完整 re 或项目兼容。
条件组候选支持闭合ASCII编号/名字及数字前向，保持捕获参与/回溯、组号和既有消费者；开放捕获、text非ASCII条件token及极长数字条件仍明确NI。后端差异与编译期成本见ADR0082；283专项、3应用及正常完整门禁已验，不代表项目通过。
模块异常导出只读，实际用于typed handler的稳定import/from别名禁止跨模块改写；
本地同名源码及用户同名异常不会误认。普通模块/函数的有限动态except已接入Name、Name起点属性链和tuple表达式：目标在异常后轮到时读取，混合链全部动态分派，按真实类身份而非名字匹配。目标失败跳出本try，恢复context并清理选中的as绑定；纯static路径不变。动态函数在该异常链及共享后继可能多出LoadChecked，包含正常落下路径，不能声称零热成本。Call/Subscript等表达式、新动态生成器域及静态nested tuple旧偏差仍未闭；模块/普通local删除旧域不因此支持。8运行时专项、编译8项、结构1项和四应用复验已过，正常完整门禁1466C#/228CP/202e2e+30原ignored通过，见[ADR0085](adr/0085-dynamic-except-dispatch.md)。
repr补不可打印控制/分隔符与孤立代理项转义，不把日志中的控制字符当作可打印文本直接写出。

### 容器工具、函数工具与类型元数据（M3.6）

逐 API 范围见 [容器工具](stdlib-collections.md)、[函数工具](stdlib-functional.md)、
[数据类与元数据](stdlib-metadata.md)，设计及性能见 ADR-0030。
原生 dict 子类包装参与 ** 展开、JSON 与复制；可变容器不能作为 hash 键。
缓存保存强引用并按容量淘汰，partial 与方法描述符严格区分；contextmanager 的装饰器路径
同样保存异常处理上下文。显式 cause 不复制原异常，from None 仅抑制报告链而保留 context。
默认数据类统一保留 Python 类与实例身份，属性修改或 init 替换使构造计划重新检查/回退；
不会为保留旧静态速度而忽略生成 eq、factory、property 或 frozen 错误。
类型元数据不等于运行时类型检查；Protocol、TypeVar 与完整前向引用仍未实现；NamedTuple 有限真实范围见本文后节。
普通类隐式 hash 槽有限候选见 ADR0066；Hashable 的 ABC 结构判定/缓存仍独立 pending，不用内部容器预筛冒充 ABC 正确性。

### 源码模块之间的普通运行时基类

`from package import Base as Alias; class Child(Alias)` 与 `class Child(module.Base)`
在定义位置读取实际绑定，并由普通类守卫检查完整单继承祖先链，不传播跨模块
`ClassId`，也不以导入名猜测类型。别名/模块属性改绑为另一个普通用户类时继承新值；
`from` 旧绑定继续保留原类对象。类装饰器表达式、基类表达式、类体、逆序装饰应用按
既有定义顺序执行；仅全部成功后发布最终公开绑定，失败保留旧绑定及已发生的副作用。
本地继续派生运行时基类的类，也保留动态公开槽和真实基类检查。

首切仅开放已解析模块槽名字或属性基类表达式，普通类保持 `PyClass/PyInstance`
动态表示；直接工厂调用基类、多重继承和类关键字/自定义元类仍未实现。
运行时守卫不调用用户 `hash/eq/repr`，按引用身份检查祖先；非普通值、内建类型、
异常类、Enum、dataclass，以及需要专用入口的原生类均在类体前明确
`NotImplementedError`。已验证的原生 TestCase/Enum 和静态异常类入口保持原能力。
这不是模拟所有 CPython 元类失败时序：例如整数基对象可让 CPython 先执行类体、
最终构造再失败，该路径独立 pending，不冒称原生兼容。

成本是每个类定义一次 O(继承深度) 守卫与引用身份集合分配、以及运行时公开绑定；
没有给每次实例构造/字段读写增加守卫，不宣称比静态定义路径更快。
验收：`m3_7_runtime_bases.py` 与源码 fixtures、`runtime_bases` driver、
`PyRuntimeBasesTests`；特殊基类和非类元类时序各有独立 pending 正例。

### 函数内导入和局部注解目标

静态 import 可在函数/方法/生成器实际执行位置发生，局部、global、nonlocal 和捕获 cell
保留绑定身份；失败不覆盖旧值，from 多项按前缀逐项完成。依赖图发现不是初始化，
AOT 仍要求未调用函数的静态依赖源码可编译。动态导入和星号导入仍未开放；
函数内仅直属、先于handler且无重绑/cell的已证原生异常别名可静态catch，非任意动态异常表达式。完整边界见 [function-imports.md](function-imports.md)。
函数内属性/下标注解不求值，右值和目标求值/写入仍执行；注解中 yield 的符号判定
保留，未支持绑定语法不静默忽略。详见 [annotation-targets.md](annotation-targets.md)。

### 大整数字面量与旧异常别名

大整数 token 在 HIR 有界正规化，复用 MIR BigInt 常量池与运行时解析 ABI；全部进制
限制为 4300 个有效十进制位，超界明确 E0100，不声称 CPython 所有进制的无限容量。
不能证明参数默认值适合静态槽时仅降级所属函数，小整数安全路径保留；
详见 [integer-literals.md](integer-literals.md)。
IOError、EnvironmentError 规范化为同一个 OSError 类对象，直接构造、catch、
用户派生和生成器注入匹配复用原路径；局部绑定仍优先。一等 OSError 类对象调用
尚未实现，原新增验收保存在独立 `m3_7_oserror_firstclass_pending.py`，不冒称完成。


### TypedDict total-only 与 Ellipsis

TypedDict 类定义的有限专用入口仍求真实基值，不删 TYPE_CHECKING 分支；单父合并
字段与 total 只影响本类声明，运行时调用返回 dict 而非校验值类型。
Required/NotRequired、前向引用、非简单注解目标及复杂元类保持明确未支持，
详见 [TypedDict API](typing-typed-dict.md)。
Ellipsis 为真实单例，源码 `...` 不受用户重绑同名内建名字影响，
`typing.Tuple[T, ...]` 保参数身份；同名模块槽保 Dynamic 以支持未绑定时的窄单例回退。
其它内建模块槽回退仍未实现，不能据此宣称完整动态名称查找。


### 普通类体条件与已知字符串属性

普通类体 if/elif/else 在定义位置执行，可能绑定名字仅在 own 字典缺失时才求模块/内建
回退；方法仍不捕获类命名空间。所有分支的注解语法先触发空字典初始化，未执行声明
不写字段；普通含条件类的后置dataclass按实际注解dict工作，不用静态union字段。
特殊Enum/TypedDict/显式dataclass条件仍诊断，详见 [类体条件](class-body-conditions.md)。
已知Str的属性读取交已有动态协议，不再因静态接收者类型误拒split/upper等；当前
函数粒度策略会降所属函数，不改变独立数值函数，详见 [字符串属性](string-attributes.md)。


### 模块属性删除的既有边界

编译模块的属性写入支持现有公开槽与动态属性；`del module.name` 尚无对应
删除协议入口，当前抛 AttributeError。M3.9 叶调用特化验证用优化前保存 CLI
与新候选确认同一缺口；完整删除后旧函数别名仍应可调用的期望保留在
`tests/cases/optimization/leaf_identity_deletion`（pending），不计入特化正确性通过。


### object 基础实例与既有富比较边界

ADR0049历史首切只补真实canonical object及无字典基础实例、有限单继承根关系；当时尚未分派用户__new__，显式object.__new__(用户类)也未实现。后续ADR0050的有限普通构造已随打包批次进入main，当前行为以下段为准。全局比较ABI的bool返回
及!=取反旧债保留完整CP正期待为ignored，不因sentinel基础比较通过宣称任意富比较完成。
详见[ADR-0049](adr/0049-base-object-identity.md)，验收状态以该文档实际记录为准。


### 普通构造协议与槽历史限制

ADR0049的object基础实例已独立验收；后续[ADR0050](adr/0050-ordinary-construction-protocol.md)
已处理普通单继承new/init并进入main，不能把A历史拒绝当B最终行为。按实际返回类选择init，
foreign返回跳过；special布局customnew、finalized类own new删除/late根槽重设明确拒，
不模拟CP槽生命周期。完整合法CP历史正例留pending；全局富比较bool ABI旧债仍未修。


### int 构造签名与文本进制（本地候选）

`int()`、单参数数值转换、str/bytes/bytearray文本及显式base共用实际绑定和严格解析。
除固定单普通位置数值参数外，参数全部按普通调用求值/展开后检查，不丢base或错误调用的副作用。
支持base0或2至36、前缀/符号/严格下划线、Unicode十进制数字；bytes不作UTF8数字转换。
显式base的`__index__`先于读取文本，普通对象无base先`__int__`再`__index__`。
非2幂进制固定4300位，尚无sys阈值设置；2幂线性位打包，无额外人工bit上限。

弃用`__trunc__`、协议返回bool所需warning和无base memoryview解析仍明确NotImplementedError，
[原CP正例](../tests/fixtures/int_constructor/deprecated_protocols.py.pending)保留，不计通过。
直接bool及base=False不属于上述弃用路径。完整int子类/构造元数据、其它构造器签名不在本切。
静态float转I64宽度旧边界未扩大，详见[ADR0053](adr/0053-int-constructor-binding.md)。

错误链测试另暴露旧异常快照差异：函数内部抛出并就地捕获的异常可能提前带入尚未传播的外层caller帧。
[完整原CP期望](../tests/fixtures/int_constructor/nested_context_frames.py.pending)保留；本切不修改全局traceback。
int的模块级context→函数调用错误仍逐项核完整帧和链顺序，不能以新case通过冒称该旧差异已修。


### abs 调用形态（本地候选）

只有固定一个普通位置参数保原数值转换快路；零参、多参、关键字及星号完整求值/展开后绑定。
成功绑定才调用一次`__abs__`，返回任意对象身份不改；abs自身绑定及badoperand错误记录调用现场。
通用调用层未加EH或name检查，无效星号展开的既有现场边界保完整pending，不冒全调用栈修复。
详见[ADR0054](adr/0054-abs-call-binding.md)，不是新项目或性能结果。


### float 有限构造（本地候选）

只接受零或一个位置参数；额外参数、关键字和星号完整求值/展开后绑定。保单数值静态快路，冷对象按类型级`__float__`、缺失才`__index__`顺序转换，错误返回或抛错不后退。exact double动态转换与协议double结果保身份，文本先完整验证再CLR舍入，str固定Unicode15、bytes/bytearray仅ASCII语法，float不受int的4300位限制。原生数值子类/弃用警告和memoryview等buffer长尾仍明确未支持并保CP正期望。见[ADR0055](adr/0055-float-constructor-binding.md)，未宣称全静态身份、项目或性能验收。


### bool 与长度真值（隔离候选）

零或一个位置参数完整绑定后才求真值；普通实例先`__bool__`，缺失才`__len__`，后者可通过结果对象的`__index__`取得长度。负长度先ValueError，正向超过64位上界才OverflowError。共享冷路径影响条件/not/and/or等，primitive/container与数值静态条件不改；独立len()和其它native对象真值能力不据此宣称完成。索引弃用警告与通用展开帧保原pending。见[ADR0056](adr/0056-bool-binding-and-length-truth.md)。


### 显式文件包资源（本地候选）

`build/run --include-module NAME` 只把实际源码模块及父包纳入编译图，初始化仍由正常Import触发，包含不等于复制数据。新选项暂限ASCII点分标识符，旧源码Unicode导入不收窄。`importlib.resources.files(anchor)`首切仅实际登记的文件包：字符串先正常导入，模块对象按不可变注册位置返回现有Path，不由可改`__file__`或cwd猜目录。JIT使用源码根；AOT仅显式选中资源锚点可用，未选不回退源目录。`--resources`仍AOT-only。

非包锚点、默认caller、弃用package关键字warning及其它loader长尾明确未实现；显式spec/loader覆盖也拒绝，完整CP正期待保pending。目录/IO沿现有Path语义，不引入新的资源沙箱。见[ADR0057](adr/0057-explicit-package-resources.md)，不等于完整importlib、pyfiglet、AOT项目或性能验收。


### importlib.resources.as_file 文件系统 Path

`as_file(Path)` 不检查路径存在性；进入保持对象身份，目录及缺失路径原样进入，读取错误沿 Path IO 抛出。退出保留原资源、传播原异常；重复进入报 AttributeError，正常及重复退出返回 False。首次进入依次删除公开 args/kwds/func；gen 与实例字典保存真实可写状态。绑定方法保持 self 和共享函数身份，相等/hash 与字典键行为按两者身份计算。

具有 is_dir 的其它资源载体明确报 NotImplementedError，int/str/None 报缺少 is_dir 的 AttributeError。zip、自定义 Traversable 和完整 singledispatch 待实现。with 与装饰器通过统一类型槽查找，忽略实例 enter/exit 覆盖；装饰器每次调用通过普通属性读取 `_recreate_cm`，保留替换入口的副作用、异常及返回上下文。见 [ADR0170](adr/0170-filesystem-as-file-context.md)。

### shutil 通用流复制（本地候选）

`copyfileobj(fsrc, fdst, length=0)` 绑定后求length真值一次，假值使用模块当前COPY_BUFSIZE；
先缓存read再缓存write，逐轮read/求真值/write原对象，忽略write返回，负length和短读不改变
循环规则。不自动flush/close/seek或回滚已写数据，用户回调异常沿既有协议传播。
尚不提供copy/copyfile/copymode等路径复制API，不能以导入成功代表完整shutil或pyfiglet通过。
本地专项与完整门禁通过，尚未发布，详见[ADR0058](adr/0058-shutil-copyfileobj.md)。


### zipfile 尾记录识别（本地候选）

`is_zipfile` 仅按固定CP3.12.13识别EOCD/可选ZIP64，不验证中央目录、成员、CRC或解压，
True不保证ZipFile可打开。借入流位置会改变且不关闭，自开路径流自行关闭；只吞指定
OSError/BadZipFile并恢复已处理回调现场。BadZipFile通过真实异常类型及既有静态catch接线，
不是名字伪装。完整任意buffer/位置算术及ZipFile等API未纳入，详见[ADR0059](adr/0059-zipfile-tail-identification.md)。
本地专项与完整门禁通过，尚未发布；不新增项目或性能通过声明。

### optparse 常用选项（本地开发候选）

真实Option/Values身份、live defaults、短选项簇和长缩写、交错参数及错误上下文按有限合同实现；
默认帮助保原空白、流调用与构造时COLUMNS快照，帮助字符串缓存跨调用保留。
不提供完整formatter/OptionGroup/callback/复杂nargs及任意内部状态猴补。
同parser递归帮助和未显式metavar的非ASCII dest帮助为显式未支持边界，正常解析不因此禁止。
原 47 项专项 C# 和 6 项差分为此前本地记录；新增动作边界见 §4，不据此宣称应用整体验收。
详见[ADR0060](adr/0060-optparse-common-options.md)。

### len 冷长度结果协议（有限本地验收）

len 的完整动态参数建立不变；exact 容器及字符串长度分支不变。用户长度结果与普通实例
真值共用返回 long 的冷校验：实际整数/直接bool合法，其它结果只调用一次类型级 __index__，
负长度先 ValueError、正超64位上界 OverflowError，不退到 __int__ 或递归转换。
直接 obj.__len__() 仍返回用户原对象。len 无槽报错与 bool 默认真、__bool__ 优先保各入口差别。
只准备本层新造错误，用户正文异常不 catch/reprepare；关键词优先于数量，len 的自身绑定
采用固定 CP 消息。__index__ 返回bool的弃用警告仍明确NI，真实整数子类相关域保正例pending；
复杂star/双星号共享债未改。源码必要审、新10＋旧bool12项runtime及新len3＋旧bool3项driver及首次正常完整门禁已通过，未发布，见
[ADR-0065](adr/0065-len-result-protocol.md)。

### 通用星号解包的有限本地验收（ADR0068）

一般源使用UnpackEx，完整执行len/hint回调及错误校验；hint查找/绑定与调用TypeError边界不同，
真实hint整数先ssize_t范围再判负。最多4096仅限制容量预留，实际元素数不设上限；
有效巨大hint的资源耗尽时点与CP可能不同，不承诺MemoryError等价。
非星号及直接无展开tuple/list字面量结构不改；未知descriptor明确NI，不静默跳getter。
新16项runtime、2项ABI及4项driver（3应用＋1结构）通过；正常完整门禁818 C# / 228 CP / 202 e2e＋30原ignored通过，未发布，不外推项目/AOT/性能。

### 模块函数公开绑定有限本地验收（ADR0069）

只对已有模块写入槽与直接顶层函数同名，或重复直接def的名字，使用真实公开动态槽；
排除class参与名字并保留旧动态类成功域。定义的默认值/元数据/装饰全部成功后才发布，
旧alias和defaults保独立；函数体late global与callee先于实参冻结均按该槽执行。
选中及既有运行时发布的顶层函数使用Dynamic参数/返回，注解不能成为运行时类型限制；
受影响main及模块槽整体装箱成本沿现规则，未碰撞数值函数结构另验，不声称零损失。
首次HIR4/ty2与新3应用、原star同名完整源及原capture身份例通过；结构1项及正常完整门禁818 C# / 228 CP / 202 e2e＋30原ignored通过，未发布。
无碰撞def提前读取、只有外部属性重绑的内部静态调用仍是旧债；未扩del/exec/eval或全LEGB。

### getopt 与局部稳定异常（本地候选）

真实 `getopt.getopt` 支持确切 list/tuple 参数和确切字符串声明，保短组合/参数、长精确与唯一缩写、重复项、停止规则及尾切片身份。
longopts先转换，候选完整扫描后才精确命中；长参数真值一次、短参数不测真值，用户异常原对象传播。
真实GetoptError/error同身份，构造固定两项args，msg/opt写入独立且删除回落空串；直接__str__保原msg，公共str验证并保真实字符串子类身份。
一般输入协议、gnu_getopt、异常用户派生/args重赋值未开放；首切不提供完整模块helper或反射。
局部异常证明仅编译期增加分析，不提前执行导入或污染模块保护名；源码同名模块优先，所有未证/重绑/捕获候选明确拒绝。
短cluster为码点游标，args真实slice最坏累计O(n²)，保回调修改隔离而非宣称优化收益。
当前21项C#、PE1、HIR1+4和5项CP/JIT差分已验，正常完整门禁920C#/228CP/202e2e+30原ignored通过；首失败与测试旧债见[ADR0075](adr/0075-getopt-local-exception-imports.md)。
不称tabulate、main、AOT或性能通过，普通内建异常__module__及函数内caught链正例保pending。


### 函数模块成员与有限调用来源（本地已验，未发布）

真实函数对象在定义时捕获所属模块当时的 `__name__`，成员可独立赋值/删除并保任意对象身份，
不与 `__dict__` 同名项混同。默认值与普通注解在创建前完成，失败定义不发布新函数。
最终类型分类为 Dynamic 的函数携实际 self，直调在实参前冻结函数引用，实参后从同一实例读取默认值；
别名和闭包经真实 thunk，生成器暂停/恢复保同一引用。模块每次执行创建独立来源。
Static 保旧参数/返回 ABI 与数值结构，来源未知时内部查询明确 NI，不借用祖先模块名。
这不是完整 frame API；当时尚无 namedtuple 消费者，后续有限工厂及其默认 module 使用见 ADR0077，不能据此前置推导全部消费者。
Dynamic 直调增加一次私有槽读取/空检查、引用实参与帧存取；生成器增加引用保存，不宣称零成本或性能收益。
来源/ABI/叶内联、PE与真实源码结构及三个 CP/JIT 应用专项已验；正常完整门禁通过：932 C#、228 CP 基线、202 e2e 与30原 ignored。CP 基线不代表 Ryu 支持数。
真正 `del __name__` 后创建函数的源码保留旧 E0100 pending，活跃 None 写入不等于键缺失。
完整边界及首次失败见 [ADR0076](adr/0076-function-module-origin.md)。


### namedtuple 有限真实类型（本地专项已验，未发布）

`collections.namedtuple` 创建独立真实类与不可变tuple载体，保存实际class及字段槽；普通tuple实例不增加类字段。支持位置/关键字/defaults、readonly字段、type/isinstance/tuple祖先、tuple值协议、跨生成类helper和真实方法预捕获。工厂普通iterable按fields逐项str、rename重复truth、defaults完整消费、最后module查询顺序运行；显式非None module原样保存。

默认module来自当前真实Dynamic函数/生成器或模块执行来源；Static未知来源NI，不猜当前globals。五应用只对Dynamic运行域做CP/JIT差分，Static另有分类/ABI结构门，不能冒Static调用结果也已验。

类/descriptor/helper修改、类__dict__、用户派生、copy/deepcopy、异cls显式构造、非生成类duck helper、复杂函数反射，以及Unicode/NFKC名称等首切明确NI。sequence-only __getitem__输入尚未接此API，不能把Unpack支持外推。继承tuple.index起止参数与部分错误文本保旧边界。

名字仅随schema保留，不使用CLR永久intern；跨独立类的等值typename/field名字is可能与CP不同，原CP正例保pending。同类metadata/defaults容器身份及元素共享保持。defaults/_make会调用校验hint但不按巨大hint预分配，资源耗尽时点不承诺与CP一致，不吞OOM重试。

本切unseal PyTuple、每PyClass布局引用及通用方法入口增加类型判断，有实际布局/JIT成本，未测性能，不称零回退。50项C#与5应用123标签/原流已验，正常完整门禁首次通过（982C#、228CP基线、202e2e+30原ignored）；该门禁阶段未新项目/AOT/性能验证；后续固定tabulate入口仍因缺html失败。详细取舍见 [ADR0077](adr/0077-namedtuple-layout.md)。


### html.escape 的逐步对象协议（本地验收已通过）

无入口str强转：三个replace之后才一次quote真值，再按需两次replace，返回最后对象。每步只对exact CLR string直接替换，str子类和普通对象保动态lookup/call及重绑时点。绑定错误单独准备caller/context，正文原异常不重包；完整用户错误链和高阶旧边界见[ADR0078](adr/0078-html-escape.md)。当前不声称unescape/parser或固定项目通过。


### zip_longest 的按槽耗尽状态（本地验收通过）

每次成功next立即冻结当前槽值，同一个iterator重复输入按真实次序消费；每槽Stop后不再调用该槽，非Stop错误则永久关停整个zip。每次推进独立row，保一次安全重入，不增加busy拒绝或修改已发布tuple。局部异常边界保原对象/已发生帧并恢复ambient，未测危险递归耗尽/error不冒完整兼容。公开验收与资源成本见[ADR0079](adr/0079-zip-longest.md)。

### TextWrapper 的初始化与动态hook（本地候选已验）

普通类初始化按序保存配置原对象，失败保已发生setter作用；wrap/fill及块算法真实动态调用，列表别名和hook重绑可观察。仅严格未变根实例可复用旧区间引擎，不跳过模块函数构造。默认高级算法、元数据旧债、复杂度与阶段证据见[ADR0083](adr/0083-textwrapper-class.md)，当前不声明项目通过。

### str.format 的字段执行与结果身份（本地候选已验）

模板按字段依次解析执行，路径逐步lookup，前字段副作用不会因后段语法失败消失。转换先于动态规格展开，最终调用真实类型级格式槽。终端单整对象可保str子类身份，已经物化的输出不因后续空字段回退。内部引擎与公共接线47专项、四应用分别通过，正常完整门禁已验；既有数值规格及高阶对象边界、成本与原参考见[ADR0084](adr/0084-string-format-template.md)，不把builtin format通过项算作模板应用通过。

### MappingProxyType 的只读活代理（有限候选）

`types.MappingProxyType` 保存底层对象，不复制、深冻结或展开嵌套代理。既有 dict 派生映射仍执行自己的
缺键策略；get 不改成 getitem 回退，普通方法每次重新查找并直返原结果。构造只检查载体/类槽，不先调用
用户 len/iter/keys；类级 getitem=None 可构造，实际读取才报不可调用。Enum 的成员代理使用同一类型并缓存，
Mapping/MutableMapping/dict 身份分开，JSON 拒绝 proxy。

公开 iter 保用户返回对象身份，内部游标只适配一次；整数 getitem 回退和 contains 早停不物化整个映射。
主动清理的局部迭代边界先保存同一异常的现场，正确的终止域才吞 IndexError/StopIteration；获取 iter 期间
的 StopIteration 原样传播。精确 dict 反向遍历保活游标，但原 dict 更严格结构版本检查的既有边界不因此宣称全修复。

显式比较槽保底层原结果，比较时右侧 proxy 不提前剥壳；union 对两侧 proxy 各解一层。
全局 Compare/Equal 的 bool ABI 没有改变，非 bool 比较表达式及严格子类型反射优先级不在已支持域。
property/任意 descriptor 迭代与运算槽、内建派生运算、未闭原生映射运算 fallback、GenericAlias 等保持明确边界。
range 是 CPython 合法输入而本切未支持，明确 NI，并保留 CP 正例，不改写为非法类型。

仅新增的 proxy 消费者与精确 dict union 叶子限制基本标量键，用户键在这些路径 NI；
不能据此说 proxy 下标或底层 copy 全部拒绝用户键。keys exact list 保原活引用，其它 keys 先物化后逐键读取。
函数 `**proxy` 有限合并保重复键先于对应 value 读取、非字符串键最终检查，跨实参表达式/展开的旧调度边界仍在；
字面量 `{**proxy}` 的源层 E0100 保持 pending，不通过编译器改写偷扩。

普通 dict 热路保持原结构，代理绑定/游标/keys 物化、新 kwargs 慢路检测和安全键扫描有实际开销，未测性能。
完整输入域、逐阶段实证与未支持项见 [ADR0086](adr/0086-mapping-proxy.md) 及
[逐 API 范围](stdlib-project-tools.md)。四项公共源应用逐项及结构1项已通过，首次完整门禁本地通过；不据此宣称完整 types 或 tomli 通过。

### typing IO 的名义类与根空布局（有限候选）

`typing.IO/BinaryIO/TextIO` 是稳定真实类，不是 `io` 文件类型别名或虚假 typing form。
固定 CP 源中的 28 个函数（含 8 个 property getter） 正文为 pass，合法绑定后返回 None；
不按注解转换参数，也不因 abstractmethod 标记拒绝零参构造。继承的方法保持原函数身份和声明方绑定错误，
BinaryIO/TextIO 各自覆盖的方法为独立对象。名义关系不凭名称或 read/write 鸭子协议猜测。

裸根无实例槽，写入在 property setter 优先之后拒绝；普通无 own slots 派生仍有真实字段。
根创建即禁止分配槽，真正 ApplyDataclass 首写前拒族，故不存在根的合法 PIC 写缓存/快构造计划；
普通注解声明仍可执行，不误当装饰器。未完成类不能从正常构造、object.__new__ 或作为下层基类提前使用。

类定义的模块来源只取最内真实模块执行标记及对应注册 getter 当前 __name__ 值并快照，
不以文件名、cwd、函数可写 module 或外层帧猜测；未知来源只限制需要模块元数据的观察，不影响普通构造和身份 hash。
本族完整 Generic/参数化 IO/完整反射、派生 slots/hooks 等合法域未实现，不返回伪祖先或占位参数。
普通框架已有动态 descriptor、函数内类等边界没有整体修复。with 异常 traceback 参数和 delattr 旧缺口保留 CP 正例 pending。

未给每次 SetSlot/PIC 命中新增分支；慢槽分配、类构造及冷反射仍有有限成本，没有性能测量。
29专项与四项应用分别通过，首次正常完整门禁已通过；详见 [ADR0087](adr/0087-typing-io-runtime.md)，不据此宣称完整 typing 或 tomli 通过。


### typing.NamedTuple 的真实有限类型

公开入口是真实函数，功能式严格绑定 typename/fields 位置参数与字段关键字，按 CP 两遍消费 fields，
不缓存重放一次性迭代器。函数式来源取真实调用者函数 Module，类语法取定义时真实模块 globals.__name__；
二者时点不混用，未知来源不猜 cwd/文件名。可变根与工厂在实际消费点检查，超出当前委托域明确 NI。

类语法保持字段顺序与尾默认值、注解的新字典及与 __new__ 的共享身份，生成对象仍是真实 tuple 布局。
普通方法、staticmethod/classmethod、property 读写删按真实绑定执行，字段只读且没有实例字典；
保存 bound 方法保 receiver/owner/function。失败的类终结或 decorator 不发布新绑定，不回滚已执行 body 副作用。
内部未求值 ForwardRef 保存真实元数据与 eq/hash，不导出虚假完整 ForwardRef；有限 ASCII 语法不执行表达式。

本切还修正全部实际 MakeClass 冷建类路径的初始 module/qualname 与外层首 docstring，包括普通无基类、
用户继承、字符串/异常/IO 派生，不限名为 Runtime 的 HIR 枚举。不改 Static 数值/函数 ABI，EnumCreate 与
TypedDictBegin 另走原协议。IO 定义期 qualname 允许真实覆盖及末期校验，late reserved 修改仍拒绝。
类体 del、自定义 builtins 环境及真正缺名 fallback 未闭，不能从 CP 参考外推源级支持；原 getter 异常原传。

完整 Generic/生成类再派生、魔术槽覆盖、晚类修改、未知可变 descriptor 常量、任意注解比较、复杂前向表达式等
合法域保明确边界与 CP 正例 pending。class module=None 的内部 typing 回退仍 NI，函数.__class__ 是旧反射缺口。
复用原 Special 冷分支封住未完成壳，不在普通 Invoke 加无条件门控；类准备/来源与typed属性入口有实际成本，未测性能。
160项相关runtime与5应用＋1结构首次通过，第二次正常完整门禁1607C#/228CP/202e2e＋30原ignored通过；未发布、未重跑tomli/AOT/性能，详见[ADR0088](adr/0088-typing-namedtuple.md)。

### set.clear（有限候选）

精确set的直接/保存/暂停方法共用零参数绑定，keyword先于arity拒绝；失败不清空，实参副作用不撤销。
成功原地返回None，保集合/背板身份且不调用键hash/eq。新独立set迭代游标修size错误粘性和真正耗尽，
非空clear后同size恢复保CP正例但明确NI；无clear同size快照旧债不扩大。每set新增long字段，迭代仍O(n)
快照并增加常数检查，未测性能。root descriptor/子类及通用**mapping旧边界未开放；47运行时专项与3应用+1结构首次通过，正常完整门禁1647C#/228CP/202e2e+30原ignored通过。

### codecs BOM 常量的有限范围

codecs 当前候选仅提供十四个 BOM 名称及五个不可变 bytes 对象，保 CP3.12.13 的别名身份、
实际运行端序和普通模块重绑定语义。BOM32_LE/BE 是 UTF16 别名，BOM64_LE/BE 才是 UTF32 别名。
未交付的 encode/decode/lookup 等成员沿原 AttributeError/ImportError，不导出假函数。
完整编解码、registry、错误处理器、增量与流接口另切；UTF8 encode/decode/lookup 合法正例保持 pending。仅注册冷路新增对象和映射，
不改变旧编解码热路；首次四项运行时与两项CP/JIT差分通过，正常完整门禁1651C#/228CP/202e2e+30原ignored通过；未新增项目、AOT 或性能结论，详见 ADR0095。

### 原生标准 codec registry 的有限真实编码器

普通 codecs 注册公开真实 lookup/encode/decode 和 CodecInfo，而 BOM 工厂及别名身份仍独立。
已实现 UTF-8、ASCII、Latin-1：规范化原始查找键各驻留一个对象，别名族共享真实方法、设备类型与
四元组槽，不共享实例的可变公开字段；通用 encode/decode 调原始不可变槽，重绑字段不能改缓存执行。
复用文本编码器既有 strict/ignore/replace/xmlcharrefreplace 实现，按失败位置解析处理器；原生解码器
支撑完整与增量 strict/ignore/replace、准确错误字段、UTF-8待续字节提交/失败恢复；流仅接收真实
原生二进制 I/O，有限 read/write/seek/reset ，不支持任意用户流、firstline 或编码设备子类协议。
真实 BytesIO 借用流的 close/closed 与 context 保原底层身份；close 每次绑定为相同接收者的新真实
方法（等值同hash），context 返回wrapper、实际关闭底层且不吞异常，不为未证其他 binary 流授权四名。
已知标准编码未实现、未知编码及动态 registry 分开拒绝；不执行外部搜索或业务解释，不开放 BOM
自动探测、其他编码/自定义错误处理器、完整流协议。新对象仅在冷注册或真实 lookup 中建立；
未作性能或所有平台等价承诺。原始 pending 保留，专项见 tests/validation/native_codec_registry/。

### bytes 正则可变 subject 阶段A候选

仅bytearray及现有连续B/c memoryview的match/search/fullmatch/findall与所得Match活读已通过65专项、3应用及正常完整门禁1666C#/228CP/202e2e+30原ignored。
Match.string保原身份，group按访问时读取当前捕获区间并裁至当前长度，span/endpos保匹配时标记；
未参与组不取buffer。扫描租约不随Match逃逸，view公开释放与无抛最终清理分开。阶段A当时的mutable finditer后由B接线，
replacement/escape在该阶段仍NI，后续F的有限扩展见下文；未验的宽格式/多维view不能称CP非法。保exact bytes扫描，但共有Match多一引用/分支，
每个memoryview新增锁对象与计数、release同步，未测性能。详见ADR0096；该API门禁本身不证明项目通过，固定候选入口结果另列。


### bytes/bytearray ASCII分类候选

八项isalpha/isalnum/isdigit/isspace/isascii/islower/isupper/istitle只按原始ASCII字节规则；高字节对大小写/title属于uncased，不是Unicode字母。空值仅isascii为真。保存bytearray方法活读原对象，不持导出或内容快照。

bound错误先kwargs后arity；有限root先self存在/类型再绑定，不隐式接受另一载体或buffer转换。共享入口新增类型分支、扫描无内容复制；23项专项/三应用及正常完整门禁1680C#/228CP/202e2e+30原ignored已通过，不能宣称零成本或项目通过。完整descriptor框架、派生布局和memoryview方法不在本切。详见ADR0097。


### bytes正则可变subject替换C候选

sub/subn现接bytearray和现有连续B/c view候选，count→模板→subject先序保留。prefix在callback前复制，callback续扫刷新完整窗口、捕获仍活读，尾部按完成时内容复制，扫描lease释放后才最终Join；callback失败也确定释放，不重试或吞异常。无callback一次编码，callback最坏O(N×M)复制，exact bytes原正文不迁移。内部20项、公共384专项/3应用及正常完整门禁1702C#/228CP/202e2e+30原ignored通过。replacement/template/escape在该阶段仍未支持，后续B/F范围见下文及ADR0096。


### bytes正则可变subject迭代B候选

finditer接同一bytearray/连续B/c view域。pos/end协议完成后立即租约，创建不扫描；每next刷新一次完整前缀，内部空匹配retry复用。最后yield仍锁，真正耗尽才释放并清source/Current/lease/pattern；保存的Match独立活读，不锁resize。遗弃沿现lease finalizer，不承诺即时析构。非Stop后端/分配故障保上次成功checkpoint和租约，下一次显式next才再试，是Ryu资源政策而非CP异常cursor等价。没有自动重试或新Python close API。

exact bytes/text执行原路保留，共同mutable分流有判断成本；可变M次产出及耗尽检查最坏O(N×(M+1))全文复制，marks-only不保M份宿主快照。401专项/3公共CP-first应用首次通过，正常完整门禁1719C#/228CP/202e2e+30原ignored通过。没有新的项目、AOT或性能验收；该阶段尚未支持的mutable replacement由后续F有限扩展。


### bytes正则可变replacement阶段F候选

callback返回bytearray或现有连续B/c view时保原引用至全部callback完成，随后按片段顺序获取租约；全部验证后一次输出分配/复制，finally释放。released空view也验证，错误索引包含前缀。bytearray作为非回调replacement时在count转换后读取：含反斜杠才快照并解析，无反斜杠保原对象供晚Join；Match.expand总是准备不可变模板快照。re.escape对bytearray及同域view短租约下两遍扫描、一次输出分配，不调用Python回调。

memoryview作为sub/expand模板仍NI：真实CP的可写hash错误、readonly缓存/释放及无效模板错误不能用统一快照冒充。跨全局空/单字节bytes身份旧差异保CP正例pending。exact bytes原拼接/escape正文不迁移；新冷Join O(parts+输出)及O(parts)引用/租约，escape O(n)，模板有必要快照成本，无性能测量结论。首次regex/memoryview专项429/429通过；首次三应用2/3，模板应用遇旧bytearray slice赋值缺口，原证据逐字pending保留，七处等价测试写法窄迁后单独1/1通过，三unique应用各通过（非首轮3/3），首次正常完整门禁1747C#/228CP/202e2e+30原ignored通过。详见ADR0096。

### slice 公共有限类型候选

slice 构造器与切片语法共享真实类型/载体，保存原字段身份，keyword先于arity报错；
字段只读、不可派生。公共indices按length→step→start→stop执行普通整数协议，全程任意精度，
不改变其它容器旧内部long切片算法。返回bool需warning或复杂index descriptor仍NI。
三字段比较支持精确原生标量和嵌套slice，逐字段身份快判且不预筛短路后项；非同一用户/容器
字段、混合用户富比较明确NI，不能经bool ABI吞掉合法任意对象返回。显式比较非slice返NotImplemented。
hash沿已有字段hash协议顺序执行、不缓存，等值slice可作dict/set键；不承诺CP具体hash值。
完整反射/descriptor重绑/reduce另切。构造复用原载体，比较/hash无临时tuple，indices和绑定对象
仍有分配，共享入口有类型判断成本。21项C#、三unique应用及结构通过，首次正常完整门禁1792C#/228CP/202e2e+30原ignored通过。
hash的tuple/frozenset/native字段和复杂callable槽在实际访问时NI，不预筛后项；见ADR0099。

### delattr 有限公开入口候选

两个位置参数、keyword先于arity再检查str名称，成功None；精确str及现已封闭的str子类名称支持，
不隐式__str__。任意str子类可有hash副作用，不能将现有禁止eq/hash覆写的有限布局外推。
复用普通实例/类属性、普通函数property deleter、已有函数metadata及只读/冻结对象。
公开与显式del共有guard拒绝custom __delattr__、一般数据descriptor、未知fdel形态和模块删除，
不偷偷删槽；原frozen顺序、property优先及非数据native包装遮蔽槽保留。未开放保留元数据NI。
删除路径增加类型链查询、property可能重复查找，不增加get/set热路或对象字段，不宣称无成本。
23项C#、三unique公开应用和结构通过，第二正常完整门禁1815C#/228CP/202e2e+30原ignored通过。
暖态1000次组合测量：共享set+delete为0字节，公开direct/saved各32,000字节；含调用器，
没有分配剖析归因或吞吐结论。动态property命名错误与未绑定builtin fallback原源保pending；见ADR0100。

### 普通函数locals有限候选

普通无cell/free的def/lambda真正内建直接调用，按CP3.12同调用共享dict、逐源码槽刷新、
未绑定删除及额外键保留；外部dict写不回fast locals，值对象身份不变。源码slot元数据排除
隐藏临时量，纯注解名无读写不入表。普通Dynamic局部bare del先检查绑定再清哨兵，
模块/global/nonlocal/cell/静态槽和复杂目标仍拒绝。非法调用不刷新，完整边界见[ADR0101](adr/0101-function-locals.md)。
module/class、generator/comp、间接调用、cell/free与复杂定义形状明确NI；混合star及非最终**
明确E0305，不用错误展开顺序冒充支持。locals字典key回调结构重入明确NI并保已发生副作用；
已有值改写允许，未绑定删除只压制KeyError。含非str额外键时不压缩墓碑，成本不隐瞒。

### bytes/bytearray.translate有限buffer候选

通用256字节映射与原字节删除，None仅作恒等table。精确bytes无实际变化返self，bytearray始终
fresh；表/删除接受精确bytes、bytearray与现连续B/c view，活读别名、released检查和错误次序
见[ADR0102](adr/0102-binary-translate.md)。无Python回调域用同步span/栈map/两遍精确输出，
None+已验证空delete的bytes直接返self。不把CP合法的用户buffer/宽格式/多维误称非法，
不扩真实子类或全局空bytes单例策略。重复**关键字仍有旧公共展开错误，六入口原差异保pending；
本次binder验收不代表完整调用展开副作用/错误合同。

### 精确list基础协议候选

空连续切片用count处理，负步删除按原下标降序；公共index缺项ValueError但内部查找哨兵不变。
extend/+=对精确list/tuple无全量快照，通用source按iter→原源len/hint→流式next/append，
保失败前缀、原异常链及副作用。list游标首次耗尽永久结束；用户游标一次Stop不强制永久终止。
长度提示完整验证但预分配至多4096额外槽，实际消费无截断；巨大合法hint的资源失败时点不与CP
逐分配等价。局部getitem fallback不扩全局迭代，复杂descriptor仍NI；该基础切未开放真实派生，
其后有限布局见下一节ADR0104。
完整范围、旧失败与最终验证见[ADR0103](adr/0103-list-primitives.md)。

### 真实list单继承有限候选

新增真实wrapper持固定PyList存储，默认分配空、init绑定后clear/流式消费；原地返回公开self，
新copy/slice/+/*为精确list，方法覆盖/保存/super与root绕过分开。根str共享object描述符，
比较保元素身份/strict-subclass顺序，foreign !=不误改eq。root sort仅无key回调原生numeric或
BMP无代理文本；非bool排序结果、复杂/宽slice、custom核心magic、copy/deepcopy等明确NI。
详细范围、四个已冻独立反例及最终验证见[ADR0104](adr/0104-list-subclass-layout.md)，
不将新根有限能力外推到所有精确list旧直接方法或全局字符串比较。

### 精确dict更新基础候选

update零或一位置来源、kwargs最后应用。outer pairs逐项消费并即时提交，inner pair按CP完整
物化后检查长度；mapping先keys选择，generic keys物化、exact list keys活读，再逐getitem。
keys getter AttributeError才回退；getitem失败先于键验证。inner TypeError重写保调用者ambient，
其它用户异常身份/链/帧保留。具体提示与资源边界见[ADR0105](adr/0105-dict-update-protocol.md)。
新generic域只scalar键，目标按结构版本重检，合法custom/tuple/bytes键暂NI；旧exact/native
raw行为不冒全hash/reentry修复。此基础不开放dict派生或root描述符，不等于完整dict API。

### 真实 dict 派生有限默认布局（ADR0106）

独立wrapper保身份和不可替换payload；根init更新不clear、root方法绕普通覆盖、只有缺键getitem查类missing，fromkeys实际cls()后插入。新布局只支持精确scalar键，custom核心槽/复杂键域/同尺寸结构变异迭代/结构重入比较/高级视图及复制算法明确NI，详见ADR0106；旧exact raw hash重用问题不因此算完成。消费者逐入口区分根存储与公开方法，JSON/items、Counter空与非空更新、mappingproxy委托不能互相替代。既有显式两参super及字面量dict展开缺口保独立pending，不改CP期望冒成功。

### re.split / Pattern.split 有限通用合同（ADR0107）

两个入口各自按CP3.12绑定，Compile先于maxsplit、ssize_t index一次先于subject消费；负数仍验subject而不扫描。每个匹配插入全部捕获，未参与为None，空匹配后允许同位非空重试；正限额达到即取尾片，不多扫描一次。exact整片保身份，bytearray/连续B/c view输出独立bytes且租约确定释放。动态孤立代理通过chr实证；源字面量的旧ruff替换、非连续view创建和临时父view依赖CP即时回收保持独立pending，不声称已修。旧Compile/flags、高阶index、宽/多维buffer、原生子类等范围及原失败见[ADR0107](adr/0107-regex-split.md)。

### TypeVar 与有限别名参数元数据（ADR0110）

TypeVar 为真原生类型的新身份对象，核心只读、约束原引用、module/extra 可写删。隐式
特殊槽不读取实例 extra；__parameters__ 沿已有 alias 参数树按身份保序去重并惰性缓存。
构造 flags/bound/constraints 次序按 CP3.12.13，来源使用当前帧函数的可写 __module__，
不每次重新读取 globals。未知 bound 比较、动态 helper 和超域 ForwardRef 字符串明确NI。
Generic 派生、alias 替换、完整反射和联合运算仍未实现，合法 global del/operator/exec
等旧缺口保独立 pending。范围、失败及性能限制见[ADR0110](adr/0110-typevar-foundation.md)。

### Generic 真实根与有限别名（ADR0111）

canonical 真类根、空实例布局及 TypeVar-only 专用128项LRU已接候选；args/parameters
为独立稳定tuple，原导出守卫在实际消费相位迁移。旧 cache 命中不抢先读已改绑导出，
IO关系未知分支NI而tuple先命中短路。完整基类/类体终结、用户alias替换与复杂反射另切；
根与alias的module显示规则分开，未知格式化回调消费时NI，不冒__str__等价。范围、
同名class绑定原失败及验证见[ADR0111](adr/0111-generic-root-alias.md)。

### Generic 参数化单基类（ADR0112）

最外Subscript或保存alias的单基类保一次求值、原alias身份与真实Generic父链；仅family
冷状态/metadata缓存，普通new/init/字段布局不变。body后orig覆写、set_name、父hook、
own参数推导按相位处理；未知合法hook/descriptor在真实消费NI。non-data可字段遮蔽，
data在字段前拒绝，class __module__仍直接返原对象。用户类再订阅、IO迁移及一般反射
不开放；原class-body raise/core反射失败完整保留，见[ADR0112](adr/0112-generic-single-base.md)。

### SpecialForm必要缓存与元数据基础（ADR0113）

Optional/Union共用128项原始receiver/parameter LRU，不再先归一化驻留；Optional冷
miss订阅当前Union，暖函数体不消费globals但key hash/eq仍消费自身helper。部分内层
存活可保身份，完全淘汰才新建；native alias不误读typing分类器。非Callable的args
和get_args共享稳定tuple，根类型metadata区分SpecialForm/Literal等，不假称完整Any
类/元类或私有helper协议。合法复杂回调/可写metadata/前向引用保pending，ClassVar
本体未导出。原三参type、孤代理端到端、私有helper读取旧缺口也完整保留，见ADR0113。

### 普通 typing 根原始缓存（ADR0114）

十一普通根共享独立128项 receiver/raw parameter LRU，冷构造不进入归一化 Intern；
暖命中绕过正文 helper，hash/eq仍消费自身依赖。冷失败不占容量，保存根不消费改绑
的公开导出。安全不可变参数树保惰性稳定metadata，未知合法采参/回调NI，不能冒充
TypeError；exact list/dict尚未实际执行unhashable回退。Tuple/Callable、ClassVar和
旧hash/origin限制另切，九完整边界保持pending，见[ADR0114](adr/0114-ordinary-typing-raw-cache.md)。

### typing.Tuple独立原始缓存（ADR0115）

Tuple单独128项raw receiver/parameter LRU，不进入旧Intern；保存根、None转换前键
和scalar/单tuple形状保身份。冷正文无arity/helper预检，空参数不读type-check或
sentinel但仍消费constructor/collector；尾Ellipsis在全部前缀检查后才消费，允许多前缀。
单/中Ellipsis与其它未知合法域完整pending，不冒TypeError；安全metadata复用不扩
checker，完整回调/fallback与ClassVar仍未完成，见[ADR0115](adr/0115-tuple-typing-raw-cache.md)。

### typing.Callable外层与独立原始缓存（ADR0116）

exact二元tuple形状验证和list单次快照位于inner缓存之外，含暖命中；list与同值tuple
可共用键，但scalar/tuple及None转换前形状不抹平。inner独立128项raw LRU，冷正文
先type-check result，再仅type-convert args，之后消费专用constructor/sentinel/collector。
暖命中绕正文但hash/eq仍消费自身helper；真实_CallableGenericAlias及_GenericAlias
直接父关系保身份与类型判断。完整动态helper/派生/ForwardRef/Ellipsis/未知采参保
pending，ClassVar尚未恢复，不以NI或窄源替代完整合法源，见[ADR0116](adr/0116-callable-typing-raw-cache.md)。

### ModuleSpec 有限元数据

真实公开规格与普通已编译源模块绑定见 [ModuleSpec合同](module-spec.md)。
已通过最终正常门禁的范围与保留失败见[ADR0121](adr/0121-module-spec.md)。
内部合成ModuleMetadata初值不使普通静态global整体降级，四元数据槽仍Dynamic；
用户真实读取与动态局部仍保原降级规则，不是一般用户表达式豁免。
本切不包含util执行链；旧失败模块静态槽别名、模块删除与原生/入口反射边界保pending，
未以普通类默认identity equality或可hash行为冒充CP规格对象协议。

### importlib.util.find_spec 有限发现

当前已验有限范围的精确绑定、相对解析、缓存spec原身份和父包初始化顺序见
[发现合同](importlib-util.md)。仅新ABI已定位源码登记可发现；查询不执行、缓存或挂载目标，
父正文已导入目标也不回头偷取缓存spec。未登记名称、native/legacy父与动态finder/path
明确NI，不冒充None或真实非包。自定义name/package协议在回调前拒绝，普通错误保
原异常相位、name/cause/context。loader有限字段比较保身份及同NaN，复杂不同字段
明确NI。实例执行、可写缓存和完整html.parser仍pending；最终验收见ADR0122。


### 显式模块实例基础B1

`--instance-module`只选择图内JIT源码模块，真实唯一dict与ModuleMain(context)共享名称存储，
未选模块静态语义不变；失败重试新旧对象隔离只在已选模式成立。重复执行保未覆盖键，
直接失败不回滚也不移除缓存；普通失败import只移除仍为本次对象的缓存项。
每次执行捕获真实builtins引用，外部重绑定影响下一次，就地变更可在本次观察；非dict
环境提前NI，不冒CP的module环境和延迟错误协议。缺/替换__import__明确失败，未知hook
不偷偷绕过。函数/类/生成器、注解、del、except、环境名字和AOT等边界前诊断。
动态真实异常类型调用保raw args与CLR身份，专有未接构造仍NI。详见[合同](module-instances.md)
及[ADR0123](adr/0123-module-instance-foundation.md)。公开loader、完整模块反射与html.parser
未完成；完整门禁和内部PE通过不等于Markdown项目通过。

### 显式模块实例定义归属B2

选中实例模式的函数保存真实globals与定义时builtins，Env仅保cell，实际self用于函数身份；
移动函数或改__module__不转移owner。参数/local/free先词法决议，global进实例字典。
旧frame保原builtins引用，原地变更可见；后续def重新从当前globals捕获，缺键继承caller
且不插键。genexpr在outer iterable前捕获，暂停生成器/生成器方法保帧中实际owner。

模块级有限普通class保局部真实对象，decorator表达式之后、bases之前guard/capture；
类metadata在bases之后、用户body之前初始化，方法def再次捕获。function.__module__
缺global为None，class.__module__可回退captured builtins。真实环境属性只读。

B2当轮的急切推导式、嵌套class、super/__class__、自定义build_class、metaclass/特殊base等
仍明确拒绝（后续__class__/super限域开放见S0/S1），非dict builtins仍提前NI；不冒CP全域。最终77+64项真实PE及完整门禁通过，
默认性能不利经过一次有界同版本/JIT诊断仍未关闭。见[合同](module-owners.md)、
[ADR0124](adr/0124-module-definition-owners.md)和[全部性能结果](module-owners-performance.md)。
公开loader、可写缓存、AOT、native发现及完整html.parser未因此完成。

### 显式实例类的词法 cell（S0）

实例普通类的裸__class__现在来自每次定义独立分配的真实cell，不是类namespace成员、
模块owner或属性查找TLS。正常终结后、类装饰器前填原类；类体/终结失败可逃逸空cell，
装饰器替换/失败不改变已填原类。旧方法、闭包和生成器跨移植/模块重执行保原cell，
真实globals与定义时builtins仍按B2规则分别处理。详见[ADR0127](adr/0127-instance-lexical-class-cell.md)。

有普通名字异常及相对导入能力的实例文件模块，普通单基且确有 class cell 的定义才可在终结后
走专用路径。不按模块名判断，显式和同能力目录模块适用，包扩展、provider、stock 入口、
显式 AOT 守卫及旧默认实例不变。若最近父链钩子
是 classmethod 包裹的实例归属函数且不依赖 super 上下文，先填入原类，再以子类为接收者
调用一次、忽略返回值，最后执行装饰器并发布。回调抛错不清空逃逸 cell、不提交本次绑定；
用户代码自己的副作用不撤回。含特殊布局、未认证钩子或自定义 __set_name__ 的组合仍拒绝。
无 cell、词法工厂、旧入口及显式实例 AOT 的语法边界没有扩展。本合同不支持通用数据类继承。
见 tests/cases/class_cells/inherited_hook_order。普通类体终结会将自身命名空间里最终绑定的
确切Python函数 `__init_subclass__` 包装为 `classmethod`（包括类体赋值别名）；不重复包装
显式描述符，也不包装类创建后的重绑。该描述符规则不等价于自动调用父类钩子。
B2-owned函数的__closure__读取NI，
写删为readonly，普通__dict__同名值不替代真实Env。S0当轮的super拒绝由下节S1限域推进；
显式__classcell__、nonlocal cell、嵌套class等仍保留边界，不因__class__前置通过就声称原html.parser/Markdown通过。


### 显式实例函数的词法零参super（S1）

普通非生成器函数读取super即请求隐式__class__，即使super被参数/local/global遮蔽；
__class__自身遮蔽仍生效。仅实际callee为canonical super才消费真实free cell及当前首位置
形参，否则回原CallValue0 PIC。先求值callee，再读当前首参；不从type(self)、属性owner、
__module__或TLS推断。无首参、缺/空类cell报RuntimeError，无关普通receiver报TypeError。
MIR验证Env槽与首参来源，CIL仅传site/callee/env/slot/arg0/kind，不提前读cell。

显式参数、star/kwargs、属性alias、native callback/partial、generator/genexpr alias、
class receiver、特殊布局/MRO、代理__class__回退、任意descriptor/复杂反射、普通outer
__class__ freecell、删除参数及None未绑定proxy保留边界。CP允许的partial/None行为在此NI
只表示未实现。代理__new__/__init__仍是正常基类属性，不和super类型自身的反射混淆。
默认直写零参保旧ABI/TLS；一等canonical无frame拒绝，旧非零位置参数NI、关键词优先
TypeError。默认super(*[])等展开为空仍可能走旧TLS，不宣称所有star形式已拒绝。

最新正常门禁、真实PE24、原入口及限定成本观察完成，完整范围见[ADR0128](adr/0128-instance-lexical-super.md)。
此S1验收时公开module_from_spec/exec_module与完整Markdown尚未完成；性能不利未关闭。公开loader的后续首切见下一节。


### 公开编译模块实例执行（首切）

module_from_spec对原生未改ModuleSpec和自有compiled loader创建真正独立模块，保原
spec/loader/path，不提前插builtins、执行或缓存。None loader非包也可创建空目标。
exec_module用loader捕获的代码和目标唯一globals，不按可写名字重新查注册、不选择目标
原默认代码；先检查目标当前name，再检查实例能力和builtins。None名字采用来源名检查但
不改目标元数据；失败保部分写入/原异常，重执行不清字典、不重置spec、不改导入缓存。

源码必须显式instance模式。自定义spec/loader、namespace、静态目标/来源执行、ModuleType
及动态磁盘源、资源clone仍未开放。已保存bound method不等同于后来新属性查找。
完整合同与语义边界见[ADR0129](adr/0129-public-module-from-spec.md)。


### 固定码点宽度后顾首切（ADR0130）

后顾正文限既有字符原子、非捕获组合与定宽重复/分支，不含内部捕获、引用、条件、嵌套
断言、显式anchor/boundary。宽度是Python码点/字节，UTF16可变长度不影响定宽判断。
变宽在受支持语法解析完成后按源码序报re.error，pattern/pos/lineno/colno均None。
单项计数与最终宽度超过int.MaxValue明确NI；正文累计零乘可归零，单项超大计数仍NI。
D009表示差异、复杂后顾、极大数精确错误与Match额外元数据不因此完成。

未知字母escape的text偏移修正至反斜线并局部准备错误；新宽度错误同样准备。有限min>max
在共同token处先于deferred宽度检查；不是所有旧text错误现场/消息的整体修复。
完整合同与保留失败见[ADR0130](adr/0130-fixed-width-lookbehind.md)。


### sys.modules 受限新模块别名（ADR0131）

精确非空无点str新键可挂真实模块原引用；已有缓存/注册/包前缀冲突与State1拒绝。
State0允许，不执行正文或补builtins，不改原name/spec/loader/globals和函数owner。
五注册写路逆向守卫，alias未知子域及缺属性回退冷NI。setter仅位置参数，关键字不写入。
完整替换/删除/None/任意对象、真dict、生命周期和动态spec._initializing副作用仍pending。
posonly精确错误消息仍有binder差异。见[完整合同](module-cache-alias-slice.md)。


### XML Element有限对象（ADR0132）

Element/SubElement保原值、构造attrib浅复制/赋值共享、重复children身份；keys/items为
list快照。append/insert、len、内建整数/读slice、活children及有限前序支持，没有公开
__iter__；环可建但遍历消费时NI，超过10000深度NI。QName仅精确文本，改变模块绑定
写前NI；域外repr/str不回占位字符串。bool真实发警告，旧filename basename差异与
完整警告例继续pending。TreeBuilder/序列化/解析及长尾均未完成，见[完整合同](xml-element-core-slice.md)。

### 精确原生OrderedDict有限首切（ADR0133）

独立native真类型及dict祖先，只开放精确标量键；raw PyDict保插入序，OD链保重排序。
覆盖不移动，re-init不清空，copy独立链共享值，fromkeys保同一default引用。活视图
及正反游标先判无next-key终止；真实结构修改仅首次RuntimeError后永久耗尽，覆盖
和端点no-op move不失效。dict只读根看raw，dict.copy及dict构造/update/**看公开序；
根写入与union先绑定再写前NI，不误称receiver非dict或静默改双存储。

update按mapping逐next/getitem/提交，pairs只N+1解包，不求hint；错误保前缀与原异常，
kwargs在位置源成功后写。OD比较先raw内容再链序，保plain dict反向子类型优先与兄弟
派生左侧方向；eq/ne独立，foreign非bool表达式、结构重入及完整派生/用户键域暂缓。

move先truth再查当前Count；空目标精确标量及四空builtin走已验缺键合同，未知key
在hash/eq/repr前NI，不算CP等价。仅move缺None的KeyError.args为空，未改全局异常。
原13异常cause setter完整失败保pending，独立19 raise-from链与09/病例22的None相位
完整通过，不用新例替换原失败。细节见[完整合同](ordered-dict-core-slice.md)。

普通dict比较/hash/消费者新增OD识别有真实成本，不能以PyDict存储未改宣称零回退；
唯一轻量窗口与全部不利见[性能记录](ordered-dict-performance.md)。正常完整门禁已过，
不等于远端已发布；最终DLL与具体交付边界见合同页。

### 普通动态模块隔离试点（ADR0134）

默认关闭的编译期feature允许一族普通非包非入口源码模块复用已有真实实例环境。全文通过
实例预检、无class、至少一个def且全部def无完整静态签名或含变长参数才选择；未选者保旧ABI。
普通import和同源compiled loader共享唯一dict及定义owner，不增加缓存。该候选不是已发布
默认，不包括AOT/typed优化/显式super恢复。`function.__defaults__` 的实时反射与绑定已由 [ADR-0212](adr/0212-live-function-defaults.md) 接续。
具体选择、持久合同及不同门禁见[ADR0134](adr/0134-ordinary-dynamic-module-pilot.md)。

### 显式普通实例相对from-import候选

显式普通模块相对导入使用执行目标的真实package/spec，分完整fromlist预处理和逐项绑定两阶段。
旧自动P1不扩域。精确metadata、注册来源、未知finder/path/警告协议的支持与明确NI边界见
[ADR-0136](adr/0136-instance-relative-from-import.md)。目前是候选，完整门禁及真实项目迁移需分别验收。

### 显式普通实例Name/bare异常链候选

源码异常目标按原词法绑定延迟读取，真实globals及定义捕获builtins不被冻结成静态类型。
实例as清理删除真实dict键；局部/cell/free隐式清理保未绑定语义。显式local/cell/free del
仍预检拒绝，generator/类体源码handler未开放，合成with沿旧路径。见[ADR-0137](adr/0137-instance-name-exception-handlers.md)。

### 无资源AOT模块元数据候选

新显式来源注册但位置kind0时，spec/loader/cached初值为None，普通path未绑定、包path为空list；
它们仍是真实可变全局槽，不提供文件资源/finder来源能力。与CPython文件源码模块不同，
无来源finder仍NI；旧ABI不扩域。合同、边界与待执行门禁见[ADR0138](adr/0138-locationless-aot-module-metadata.md)。

### 显式二参super候选（待hosted验收）

普通PyClass与真实相关PyInstance的显式二参构造已接通共享候选入口；不得再忽略参数
或按TLS推断。普通PySuper属性目标必须先于实参捕获，含getter错误和ancestor方法变更。
旧PE IsModule是历史捕获判据alias，不是Python模块判断。源码super可能多分配bound
method并绕原super PIC，未测性能。合法未实现的未绑定/class/native/代理descriptor/MRO
形式保持NI，通用类重绑与复杂star顺序不随本切完成。测试仍pending，当前9/8/3基线
不得预先改写。详见[ADR0140](adr/0140-explicit-super-bound-instances.md)。

### Legacy生成器动态except（ADR0141候选）

HIR仅新增Legacy SourceDynamic的生成器准入，沿既有Name/属性链/无展开tuple目标；
目标求值、as及异常上下文由原动态CFG与生成器状态机组合。六组完整CP合同与普通observer
前置有效；CI012显式V1有限产品已验，但原默认frames独立门仍失败。普通CLI默认有限迁移另为待验候选。Instance动态生成器、
except*与其它复杂目标继续拒绝，默认模块集合和Native自动Legacy不变。

### 显式 trace V1有限产品与默认迁移候选（ADR0142/0143）

`--trace-product-v1` 仅尝试单源码 Legacy 的封闭普通 next/property/标量域。所有能力检查在发射前完成；未知 callee、外逃、字段/构造器、Instance、源 bare、send/throw/close/yield-from、SystemExit/PEP479 整产物拒绝，不切局部旧实现。裸Session/dump与合法域外仍保旧；普通CLI的有限自动选择已接但尚未产品验收。

异常单参构造若通过参数/返回/别名可能取得None，同样在产品HIR合同拒绝；现有无参/显式None的旧ABI歧义未作全面修复，零参及直接raise已准入类型仍单独保留。

内部 all-miss continuation 与源码显式 raise 分开，Retry 保持同 activation；异常 Frames 在 V1 中只能从唯一 owner 历史派生。CI012原A/B/HOT显式JIT/Native×PIC十二run及C/D四编译拒绝已通过；原默认frames仍失败。新候选必须同源通过真实无flag整流与域外对照，不能用结构或离线自测替代。见[ADR0143](adr/0143-generator-trace-default-cutover.md)。

### 普通JIT source-bound首次Import父路径候选（ADR0144）

实际kind1普通父子且目录相干的首次miss读取父当前path：精确空list/tuple为MNFE，同值新list/tuple及[d,d]合法。先cache/父二查、实际getter、finder边界和来源证明，再判路径；None/未知路径/协议/跨root明确NI，不假报不存在。cache命中含State1不重查。

find_spec父导入共享唯一初始化但保strict发现合同，避免重复getter；父spec圆环协议、kind0/2及来源歧义未扩域。CP已测，C#/JIT/完整门/旧Native未验，四目录pending，见[合同](source-import-paths.md)。

单成员Legacy ImportAttr同名MNFE进入第二属性/cache阶段，正文已挂父值优先；正常已初始化kind1源的最终ImportError补父name/path及含路径消息。可写name/file/spec诊断、循环消息、多成员fromlist相位与实例Relative旧formatter未修，不扩大compiler ABI。host登记子名须为单路径分量。新增caller C#与真实JIT门仍待执行。

### 实际来源与warning/功能式TypedDict候选（ADR0145，未验收）

新source帧让warning读取stacklevel同一帧活globals，None在消息构造/str前抑制但不跳过类别校验；缺名/非str用<string>，str子类有限payload匹配。环境去重不含可变name，module/once共altkey，过滤重设刷新。只承诺普通精确str元数据键域，不宣称PyDict查找无任意用户回调。

Main/Dynamic功能式TypedDict读执行入口快照/真实可写function.Module，raw identity与一次truthiness保留；仅AttributeError及子类转事后同env live fallback，缺键main，非None不二次bool。二级None元类默认填充与非str显示明确NI，旧正确路径不得因guard回退。Static TD继续旧文件扫描算法与重绑债；TypeVar旧内部来源接口不改。详见[ADR0145](adr/0145-compiled-source-provenance.md)。纯Rust结构门已过不代表真实C#/JIT/Native通过，来源e2e仍pending。

### JIT空资源子包发现候选（ADR0146）

JIT build/run仅可选纳入硬图普通父包同目录、resolver同位且UTF8无BOM/coding声明、解析body为空的直接子包。有限files literal调用只是提示，不替换实际callee；dead/missing/非空/坏源码候选不提前报错或执行。AOT不自动纳图，资源复制仍显式。新增登记不再改变新Legacy V1 Static TD的词法归属；该词法值并非actual Function.Module，Static rebound/定义前globals改名旧债保留，旧host/Unknown仍原算法。新产品及完整门未验，见[ADR0146](adr/0146-empty-resource-package-discovery.md)。

### str.expandtabs 有限候选与宿主容量（ADR0148，未验收）

统一窄绑定、一次类型级index与码点两遍扫描；空串/无tab仍转换，C-int越界为OverflowError。
输出超过.NET10真实上限0x3FFFFFDF个UTF16单位明确NotImplementedError，消息为
`str.expandtabs: result exceeds managed string capacity`；这是新API宿主偏差，不宣称CP容量等价，
不执行CP巨大分配，也不引入1M人为阈值。实际OOM沿既有宿主策略，未新增MemoryError映射。
有效代理对一列、孤立代理保值，只有CR/LF清列；独立代理拼接D009及int派生布局仍pending。
普通dict重复keyword/任意mapping展开和通用属性协议旧债不在本切修复。bool-index弃用警告必须
保实际过滤/error/caller位置与stderr重入/原异常身份；真实源码与JIT/AOT尚未验证，不能登记项目
晋升。详见[ADR0148](adr/0148-string-expandtabs.md)及pending源码tests/fixtures/text_expandtabs。

### str 五搜索码点窗口候选（ADR0149，未编译验收）

count/find/rfind/index/rindex 共用绑定与码点窗口；start/end先后转换后验证needle，None与大整数
饱和、空needle越尾/反向窗、非重叠count及命中两端代理边界分别处理。冷类型槽与expandtabs
共享调用而不共享C-int转换；affix只共享纯Offset。真实属性override、D009/int派生布局和warnings
既存失败边界保持；C#/JIT/AOT、完整保护及Markdown尚未验，见[ADR0149](adr/0149-string-search-windows.md)。

### ADR-0150：封闭分发快照候选边界（待验收）

--distribution-metadata以显式根完整快照替代该产品的发行版发现环境，不实现动态sys.path。未配置不是空，首次metadata import绑定导入函数并锁定runtime域配置；owner/payload冲突拒绝。普通导入只新增精确字符串域，自定义name/相对package或字符串子类不跳过用户协议伪装兼容。默认导入、原搜索窗口/core/warning不变。

ADR-0150修订002：metadata新增可导入性不代表无配置可发现；未实现高级属性保持AttributeError/from-import失败，防止占位吞掉ImportError fallback。分发文件读取有平台限定末端nofollow与句柄身份核验，仍不是恶意并发下的原子快照。

### textwrap.dedent 的有限owner状态（源码候选，未产品验收）

正常绑定后，首次准入→whitespace Pattern身份→raw字符串类型及空白行归一→leading Pattern身份
→共同前缀→按需当前同一re.sub，顺序不可互换。无margin不读re/sub，但不能绕过两private阶段。
无变化exact str保identity，str子类不调用覆写并返回base str；只按ASCII space/tab、LF处理。
新四名只归真实模块owner，旧三导出仍归原字典；保存别名与旧工厂读取不失效。
源码re成功/导入前非规范compile/flags/有限backend挂载只令新dedent NI，实际依赖导入异常原样传播。
private字段/re替换普通赋值成功，dedent消费域外值NI；当前同一re.sub保3pos、返回与异常原对象。
公开compile/MULTILINE在首次绑定后改变不重新拒绝；私有backend整体替换及完整CP导入hook仍域外。
stock re保原pattern16384、译后主体200000字符及单次match2秒预算；前者不代表16379空格margin可用，
不宣称实际最大接受值，也不在自定义sub前统一限margin。完整__getattribute__ trap与大margin CP成功例独立pending。
CP正例pending与NI负门分开；本地CP自检不计产品验收，见[ADR-0151](adr/0151-textwrap-dedent.md)。

### 十进制百分号宽度候选的宿主容量边界

只扩通用str百分号d/i/u的ASCII flags与literal width，复用既有数值转换和mapping顺序。
全输出按.NET v10.0.14最终string的0x3FFFFFDF UTF16单位逐项差值计长，
数值转换后、填充分配前超限明确NI；词法width超过long.MaxValue仍先报ValueError。
此为宿主表示偏差，不声称CP同输入NI或OOM时序等价，也不保证容量内物理内存充足。
既有无修饰常用路径不缩域；precision/star/其它specifier及bool转换警告边界保持。
实现与新增测试尚待C#/JIT/Native及真实未改入口验证，不增加项目通过数，见ADR0153。

### KeyError默认域构造有限验收（2026-11-10）

仅KeyError的直接构造与普通值读取接入通用LoadDefaultBuiltin冷ABI，读取真实共享默认字典，
先固定callee再求完整参数，复用位置异常工厂；零参/None/空串不混同，原对象不先转消息。
其它异常、内部ForKey、删除回退和现有locals/free/globals/InstanceGlobals owner路径不改。
静态custom builtins的完整捕获、静态except的动态重绑、用户异常repr及ForKey展示时机不晋升。
`fefe3954155be47e99f163cfc6fe1d6c1c437426`的CI42907658383已验20/20 CP/JIT/Native及搬迁，
两策略make check退出0、原S1 38项与ABI1700保留；整CI仍有两个旧失败，默认项目矩阵11/8/1。
见`tests/cases/keyerror_construction/README.md`，不泛化其它异常或增加项目分子。


### TreeBuilder状态机候选（产品待验）

真实节点事件、默认非空dict别名、空dict分离、显式Element复制；close不flush/不验栈，
end忽略tag且空栈前先flush。第二根先flush并清tail目标后抛真实ParseError，不回滚已发生变化。
六组CP参考冻结不等于产品通过；原TreeBuilder pending、旧callback traceback红项不变。
新SyntaxError/ParseError只开放零/单精确str消息，零参str为`None`；位置协议、非str消息、字段写删、
用户派生明确NI/E0100。builder的用户factory、非bool flags、非精确str数据/追加、非精确dict/string键
为显式NI域外，不是假称CP同错。稳定ParseError catch所需的公开异身份重绑提前NI，同值可赋回；
其它ElementTree旧重绑行为不封禁。成本与全部边界见[ADR0154](adr/0154-treebuilder-state-machine.md)。

### ADR-0155候选：有限JIT来源发现边界（尚待产品验收）

pilot普通JIT可准备固定catalog与literal提示候选；提示不证明调用目标或可达性，候选
不会提前初始化或改变native身份。真正Import/find_spec遇需要替换的已缓存native父或
认证身份冲突明确NotImplementedError且零发布。被标记不可执行的soft源码自身零正文，
实际加载NI，成功父/调用方副作用保留；不承诺精确SyntaxError/IndentationError/位置字段。
自动metadata为入口/-I直接根的完整静态环境；不可用只在实际查询Require时报NI，不返回
假空。未规划entry-point目标可明确域外，但不覆盖已有身份，load仍实时使用重绑callee。
源码文件使用最终部署真实路径，普通JIT未承诺任意搬迁；ExplicitOnly/AOT/fixed不自动开启。

### 显式 Instance 直接 globals（ADR-0158，未验收候选）

新增独立 opt-in `--instance-direct-globals`，仅普通显式Instance中的零参直接
Name调用使用真实callee/context冷分派，返回module.__dict__/function.__globals__
同一真字典。裸builtin值、非零参、推导式保持编译边界，间接无context标记为NI。
Default builtins新增稳定普通callable；删除该键为NameError，重绑遵守真实值。
默认项目、Legacy热ABI、AOT类域未扩大，源码实现不等于JIT/Native验收。

### traceback 当前异常文本窄接口（Legacy）

`traceback.format_exc(limit=None, chain=True)` 与
`traceback.print_exc(limit=None, file=None, chain=True)` 读取真实当前 handler 异常，
保留 cause/context，`chain=False` 只输出本体；正整数 limit 取外层帧，负整数取内层帧，
零只输出异常文本。`print_exc` 默认选择调用时的 `sys.stderr`，显式 file 使用真实 write，
不吞 writer 异常，也不关闭/刷新用户文件。无当前异常输出 `NoneType: None\n`。

这是既有 Legacy 渲染器的有限接口，不是完整 traceback 模块兼容：默认帧文本仍只含
文件、行号、函数名，不加载源代码行、不画位置指示；既有长异常链深度保护保留。
尚不支持自定义 limit 数值协议、`sys.tracebacklimit`、异常 notes、ExceptionGroup 或
frame/traceback 对象 API。V1 产品域明确以 NotImplementedError 拒绝观察，不调用终端
接收器或篡改 trace owner。零帧 CP 差分与含真实帧的测试分别验收，前者不能证明默认
完整文本相等。

### operator 二元函数与普通对象富比较的有限支持

`operator.add/iadd/eq/ne/lt/le/gt/ge` 仅接受两个位置参数。`iadd` 复用语言增量赋值，
保留 list 别名和用户 `__iadd__`，其 NotImplemented 回退仍复用既有二元入口。
普通无特殊布局对象的比较共享一个原始值协议：右严格子类先反射、NotImplemented
继续另一侧、显式 `__ne__` 与缺席时的默认取反有区别。operator 返回该原始结果；
语言现有 Compare ABI 仍在同一协议出口求真值，**没有**改变 MIR 比较结果类型。
因此 `bool(a == b)` 的分派可对齐，但直接 `print(a == b)` 对自定义非 bool 结果
仍是旧偏差，不能宣称所有 Python 富比较表达式兼容。特殊布局和原生对象仍走原有
专用比较路径，未据此扩张为其自定义非 bool 返回兼容保证。

算术仍保留旧 Binary 左槽优先于右反射槽的已知偏差，尚未补全右子类反射优先；
operator 不另造一套修补分派。`operator_reflected_subclass_pending.py` 明确保留该
CP 差分失败边界，普通无子类的左右 NotImplemented 回退另有通过用例。

### 普通空 slots 与 ABC 固定槽的有限布局

普通类的空 `__slots__` 现在参与真实布局：无字典祖先的空槽实例不能新增字段；未声明
slots 的后代恢复实例字典，有字典祖先则继续保留字典。canonical MappingView 的
`_mapping` 使用独立固定槽，不进入 `__dict__`，同名字典项不能覆盖数据描述符。
不相关固定存储祖先产生布局冲突。非空用户 slots 仍明确 NotImplementedError。

本轮仅 slots/ABC 族开放 live `__dict__`，不扩大旧无 slots 普通类的既有反射边界。
返回真正字典，别名修改立即可见；赋值只支持 exact dict 引用替换，dict 子类替换明确
NotImplementedError，非 dict 为 TypeError。删除 `__dict__` 重置字典，不清空旧别名。
字典内的 `__dict__` 键不改变结构属性。类 `__dict__` 覆盖/重绑与该族实例 `__class__`
重绑明确不支持。真实 slots 族完成后修改 `__slots__` 仅改变类元数据，不重新布置实例。
旧无 slots 祖先晚设不受支持的声明（如 None）仍受 S1 家族能力守卫拒绝；
此为保留的有限实现边界，CPython 此时仅改变元数据，不会拒绝派生类使用。

新族暂走属性及方法 PIC 冷回退，避免直接字典修改绕过缓存失效；dataclass 直接数组写
构造计划不准入新族。旧 typing.IO/Generic 专用布局合同不因此改变。此切不宣称完整
slots/ABCMeta，也不宣称性能零成本：PyInstance 新增一个惰性字典引用字段。

#### 运行时数据类的固定槽（CPython 3.12）

`import dataclasses as dc` 后，普通模块级纯字段根类可用 `@dc.dataclass(slots=True)`
或 `New = dc.dataclass(slots=True)(Raw)`。先在旧类生成方法和字段表，再用相同的
基类创建新类型，不继承旧类。新类持有自己的字段描述符，没有实例字典；原类仍
沿用旧布局与既有反射限制。两类共享生成函数和字段表，不共享实例或类型身份。
支持普通布尔 `init/eq/frozen/kw_only/match_args`、默认值与工厂，沿用默认 repr；
不生成冻结类的完整反射方法。冻结替代类对未知字段写删按 3.12 的 super 错误处理。

仅接收非双下划线开头的 ASCII 字段名和已解析的普通类型注解。显式槽、继承、
词法工厂、特殊布局、自定义方法（含捕获原类的词法 cell、零参 super）、描述符和
构造钩子不在此合同内。不会依据名称为第三方工厂模拟 `__new__` 或 `__init_subclass__`。
静态导入别名在 `slots=True` 和上述选项均为布尔字面量时也走真实工厂，仍拒绝
继承数据类和重复标记。见 `stdlib/dataclasses_slots_import.py`。模块顶层普通根类的同名赋值
`Raw = dc.dataclass(slots=True)(Raw)` 经已支持的动态绑定槽发布新类型，赋值前保留的
别名仍指向原类。此例不放开任意基类、局部类或动态工厂。见 `stdlib/dataclasses_slots.py`、`PyDataclassSlotsTests.cs`。

#### 未装饰的普通直接子类与固定槽数据类

这里只修复已能经普通表达式基类入口创建的子类，例如模块限定装饰器
`@dc.dataclass(slots=True)` 生成 `Base` 后的 `class Child(Base): pass`。
子类不重新装饰、不另声明槽或方法，继承父类的真实成员描述符、构造函数、比较、
哈希、字段表和冻结检查；新增普通注解不会变成构造参数。子类恢复独立实例字典，
不复制父类字段表或槽声明。重绑父类的 `__slots__` 不重排已冻结的布局；改绑、恢复
成员描述符及同名实例字段仍按当前类链解析。冻结子类未知字段沿用 CPython 3.12 的
`super` 错误。类对象浅深复制保留身份；实例复制仍明确拒绝，不模拟 pickle。

此合同不扩大静态数据类继承标记、动态基类和词法工厂的准入。固定槽数据类及此类
直接子类不允许后置改绑构造和属性钩子或替换字段表；再次装饰、再次派生及自定义
构造协议不支持。未声明槽的数据类基类仍不在此合同内。见
`stdlib/dataclasses_slots_child.py` 和 `PySlotDataclassChildTests.cs`。

#### 精确 set 方法族（ABC 项目验证配套）

`isdisjoint/issubset/issuperset/copy/update/intersection_update/difference_update/symmetric_difference/symmetric_difference_update` 采用统一直接/PIC/保存方法绑定；`union/intersection/difference` 接受零或多个 iterable。非集合源遵守 CPython 3.12 的短路消费，update/difference_update 失败保留前缀，intersection_update 失败不替换原集合。现有 HashSet 未暴露缓存 hash，精确 set/frozenset 源含用户 hash 的复制/查询、以及需复用缓存 hash 的交集/对称差用户对象域明确 NI，不用重复用户回调伪装兼容；一般 iterable 的 update 复用流式 SetExtend。未扩展 frozenset 自身方法表、set 派生、根类型未绑定描述符或 pop，未宣称成本不变。


### 原生裸 return 的 None 身份（新 dev 集成）

动态函数和方法的裸 `return` 使用与显式 `return None`、动态落尾相同的 None 单例，
不能把整数零写入 object 返回槽。回归覆盖身份、关键字方法调用、带标注混合返回
以及 finally 中的裸返回；静态 Unit 和明确 int 返回保持原合同。
本项不改 CPython provider 或 C ABI；NativeAOT、混合域与完整门禁另行验收。

### 原生函数自然落尾的 None 类型（新 dev 集成）

带标注普通函数的可达自然落尾作为隐式 `return None` 参与类型检查；与静态返回类型
不兼容时复用既有整函数动态降级，不伪造 i64 零值。结构分析合并分支、循环零次/耗尽
与 break、except/else、finally 对转移的保留或覆盖；嵌套函数返回不属于外层。
完整分支返回、循环后明确返回及已证明不落尾的 `while True` 保留静态资格，仍受其它
类型条件约束。未知控制流保守允许落尾，不折叠 `if True`、不识别 `while 1`、不证明
for 非空或 except 不匹配；可能额外整函数降级并产生装箱，不能称为性能提升。
调用者传播沿用既有最多 16 轮固定点；本组只验证单层调用者，不宣称任意深度调用链。
本次类型单测、类型/MIR结构及固定 CPython 3.12.13 同次 JIT 差分通过；NativeAOT、
混合域、跨平台和完整门禁未由本组验收，未修改用户 CompareChain/provider/C ABI。

### 原生 str.translate 与外部对象边界（新 dev 集成）

原生字符串支持整数码点查表，LookupError 保留原字符、None 删除、整数/字符串替换；
直接、保存、prepared 与根描述符入口共用实现。吞掉的 LookupError 回调恢复编译帧深度，
其它异常保持身份/上下文；只对本层新建错误调用既有 PrepareRaise，不修改外部异常同步。
ASCII 缓存、扩展替换和删除段的查表次数由固定 CPython 3.12.13 同次行为测试覆盖。
继承 D009 的 UTF-16 代理分组边界，不宣称完整 Python 字符串身份或任意版本回调合同。

当前只接入原生映射域：外部 `IPyForeignObject` 表（包括空输入）以及原生表返回的外部
包装值明确抛 NotImplementedError，不运行其隐式标量转换。该限制不能计入 provider
兼容率；真正的 CPython 表/包装 str、bigint 与生命周期接入留给 provider 工作，未改
foreign.Item、转换规则或 C ABI。真实混合域和 NativeAOT 另验，本组负例只验证中性
边界拒绝、零外部回调以及活动异常/调用帧保留。

### 原生字符串整数下标与 warnings 回调（新 dev 集成）

精确 str 和 str 派生默认下标共用整数转换，整数/bool 快路保留；原生用户对象通过类型
`__index__` 槽调用一次，实例同名属性不替代槽。bool 返回沿既有 warnings 机制发出
DeprecationWarning，非整数返回报 TypeError，超大整数报保留原输入类型名的 IndexError。
本组不扩展其它序列 API，不改变已有 foreign 首分支或 provider 标量转换。

warnings 的 error 筛选对同一 warning 调用现有 PrepareRaise，保留活动异常上下文；
默认输出吞掉 Python OSError 时只恢复编译回调帧，真实传播错误保留 write 帧。
新版 PyErrors 的外部异常同步与 handled-scope 合同保持不变。纯原生 JIT/中性合同
的测试不能代替真实 libpython 混合域、NativeAOT、跨平台或完整门禁验收。


### 原生协程状态机显式候选（ADR-0210）

Cargo feature `native-coroutines` 开启原生 async def / await 首切；普通编译维持 E0100。
函数创建只绑定参数并保存独立状态，函数体由 CIL 恢复入口惰性执行。await 使用类型级
__await__，返回对象必须已经是迭代器，保留委托终值、send/throw/close、原异常身份和
跨暂停 finally。协程不能普通迭代，完成后重复恢复及活动协程重复 await 按独立协议报错。
协程自身 PEP 479 与子生成器错误保持各自来源。调用参数里的 await 会触发暂停前
方法绑定和混合星号实参快照；双星号映射与 await 混合的调用继续明确拒绝。

async with 与 async for 的后续实现见下节；异步生成器/推导式、零参 super 跨暂停上下文继续明确拒绝。
纯原生域仍没有完整调度、IO、contextvars 或未 await 析构告警。显式 feature 与 stock
实例模块同时启用时，[ADR-0245](adr/0245-stock-cil-coroutine-task-bridge.md) 已验证由原版
CPython 事件循环、Task 和 Future 驱动 CIL 协程，覆盖定义点状态、contextvars、取消与清理。
跨域协程使用真实 await 协议槽，但不等同于精确 `types.CoroutineType`；`cr_*` 和函数协程
反射继续待验。模块级捕获外部 Task 错误后的 carrier 回收仍有独立待验输入。
候选 Runtime 没有 CPython ABI 依赖，既有产品 3.9–3.15 版本范围保持。
固定 3.12.13 是同次差分配置；本机 3.9.25/3.12.13/3.13.3 三组源码输出一致。
本切已通过 macOS arm64 JIT 差分与 cleanup 原生 AOT 删除输入/构建目录后的中文空格搬迁。
其它平台、onefile、性能及 C3 完整调度门另验，候选默认关闭。


### 实时函数默认值与跨模块通用核心（ADR-0212 / 0214）

函数默认值为真实可替换/删除 tuple 与 dict，保留容器及元素身份，后续调用按当前状态
绑定。只读元数据同样进入冷状态；未观察的窄普通函数可在实际函数身份守卫后填默认槽
并直调，callee 和所有显式实参仅求值一次。共享签名不会传播函数实例的默认值修改。

多源码图中准入的普通 typed 定义拥有一个私有通用 CIL 核心；Python 函数对象、签名、
来源、默认值与 def 求值均各一份。Binder 成功且补齐缺省参数后进入通用体，体内调用
按实际函数对象的冷登记继续分派；原完整供参的 typed ABI 与边界保持。
单源码未知外部反射、闭包/实例/状态机的 typed 特化恢复继续另切，见 ADR-0214。

### 原生 async with 与异常 traceback（ADR-0215）

显式 native-coroutines 候选以真实 await 推进 __aenter__/__aexit__，类型级协议查找
忽略实例同名覆盖；enter 成功后才进入保护区，as 赋值/解包失败也调用退出方法。
同步 with 同步修复该清理边界。退出可跨暂停、抑制原异常，或以新异常覆盖；finally
内部 guard 与源码匹配 except 使用不同传播通知，保留当前异常 token。

本域异常的 __traceback__ 与退出方法第三参读取同一真实链头；普通帧按实际激活区分，
生成器跨恢复保留同一帧身份。显式 raise 添加传播头，bare raise 保留原指令帧行为，
未启动生成器/协程 throw 使用真实定义行。公开 tb_next 可写并拒绝循环；异常头的赋值/
删除目前明确拒绝，用户异常子类不能通过实例字典覆盖真实头。foreign 异常保原协议。

冷视图开放 tb_next/tb_lineno/tb_frame、f_lineno、f_code.co_name/co_filename；未知
字节码、局部变量、完整 frame/code 字段明确拒绝。未知宿主来源不借共享 signature
伪造代码身份。普通调用不创建帧对象，TraceV1 与既有异常文本保持独立合同。
事件循环、IO、真正调度取消和 contextvars 继续属于后续阶段。

### 原生 async for 的耗尽边界（ADR-0218）

显式 native-coroutines 候选在循环前调用一次类型级 __aiter__，每轮重新取得类型级
__anext__ 并等待其结果。只有 next 与 await 产生的内建 StopAsyncIteration 及其子类
触发自然耗尽；目标赋值、循环正文、清理与 else 的同类异常继续向外传播。
break 跳过 else，循环本身不隐式调用 aclose；throw/close 沿真实委托与清理链执行。
实例同名属性不替代类型槽，槽绑定失败与方法执行失败按不同来源报错。
合成控制流不覆盖真实源码行号，动态 while 的零次执行与删除局部不发布虚假的已绑定事实。
候选与既有普通生成器保持独立；异步生成器、任意 __getattribute__ 与动态异常别名基类
仍有单独 pending 输入。macOS arm64 JIT 与七组真实 NativeAOT 删除输入搬迁已验收。

### 原生签名值对象与跨域反射（ADR-0219）

原生 inspect.signature/unwrap 从 canonical 函数的当前默认值、注解和装饰器链取得签名，
不执行函数体；Parameter/Signature/BoundArguments 支持五类参数、bind/bind_partial、
apply_defaults 与实时 BoundArguments 字典。既有签名快照保留原 default/annotation 对象，
后续替换函数元数据只影响新快照。读取默认值参与既有冷观察状态和直调守卫失效。

显式 CPython inspect profile 使用真实宿主 Signature/Parameter/kind/empty 身份及受信 slot
schema，保留用户替换 API 后的实际对象；未启用 profile 的旧诊断保持。普通 CIL 函数
没有 CPython CodeType；仅有编译器受信模块级普通函数种类时，外部分类按 opaque callable
协议观察缺失 __code__，生成器/协程/未知来源保持明确边界。字符串求值、3.14 延迟注解
与完整 code/frame 留待后续。纯原生、桥和三个框架消费者的范围见 ADR，原复杂项目闭包
仍按 C4 独立验收。

#### 内建 type 的查询和调用绑定

只有精确的 `type(x)` 位置调用走原类型查询快路。无参、多参、关键字、星号和暂停实参
要保留求值和绑定错误；`T = type` 后的一等调用同样识别真实内建对象。同名普通函数
不套用 type 的关键字规则。多个 `**` 按映射逐段冻结和查重；连续显式关键字是一组，
本组内的值全部求完才合并，重复会阻止后续组求值。只对可提前捕获的真实目标提供该
保证；单个末尾 `**` 不额外准备分组状态；跨组调用只为真实内建 type 分配查重字典。
任意延迟方法解析、用户映射协议、自定义键不在保证内。见 `stdlib/type_binding.py`。
三参构造需要独立布局合同，不能丢弃后两项而返回第一项的类型。

三参 `type(name, bases, namespace)` 首切接受精确字符串、空元组或单个 object/已完成的
普通用户父类、普通字典；返回独立新类，浅拷贝字符串键命名空间，保留真实父类、原方法、
注解对象与可变值身份。实例有独立可读写字典，不伪造槽声明。普通元数据支持
`__module__`、`__qualname__`、`__annotations__`、`__doc__`，显式命名空间优先；否则只在当前已认证的
函数或模块帧活读 globals 的 `__name__`，不向外搜索；来源未知或缺名明确拒绝。
沿用既有普通类反射边界
（类字典仍为快照，并非活 mappingproxy）。多继承、特殊布局、外部元类、用户描述符、
自定义构造/属性/子类钩子、类 cell、不支持的命名空间协议及再做 slots 数据类转换
均不在此合同内；不因此解除原静态数据类继承守卫。见 `stdlib/type_creation.py`、
`phase2/type_creation_owner.py`、`PyTypeCallTests.cs`。

#### 显式原生类型工厂的词法类单元

编译时启用 `native-type-factory` 后，静态模块顶层的已签发空槽类可捕获真实
`__class__` 单元，并使用显式双参数 `super`。类体执行时单元尚空；原类创建成功后只写入
一次，先于装饰器应用及公开绑定。子类继承方法与同域重建复制原方法，都不把其单元改写为
继承者、重建结果或后来同名的类。失败后的新一轮创建不会复用旧单元。

装饰点只接收实际绑定身份可静态及链接后验证的直接函数。同名重绑、动态装饰表达式、
自定义元类构造或初始化、描述符与子类初始化钩子、弱引用和其它布局均不纳入本切。
这不改变默认三参 `type` 或普通类的原有边界。独立用例见
`tests/aot/owned_type/factory_cell.py` 与 `factory_bare_cell.py`，不代表第三方包通过。

### 默认原生硬源的缓存子绑定
父包查缺后从已完成缓存读取子对象，不是新导入，也不得给当前父实例重新发布。注册资格只针对同一物理树、当前注册引用和两个执行初始化器。对发行时已经没有物理源码位置的 OneFile，绑定事实在链接时经硬源验证，由实际生成的成员引用传递，不改公开 __file__，也不随同名重注册迁移。普通导入的冷初始化、部分初始化的旧循环规则、外部 provider、位置缺失的手工旧登记以及未证明的文件竞争均不由此认定。
同名模块/包的拒绝是保守门；拒绝代表保留旧行为，不代表该输入本来正确。验收覆盖单模块与子包两条独立重试、None 覆盖，以及两个真实锁定项目的双 CP 字节对比。两个独立的默认错误（点分 as 绑定以及多个命名 fromlist 先准备后写回）需分别验收；此项不声称修复。

#### 普通根类的类体局部导入

默认旧模块模式下，模块作用域内唯一无基、无装饰、非特殊名字的普通类，可在自身
类体及其 if/elif/else 中按源序执行绝对 `import a`、`import a.b`、`import a as b`
（同一条语句的多个项逐项执行）。运行时复用原生导入解析和真实模块缓存；每项成功后
只写实际类命名空间，点分无别名绑定真实顶层包，带别名绑定真实最终模块。条件分支
使用原类作用域合流，未执行的导入不执行，类方法不闭包捕获类命名空间。类体成功、
普通类终结和既有类钩子守卫成功后才发布内部身份与同一真实公开槽；失败保原模块名字。
已有基类/装饰器/专用布局、模块实例/provider/词法嵌套类、from/star/相对导入与
私有/特殊名字依旧不扩权。见 `tests/aot/class_namespace_imports`，不据此宣称第三方包通过。

#### 普通直属类的单for生成器表达式RHS

仅模块直属唯一无基、无装饰、旧原生普通类的直接单名字赋值RHS，新增一个同步
单`for`、名字目标的真实惰性 generator expression。外层表达式按原有求值顺序
（包含普通调用和元组星号）；最左 iterable 在当前类namespace内立即求值并转为
内部迭代器，元素与过滤器由既有模块父作用域的独立隐式生成器状态机按消费执行。
同名类属性不构成闭包，循环目标不泄漏，消费时模块裸名仍服从其原实际绑定。
RHS 完整求值才写该属性，实际普通类终结、既有 hook 守卫成功后才公开内部及模块类名；
尚未完成或失败不能让隐式函数读到未发布的新类。方法默认值、条件内赋值、标注赋值、
其它推导式、多个/异步for、walrus、lambda、隐式class cell、词法/provider/特殊布局
保持旧拒绝。未新增生成器反射元数据、任意运行时代码或CP业务授权。
独立实物见 `tests/aot/class_generator_scope`。

### 普通原生模块急切注解候选（待物理与完整门验收）

- 仅 Linux 默认真实普通硬源码和脚本入口，由实际模块级 AnnAssign 触发；未来注解、
  实例/外来/固定绑定/目录提供者、包本身、计划中的星号导入源与其接收端沿用旧合同。
- 模块前言真实创建一个字典（含未进入的分支）；简单名称先执行并写入可选初值，
  再执行注解表达式，向当前实际 `__annotations__` 写入，未提供初值不发布名称。
  非简单目标仍按宿主表达式/赋值顺序求值，不写入简单名称字典。
- 普通模块变量的布局来自实际右值/数据流而非注解表达式的值。元数据槽可重新绑定，
  当前映射的正常下标存储和异常行为仍由原生 runtime 提供。
- 保留普通模块 metadata 删除、无注解模块的懒建属性、动态命名空间与星号图权限的边界；
  不因新注解能力扩大这些路径。完整的属性删除/懒建语义亦须分 CPython 3.9 和 3.12 验收。

### 急切注解普通星号源的独立发布模式候选

- 仅真实已认证普通硬文件、实际模块急切注解或其已认证星号依赖允许新流；原有可证明的
  静态/普通流/隐藏键流、显式名单、包 facade、实例与外来域权限不改变。
- 无 RHS 的简单名称只改变实际注解映射，不代表首次公开名称插入；已绑定同名注解不重排。
  只允许真实语法声明且证明未写入的精确公开预留槽；其它未证明槽继续拒绝。
  注解 RHS、目标以及映射访问实际执行，仍由同代公开 setter/初始化槽写入收据复核。
- 专用新 ABI 确认真实模块注册代际、缓存和同序列，不能与旧 flow/hidden 互用。
  合成 `__annotations__` 前言直接槽写不是公开键；外部模块协议修改、新公开键或重入、缓存
  身份变化依旧在目标任何公开写前拒绝。失败重试须实际新模块新收据。
- 不承诺当前剩余星号图的通用动态 `__all__`、包命名空间、future 版本差异、动态反射和
  class/异常/类型静态身份重叠；原不支持边界保持。物理搬迁、完整门和固定项目待验。

### 普通流星号覆盖真实导入别名（独立候选）

- Linux 默认原生普通硬源的脚本与 ModuleFile 中，已认证的普通 flow、hidden 或 annotation flow
  来源可覆盖唯一直属普通导入绑定（含别名、在星号前或后执行）。同一实际模块槽可以接收多个
  经证实的流星号位置；不假设来源模块名或被导入值相等。真实导入语句、每个星号位置、MIR
  动态导出与最终实际模块访问器必须使用同一槽。不变更旧同源无别名静态重叠合同。
- 执行继续使用原专用 flow ABI：在本次冷初始化内复核真实来源/接收对象与代际、公开键顺序
  及活值，再按序写入实际动态 setter。先前捕获的对象不替换；零值、None 和别的活对象为
  真实绑定，而不是缺键。已完成来源同键改值不重新排列首次插入；另一次星号重新读取。
- 不撤销已有静态异常身份；有实际静态 class/异常/descriptor/fromlist 等消费者的冲突继续
  拒绝，注解布局、条件/多次直接导入、额外写入、混入静态/显式/facade 协议同一冲突槽、
  未认证文件身份、包本身、实例及外来域仍不授予新权限。旧运行时和其它槽不修改。
- 失败清除与无未证 callable 的实际普通接收方重试沿原合同；含未证 callable 的失败普通
  Legacy 单元仍由既有独立执行状态守卫拒绝，不计 CPython 等价。独立通用用例
  `tests/cases/flow_alias`：原样双 CPython、真实 JIT、ILC PE 与 Linux x64 源删搬迁
  OneFile 验收通过正例及保守守卫，未证 callable 输入保留 pending。完整门与固定项目待验。

- 额外模块级定义并非原普通导入/星号写位；既有候选的三个条件同名 def 已真实到生成
  产物，即使当时正好得到相同输出亦超出此合同。后继在完成的 HIR 中以真实 ModuleVar
  身份核销全部写位（含分支未进入、定义发布、异常绑定、解包与海象等），只接受本模块根
  精确的已验证 import/star 位置。真正函数局部同名定义不额外限制；无星号旧路径不改。


### 精确基础数值成员（原生）
真实内建整数（含bool与任意精度载体）和binary64 float的 `real`、`imag`、
`conjugate()`、`as_integer_ratio()`，以及仅实际整数的 `numerator`、`denominator`。
精确int/float的同值返回保留实际接收者，bool的整数值返回真正int；有限float比值使用
共享的精确IEEE分解、二进制公因子约简与正分母，不做浮点近似；NaN/Infinity分别报
ValueError/OverflowError。这些成员不改变既有数值算术、比较、hash或其他转换热路。
根类型只发布实际驻留描述符，bool复用int；已验 `__get__`、保存的绑定方法、真实receiver、
元数据与只读属性。TypeError文案采用CPython 3.12（3.9的bool方法及内建类修改文案不同）。
未知布局、外部接收者及向任意用户类安装这里的新根描述符不纳入合同；不凭短名、
转换槽或CLR继承授予数值型/ABC权利。Descriptor的其它元数据及任意用户descriptor优先级仍未验。
Decimal比值、数值塔numbers、Fraction、非本切的特殊布局与complex旧边界均不扩展。

### 已签发ABC的真实元类冷反射
`abc.ABCMeta` 为独立的canonical类型对象，物理元类为type、直接父为type、真实MRO为
ABCMeta/type/object；不进入按短名登记的原生类型表或现有十八类ABC布局授权集合。
仅十八个既有规范根、contextlib的同一实际ABC父/根和真实已完成物理派生类的冻结抽象状态
授予该元类反射。`abc.ABC` 返回已有Context物理父对象，并非新造普通类/布局资格。
同名类、公开导出改绑、结构或Mapping虚拟注册不推断元类；已注册的普通类仍为type。
类值isinstance与真实元类的issubclass关系独立。外部类和未验证的动态__class__协议不猜测。
显式任意元类构造、一般metaclass关键字、用户元类、动态注册/抽象标记、元类字典/方法及修改仍未验；
现有Mapping注册与其它ABC原拒绝不扩展，不改基类声明/编译/布局授权。

### 普通包接收方的直属隐式流覆盖（独立候选）

当前 Linux 默认原生、真实单根硬源闭图的普通 Legacy Package，可以为实际直属的
`from .leaf import *` 冲突站点签发独立接收资格。只使用原本已认证的普通 flow、hidden
或 annotation-flow ModuleFile。包本身不得被请求为星号来源；不开放 facade、Instance、
外来、显式导出、跨级/绝对星号或目录/候选权限。物理包/叶/祖先源必须在本次既有 Kind1/2
真实位置选择中，且拒符号链接和额外硬链接。Kind0 或元数据锚本身不是发布权限。

每个站点复用原普通别名覆盖的实际唯一直属导入、同 ModuleVar 全部写入口、静态消费者
及链接后唯一动态哨兵字段检查。另核实际 owner/source 链接 ID、相对原名、源模式与有序键、
初始化函数唯一调用。只在真实注册完成后为同一 owner 注册绑定逐站点的 source 注册身份，
不授予具名 fromlist stamp。每次运行由实际调用者 getter 解析活元数据、核实际活动 owner、
祖先和 source 注册/缓存；未知重入或变更保持拒绝。冷子项通过现有真实路径检查和初始化/挂接，
热同源缓存不重跑也不重新挂接孤儿。最后使用原有 flow 发布收据整体核验和实际 setter，
不另建值或执行代缓存，保留源/接收方旧失败清理和成功依赖。

### 普通真实源码入口的同源闭合类图

默认 Linux NativeAOT 在真实硬脚本入口、Legacy 当前执行、无 provider 或显式实例域的条件下，
只为旧兄弟/独立根入口未覆盖的普通同源类图额外签发既有 `@linked:@live` 计划。真实先前类
定义、冻结父对象、执行来源与注册/缓存归属均由原冷入口核对；仍由既有 C3、终结与发布路径
处理。旧完整兄弟/独立根图保留原入口及成本，JIT 不变。
同源有限图支持普通 MI 后的单基派生、沿已证 MI 祖先再与普通分支合流、真实类体
method/property/classmethod/staticmethod 与已支持的零参数 super 调用。任意新类的普通布局、实际
父顺序和类体证明仍必须成立；不新增运行时或 ABI，不授予外部/动态类体值、别名父、固定槽、
装饰类、自定义构造/元类、直接词法 `__class__` 值读、重复/冗余直接祖先或两已 MI 分支合流权限。
原硬导入模块的普通 DAG 不变。四份实际普通入口回归见 `tests/e2e/phase3/m3_11_ordinary_mi_entry_*.py`。

独立根与普通单基派生分支组成的同源混合祖先亦按上述真实有序父图验证，见
`m3_11_ordinary_mi_entry_mixed_ancestry.py`。原 `print(D())` 输入已实际成功构建并运行，
但普通对象默认repr的模块限定名与进程地址仍为旧差异；不把地址归一化后的输出计作CP字节等价。

### 普通非包源码的删除重插星号发布

独立的 deletion-flow 收据仅用于实际硬选入、规范物理顶层普通文件，接收方同样为真实顶层普通文件或入口。控制流成功出口的公开键顺序必须一致；已证实际可删除槽的删除后未绑定不进入最终名单，重新绑定追加末尾。MIR 必须见到原生删除检查及同一真实绑定位或未绑定哨兵的写入，才发撤销收据；Runtime 再核当前实际注册、初始化代及 getter 未绑定，失败不伪造发布事件。旧显式名单、普通 flow/hidden/annotation、包接收方、中转及实例/provider 权限均不由新模式扩展。外部未知删除、变序条件、删除静态导入或其他未证形状维持原明确边界。

### 普通链接 C3 的规范缓存属性字典布局

在已经证明的默认 NativeAOT 有限普通 `@linked:@live` 类图上，可使用真实
`functools.cached_property` 的纯字典存储。类在原冷终结点完成描述符命名与实际
实例布局，记录其真实规范缓存对象；已经提交的缓存字典父，以及经验证的普通无槽父，
可以参与现有 C3。使用原 `SlotDictionary`、原真实有序基边与原模块执行/对象身份，既不
重复缓存，也不按类名或装饰器短名授权。正回归包括首读/第二次身份、独立实例缓存、覆盖/删除/
异常重试、字典写入、逆序与独立同名缓存、合法标量或方法重绑以及恢复原缓存描述符。

此证明与既有反射字典凭据独立；不混合反射布局、不接受固定或显式空槽、动态类型布局、未知或
用户 setter 描述符、未经验证的外部或特殊类。真正链接发布成功后的新缓存类使用既有冷版本失效
守卫；父类结构元数据污染时现存实例、保存的方法与规范描述符、写入和新构造均拒绝，移除污染可恢复。
新未签发缓存对象的后置类属性写入仍拒绝。公共类槽换为异源同名对象，即使对象本身可正常缓存、
且 from 已真实捕获，也不能借旧类来源参与派生。以上明确拒绝不是 CP 等价。
普通 JIT、原非链接缓存类、原反射字典与类来源守卫仍独立。未覆盖任意自定义描述符、
并发缓存锁或完整第三方应用，更未据此宣称性能提升。
实际边界与逐字输入见 `tests/aot/ordinary_mi/cached_dictionary_README.md`。


### 普通链接类体的真实前序 setter helper 与混合字典

默认 NativeAOT 的已认证 `@linked:@live` 普通类图，可在同一硬源码中、实际前序
普通无基 helper 根定义已经终结并公开后，按类体源码顺序执行其零参数构造站点。
该 helper 的初始命名空间只含实际普通 `__set__` 方法（无自定义构造、装饰、槽或其他
协议），而当前接收类也须具有同一真实类体的规范 `cached_property` 候选。实际
HIR ClassId/区间、MIR 导出 GlobalId、实际终结/公开/构造/原始类域别名次序逐一核销；
运行时只接受当前 Legacy 模块的实际缓存/注册/执行对象与该代独立 helper 凭据。
不通过 helper 凭据签发基类、名称、Instance 或 provider 权限；实际对象构造只执行一次，
不复制对象、重放用户构造或将别名视为下一次调用。纯 setter 图和仅继承缓存的未证
helper 构造仍保留旧静态拒绝。

冻结混合布局独立于原反射字典与缓存-only凭据。实际普通 setter/规范缓存对象共享原
`SlotDictionary`，没有固定槽或第二字典；实际 C3 基边和线性祖先仍由原权威核验。
合法方法改绑、删除/恢复已签发原对象、独立实例、保存的绑定方法与缓存、异常/失效/重试
保留真实语义。仅成功链接提交后的混合布局在原类版本失效冷路重证真实存储与协议；
添加未知 descriptor 钩子、普通父结构元数据污染等未证变更会拒绝消费，删除污染后可恢复。
这类明确拒绝不等于 CP 兼容；未认证 helper 同名外源、改变真实构造器、失败代、
显式/固定槽或混合反射布局不借本证明获得权限。任意用户构造、元类、动态源码、
property updater、缓存文档转移和完整第三方项目仍不因此受支持。未据此宣称性能提升。
逐字正回归和明确非CP边界见 `tests/aot/ordinary_mi/setter_dictionary_README.md`。


### 普通链接类有序同名 property setter 更新

在既有默认 NativeAOT 的真实 `@linked:@live` 普通类体上，现在允许同一当前命名空间
中，先声明规范 `property`（或经此前真实绝对 `from builtins import property` 绑定的
稳定别名），再执行同一个实际绑定的 `@value.setter` 方法定义。每个重复 setter 的
更新只消费之前实际存入本类的规范 property 对象；实际源码定义位置、HIR Method FuncId、
MIR 当前 receiver/原本裸装饰器/真实函数创建/单次调用和同键写入均核销，先取访问器、
再按原顺序创建新函数并调用真实原生访问器。规范 property 生成新的描述符，保留原
getter；先前原始类域别名仍持有前一代对象及其 setter，读写采用实际实例。
没有通过属性短名、继承、模块或内建回退取得 updater 权限，也不增加实例布局、C3/owner
签发或热查找路径。旧普通根/单基类和 JIT 保持原路径。

别名本身作为另一个更新目标、外部/继承的 property、getter/deleter 更新、未知装饰器、
元类/专用/slots 布局以及同一类同时引入新 setter helper 或 cached_property 的未证组合
仍保持拒绝。真实运行时在先前模块别名被改为其他规范描述符后，raw 并非真正 property，
新冷入口明确拒绝、不执行未知访问器；这是非 CP 等价的保护边界。
未据此宣称任意 descriptor、类体动态源码、完整第三方库或性能提升。
逐字正回归、保留的静态拒绝与实际外部改绑见 `tests/validation/linked_property_setter_gate/`。
