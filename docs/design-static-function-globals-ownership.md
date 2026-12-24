# 普通函数全局环境：真实 owner、实例存储与可变槽（设计草案）

状态：只读诊断后的设计，不是已实现能力。基线为已验 v16
`d581c7ca9a462d395468c0f80effa7d8572b6319`，tree
`b7059e6ebbcd73fd5639970efbca91ba6120a08a`。
`09ba8a92efd3e5d4214f9f9198c96778fb56143d` 是独立验收的普通 nested-direct
Instance owner/公开 cell 候选，尚未进入该基线。不得以内含关系推断 v16 支持它。
`f5bcd15e` 的 sys.exc_info 竖切同样独立；本设计不依赖其合并。

## 已核实的边界

[真实 v16 诊断 51482250090](https://github.com/laull9/RyuPy/actions/runs/51482250090)，
test-only `a87315983588dc05795e4d555070f9e4ef14298e`，五个实际 Linux x64 OneFile 搬迁，
固定 CPython 3.9.25/3.12.13、JIT、真实注册与实际 ILC、删除全部输入、第二 loader 审计。

| 场景 | 实际 v16 行为 |
| --- | --- |
| 唯一直属普通已证明函数反射 | origin 确实 RegisterInstanceSourceLocated，ordinary-reflected-namespace；函数 __globals__ 与 module.__dict__ 为同一活字典。字典重绑 callable 影响后续动态调用，旧 from-import 引用仍原对象；module setter 反向更新字典；新增、删除、NameError、恢复、只读属性与 typed 对照均与两版 CP 相同。 |
| 通过普通 helper 返回的 opaque alias | 实际 Legacy；正常函数身份、用户同名属性和可变 __module__ 均未改 owner，读取 __globals__ 明确 NI。 |
| 普通 nested factory | 实际 Legacy；正常调用及已有公开 cell 身份先通过，__globals__ 明确 NI。 |
| 真实跨模块装饰器返回 nested wrapper | 实际 Legacy；wraps 后 wrapper.__module__ 与原函数均是 __main__，实际 CP wrapper globals 却属于装饰器模块。正常调用与 cell 先通过，__globals__ 明确 NI。 |
| 首次失败已逃逸的 nested 函数 | 实际 RegisterCallableRetrySourceLocated，旧函数继续读 old/旧 cell；静态 globals 和失败重试明确拒绝。CP 则各代拥有不同字典/值。不能为反射删此保护。 |

因此“五个诊断成功完成”不等于五个兼容通过。原 retrying 1.4.2 也只作为冻结真实入口证据：
`f5bcd15e` 实际输出 `event ready 2 fetch` 后在 wrapper.__globals__ 静态环境处明确 NI，
不以包名开门，不删其后续 closure/owner 断言。

## 1. owner 证明与 direct_globals 语法能力分离

现有 `PyFunctionMetadata.__globals__` 仅从真实 `PyFunctionOwner` 委托 target
取得定义执行的 `State.View`（另有独立显式 FrozenForward 自有 dict）；不从 __module__、
qualname、导入名、当前 sys.modules 或 getter 推断身份。保持该权威。

`09ba` 真实 `NestedClosureSource`、MIR 同源 `MakeFunction` / hidden context / Env 核销
当前同时受 `direct_globals` 限制，这是原先“源码已有直接 globals() 且旧静态 E0100”
的窄试点。后续在该能力实际合入后拆开两个正交证明：

- **ordinary nested owner source**：源必须是实际硬普通 ModuleFile、真实 canonical 文件
  与本次 parsed source/index、编译计划确为 InstanceGlobals，排除入口/包/catalog、provider、
  foreign、星号/不透明源、特殊 class layout、未证 typed/async/generator、隐式 classcell/super。
  证明是 `ModuleEnvironmentPlan` 的私有类型化 ticket，不按 reason 字符串授予。
- **direct globals syntax**：仅控制直接 globals() 的编译器 lowering 是否有效；不是函数归属、
  cell、C3 或其他属性的授权。不得为获得 owner 存储而打开未被支持的其它语法。
- **定义点与执行身份**：真实源码 code token、实际 `RegisterInstanceSourceLocated` 和执行
  State，编译器实际 `FnId`/签名/MakeFunction、已支配的捕获 context、隐藏参数及原始 Env。
  普通同步函数公开 cell 仅在同 source/code/state、真实工厂和实际签名/捕获槽布局核对后登记，
  多次公开读取引用同一已有 cell 与原始 Env 值，不复制、不循环回查当前缓存。
- `__globals__` 返回此 State 唯一真实 PyDict；`__builtins__` 保定义点捕获。
  公开 cell receipt 不自动授权 __get__、特殊 descriptor 或 C3 文件定义签发；旧 C3 issuer
  保 None，分别验收。真实旧失败代的函数仍持有旧 State，重新导入创建新 State，不借缓存名
  把旧函数装配到新 owner；旧代在字典读写和间接调用中皆可独立。

先做真实显式普通硬源选择，证明无直接 globals() 的 nested ordinary 源与上述权威准确结合；
保当前显式未支持的 classcell/foreign 等边界和此前默认 Legacy 的正常 closure/__get__、
typed 及未触发反射程序，不能以原成功退化换新支持。默认迁移必须再证真实需求及整个被选
源的语义等价，不能把任何 __globals__ 字符串、任意装饰器或所有 nested 源作为选择依据。

## 2. 跨模块返回与不可证明的 opaque callable

普通直接 def 的实际导入 demand 已由 reflection_namespaces 消费；扩大只在真实绑定/返回证明
完成后。后续可证明同源普通同步 factory 返回的实际 MakeFunction 实物（或所有分支返回同一
已证源的实际定义），核返回 SSA 值、实际调用目标、真实公开导出槽与失败代。
跨模块 re-export/装饰器只在真实 import 及 callable flow 核销时转递证明，两端名字或 wraps
复制的 metadata 不能充当证明。任意高阶调用、动态替换、未知 decorator return 不自动迁移，
保明确拒绝。显式选择真实源码仍须通过上述完整定义/Env/storage 验证，不是包名适配。

## 3. 与公共 callable slot / canonical storage 的统一

现有 Instance 真实 `NativeGlobals` 是唯一 PyDict，模块写入、字典写入、LoadName/StoreName
都读取同一 State；当前 v16 正例证明动态 invoke 与已保存 import alias 的不同语义。
Legacy 的 `PyModule` get/set 静态委托及 `DynamicAttributes` 是分裂存储，
`CompiledCodeSource.LegacyGetter` 不是活 dict。实际 `PyDict` 是 sealed、内部独立 index/
keys/values。FrozenForward donor 自有字典再 module.SetAttr 不是 Legacy 的 live globals。

公共 callable slot 的冷稳定/可变/未知证明应消费同一真实注册、实际导出槽及其执行代，
只给已经证实的直接依赖/实际值优化，不扩大普通 typed/外来对象权限。
对被选 Instance，应保现行动态 LoadName；若将来启用直接调用优化，**任何** PyDict
Set/Delete/update/pop/clear 等写法与 module.SetAttr 都必须在同一真实 slot 路径更新或失效该
优化凭据。原 from-import 引用是实际旧函数，不跟随来源槽换对象。退化/不确定时走真实动态
对象调用（或明确未支持），不能继续使用已失效的直调。

要使任意 opaque Legacy 静态函数得到真实、可任意读写的 __globals__，必须另立完整 canonical
storage 架构，而非包装旧 getter 或 setter 假装字典。每次执行代的唯一真实 namespace 统一
编译字段/动态键、键的身份与 Python hash/equality/非字符串键、插入顺序、metadata、删除、
builtin fallback 与真正的 PyDict 所有操作。CLR typed slot、函数直调及数据快路径必须消费同一
storage 的精确值/版本并拥有真实动态 fallback；任意不匹配类型写入不能错误转换为旧 CLR 字段。
此调整涉及编译器、运行时 dict 布局和调用优化，先论证成本和数据流、分层验收，不在本竖切
引入全局迁移或镜像状态。

## 4. 后续验收顺序（不提前宣告通过）

1. 先等 09ba 真集成及当前共同树验收，固定其精确 commit/tree。重新冻结 v16 上述同源
   诊断（必要时只复用已经证明不变的原始输入与实际证据）。显式新普通嵌套 hard source
   完整资源锚、旧显式静态 E0100 与新实际 owner/cell 正例；无 direct globals() 的源码，有
   普通独立/共享/转发/empty/free cell、真实函数属性及字典读取/写/删、新增任意键、builtin
   捕获和 __module__ / cache 名称伪装负例。
2. 实际 PE 核同源注册、真实 PyModuleExecute 委托与 Init 的 System.Object TypeRef、实际 CreateOwnedFunctionWithClosureReceipt、
   隐藏 context/Env 与原始槽、实际 code/signature receipt；保完整真实 C3/foreign/显式特殊
   原拒绝、未改 Legacy/typed 实物（含既有 __closure__/__get__、实际 i64 签名，无全局热路
   新检查）。分开验证未证 classcell/descriptor、动态函数返值、包/入口、未知/同名 owner、
   host/detached/手动重执行/跨 source 与 old/new 失败代，绝不授权旧代为当前定义。
3. 同一实际图核 callable 槽：字典重绑/删除/恢复、模块 setter、直接调用/已保存 callable alias、
   同一活字典/插入顺序/metadata/非字符串键/动态 fallback，分别确认新候选不绕过已验 cold
   generation 和直接消费凭据。每增加可观察路径保存失效负控，未证优化不晋升。默认迁移前另
   有真实旧成功控制（尤其不触发反射的 Legacy closure/getter/typed）与确切必要的 AOT 旧拒。
4. 保五组真实独立源及锁定 retrying 原入口作为回归诊断，不删断言、不改原始源码，不因推进
   到下一墙声称完整项目兼容。固定 CPython 3.9.25/3.12.13 分版本对照、真实默认 JIT/显式
   各自标注、真正 NativeAOT ILC+PE+source-free moved OneFile、第二 loader 无 CPython、完整
   make check。速度不凭用例数量推断，只有正式真实基准达到精度/噪声门后报告。
