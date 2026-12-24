# 普通硬包源与独立嵌套 Instance 并存：来源权限分层提案（未实现）

状态：设计记录，不是默认能力声明。基线 `6cbdc836ad144a34d65d4747fab0b9797e450da1`（tree `6eb1611892945546b44341916a94c2a554f0e5e4`），继承 v18 `61be499890d3bf5cc5534ebe6e46671e3ad542b9`。v19 最小正确性守卫应先独立验收；本文的后续功能必须以该已验树重基，不能借本文扩权限。

## 真正的问题和证据

`51492395848/159131146942`（test-only `af7ee444d12588d2f043fd220b533314d82946ca`）冻结原相对来源 context、unproved、class namespace/genexpr、普通 descriptor 四组。v18/v19 各自真实默认 JIT、PIC0/1、PE、ILC、源码和构建树移除后的 Linux x64 OneFile 输出均保持原义；unproved 的 CP 为 ModuleNotFoundError，原生产域仅 NotImplementedError，不冒充 CP 兼容。

同一真实 grove/marsh 图加入独立顶层普通硬模块 nested_origin（实际 globals() 与同步词法嵌套 def）后，v18 在 globals() 报 E0100；v19 编译成功但产生错误结果。原 CP3.9.25/3.12.13：

```
grove 3
marsh 7
ImportError
TypeError
grove 3
marsh 7
AttributeError
marsh 7
```

v19 真实默认 JIT/PIC0/1 全为八次 `grove 3`；混合入口其后独立 named、nested 与 Legacy descriptor 输出仍正确。这是新接受路径造成的静默错误，不能拿旧拒绝或第三方包个例掩盖；失败执行未进入该轮 PE/搬迁验证。新增只读补诊断 `37b0775abddfc13e6d24cdf88881fc45f4b28df4`，run `51496082187`，将冻结原错值的 PE/注册/manifest/真实 ILC 与源码删除搬迁，同时比较无硬站点的安全混合及独立具名 fromlist 的可观察子模块初始化副作用。该补门尚待实际终结，不预报其结果。

## 已核当前真实机制，不是按名称推权

* `crates/ryupy-driver/src/linked_compile.rs`：新 nested_direct 加入 direct_globals，has_auto_owner 为真时同时阻断 hard_locations 及 named_plan。即使前段给了 named_plan，实际任何 InstanceGlobals 又会清空它。原 hard_active 走纯 Legacy 家族；要求 selected 为空、不能跳过 Instance 的 validate_indices_nested。本来需要动态相对解析的站点因而落旧静态导入。
* `hard_package_locations.rs::candidates/plan`：实际完整硬源码、唯一路径/根、祖先 Package、文件内容、目录歧义、原 native registry roots、无候选/catalog/provider/显式资源等条件已核；取得的 indices 是真实包家族，不包括无关顶层模块与 __main__。AOT 的 plan 在此集合内留下虚拟部署锚。
* `hard_named_sites.rs::collect/analyze` 和 `hard_relative_sites.rs`：原始 AST 中实际 fromlist 站点（排类体/star）、实际调用者同图、物理目标/负项证明、真实目标/祖先集合；每条 relative 指令的候选范围由真实来源而不是可变 __package__ 名字推断。绝对具名可由 Legacy __main__ 使用，但相对调用者必须是实际登记的 family 源。
* `crates/ryupy-mir/src/validate_hard_named.rs`：owners 局部验证每个参与模块真实唯一 LegacySingleton、file-backed、SourceAbsolute/ExecutableRelative，无 provider/candidate；relative 原语还核实际 FnId 属于该模块 source_fn_ranges；Prepare 的名字、候选、负项及 Read 同一结果局部与顺序均受检。无需放宽。
* `crates/ryupy-codegen-cil/src/modules.rs::append_module_registration`：Instance 走独立 RegisterInstanceSourceLocated 并 continue；Legacy 用真实 init/get/set 委托 RegisterSourceLocated，参与者才 cold SealHardNamedSource（实际 init），最后置信可选来源 payload。生成 CIL getter 不是从公开全局字典查另一模块替身。
* `runtime/RyuPy.Runtime/PyHardNamedFromList.cs`：真实 Registry Registration 与 init 委托一致、不能 native/InstanceCode/已初始化、来源位置只能 Kind1/2；旧 Kind2 stamp 还需 DefaultSourceAuthority 含实际 Registration 对象。相对 Prepare 要同一实际登记 getter，读取活 __package__/__spec__/__name__/__path__；真实缓存/父路径/代际均校验。失败不能改成默认值，更不能去 CLR 栈猜测。
* `resources.rs::ResourcePlan::automatic`：部署 metadata 锚与资源防撞、源码实际身份/字节验证，不等于 DefaultSourceAuthority。现有 needs_glob_locations 会提供全部 Instance 所需锚，却不等于 old automatic；后者才触发 default_aot::finish 的可执行 V3 payload。
* `default_aot.rs::finish` 当前把有位置的所有源写进 V3 locations，同时记录 automatic_instance_modules 与重映射、mode=automatic_locations 或 closed_hard_package_families。不能传现有全图 ResourcePlan 然后把无关 Instance/普通源也签发，也不能用空 selected 伪报真实 Instance 数。
* `runtime/RyuPy.Runtime/PyDefaultSourcePlan.cs::ConfigureDefaultSources`：在首个模块体之前核真实 Registration、package/file/Kind2/锚/父链几何、cache alias、instance Code identity；只要求已注册候选/延期代码全覆盖，不要求 unrelated active 全覆盖。因此初切无候选的 active 硬 family 子集能使用原 schema3/验证器，不需扩 Runtime；`PyDefaultSourceAuthority.cs` 按对象引用授权，DefaultSourcePair 要求父子均是真来源，否则拒绝。必须完整 family 而非挑一个子叶。
* `nested_direct_globals.rs` 真实 SelectedFile 持本次 source slice identity、index；`instance_modules.rs::validate_indices_nested` AOT 必须完整 required anchors、真实同源 ticket、语法及 final UnitMeta；`module_environments.rs` 单独 nested source 不签发旧 RegisteredFileDefinitionIssuer；`owned_closure_contract.rs` 真 source/Env/owner/FuncId 证明禁止 package/provider/class。全部保留，不让硬 family 得到 Instance 权威或反方向借用。

## 初切准入和独立接口（提案，不是已存在 ABI）

只做当代默认 Linux 完整单一硬搜索根闭图。旧 automatic 原始需求为无、无其他自动owner（direct_globals/package/escaped/cycles/retries/reflections）、无显式资源/原生绑定/provider/目录库存/候选或可选默认计划；新增域仅真实 hard 顶层无点普通 nested_direct SelectedFile。若当前范围不满足，保持原路径/最小正确性守卫，不扩大未知来源。当代物理路径证明缺失继续拒绝，不以模块名或包名模拟。

1. 对同一不可变 sources/roots/entry 复用旧 hard_package_locations::candidates（AOT 再取得原 plan）及实际 AST hard_named_sites::analyze。只有原本可签发实际站点才押入新混合候选；纯普通导入或未认证 raw 语法不因此取得权限。不得为跨模块搜索加入目录或虚构源。
2. 原 nested_direct selection 与原 `validate_indices_nested`（AOT）、plan_validated（JIT/AOT）照常处理。提出私有 `MixedHardFamilyProof<'src>`（无公开任意 index 构造器，仅通过真实 graph 的旧物理证明与实际 plans 构造），保存原 slice、准确 source index→physical source tuple、family indices、原始实际 caller site/range、participating sources、所有真正 Instance selected index。family 与所有 Instance 必须严格不相交，整个 family 都为 Legacy，含所有真实祖先及目标、排除未知/外来。absolute caller 可为真实 Legacy __main__ 或同图 Legacy普通文件；relative caller 必须属于已证 family。Instance 发起的绝对硬站点暂拒，不能借用旧 Legacy ABI。
3. 证明只签发实际执行模式和真实 fromlist site，不用全图 has_auto_owner 之类推导许可。把真实 named_plan 传给原 compile_module 及 MIR lower（原 key/顺序/owner 验证不动）；只对 proof 的实际 caller/participant 保留，不删除现有全局混合 guard，而是添加独立、窄、已证路径。任何被旧站点证明但新组合无法保证的站点，明确 E0100，不静态回落。
4. `hard_active` 仍专指原纯 Legacy AOT 计划，`automatic` 原分支不偷换。对新混合，原完整 ResourcePlan::automatic 仍供 Instance 验证和发布资源锚；JIT 保留真实 SourceAbsolute Kind1，凭原 Legacy Register+Seal。不把 hard plan 伪作 full plan 使 nested module 失锚；也不让 hard_active 跳过 Instance 校验。
5. 在 actual compile_unit 和真正 link 完成之后，由 proof 核 source index→emitted module id、实际 UnitMeta name/package/file/kind/location、Legacy 家族及实际 Instance execution/source/anchor 均不改变。每个原实际作业都有真实 emitted 函数；不从 mapping 异常/不完全推允许。复用 source_provenance::require_linked、validate_hard_named、owned_nested_contract/owned_closure_contract，codegen 原 ABI。检查同名重叠及任何未知源。
6. AOT 新冷 helper（例如 private `default_aot::finish_independent_hard_families(sess,sources,mapping,resources,proof,linked)`）生成原 schema3 authority payload，但 locations 仅真正认证的 complete hard package family（无 unrelated __main__/nested_origin/其他模块）。严格 original registration=active，原无候选/延期/外部计划；不会新增 import/deferred 权限或元数据。完整锚仍属于原 ResourcePlan；proof 所有 family 路径必须和该 plan 的对应锚、实际 UnitMeta 及 ILC 真源一致。仅在真实 link 验证通过后将 payload 注入 linked.optional_sources，保持旧 warm/candidate/provider 规则；原纯 Legacy / 原纯 Instance 分支不改。JIT 不发 V3，不伪造 Kind2。
7. 真实混合 manifest 不冒用旧 mode。建议 mode 独立如 `independent_hard_family_authority_and_instance_locations`；audit 清楚区分 emitted module locations/automatic_instance_modules（真实 selected Instance）与 hard_authority_modules（实际 payload active Legacy 子集）。保持 source_to_emitted 完整且锚映射无丢失，实际 payload SHA256；未假定 schema1 现有 validator 允许新增 mode/字段，实施前核所有发布/验证消费方并做精确版本演进/真实拒绝控制，不调低既有校验。实际产物可核：hard_authority_modules 与 Instance 列表不交，payload.locations 键集合等于前者，而 resource locations 仍覆盖原 required/actual emitted 模块，不能因 metadata 报告而授予 runtime 权限。

## C3、别名与既有冷 ABI 隔离

`linked_compile.rs` 已明确纯 hard_active 时不给普通 C3 包转发新 hard locations（resources=None），不能在混合用完整锚意外给这些 family 签发跨类来源。实施前检查 linked class/function/transit 的真实 source receipts 与 package captures，给新 family 的锚只作命名导入用途；禁止相关未证 C3 transit 组合（精确实际站点），不得为了新混合删除无关旧MI/qualified/descriptor 资格。对原普通源 no new permissions。真旧 Instance owner、普通 Legacy FunctionClosureLayout、实际新 FunctionOwnedClosureLayout 两套签名与 factory 不互借；不借新 receipt 给 instance.__get__、class/genexpr/unknown provider。已有 descriptor 方法、typed 热路径、普通嵌套 hot callable ABI 不变。

同名/缓存替换、伪 __name__ 或 __package__ 不是 authority，原 Runtime Stamped/Get/DefaultSourcePair/require path 继续做真实验证；有新证明就守原顺序/异常/副作用，缺失则拒。初切不开放 namespace packages、多根、Instance family、provider、star、class-local hard sites、candidate/deferred、查找器/路径未知、其他自动 owner。未来按实际证明的独立 per-source 型式扩张，不靠包特化。

## 正负验证门（真实物理，不用静态字符串当成功）

* 原冻结 relative context、unproved、transaction/effects/branches 中必要真实 dynamic metadata/parent warning/目标缺失/child失败顺序；双 CP 版本差异单列；原不证明目标仍真实 NotImplementedError，不计 CP 通过。
* 无改单独纯 hard named，独立正常 legacy descriptor/类局部 import/genexpr/字典/发布；真实 nested-only shared cell、failed generation、owner identity 原件交叉（由原测试复用，不重写）。无实际可签发站点的混合不得新增拒绝。
* 原 mixed fixture 不改变源、版本或期望。真实同图 Legacy grove/marsh 及独立 nested_origin，各八次相对上下文 CP 一致；真实绝对多项 fromlist 在 child 初始化后读前项，另独立源变更显式对照。旧 Instance.__get__ 未证单列为已知 AttributeError，不把该差异计为 CP 通过；普通 Legacy descriptor 的真实 receiver/function metadata 不变。
* JIT PIC0/1 与 source-backed 实际 PE：从冷代码核 RegisterSourceLocated 与实际 init/get/set、relative 调用指向同登记 getter、Seal 精确实际 init；独立 RegisterInstanceSourceLocated 与实际 nested source definition/factory/Env，Legacy/Owned marker 不交。AOT 真 ILC 使用实际本次程序集和Runtime，冷 V3 payload 确认仅 Legacy family，真实 Kind2 与相同 source anchor，实际 module_locations 仍完整，未授予非family Registration。移动前移除源、原构建与distribution，仅执行原 Linux x64 OneFile，独立 glibc loader 证明无 libpython/CoreCLR/host Python，CP exact stdout/stderr/exit。
* 防权力扩张：实际 family 里 Instance source、同名代际/缓存替换、非同源 getter/错误 init/字面目标或负项错位、缺父祖先/歧义文件/其他 root/硬链接和来源变更、foreign/provider/candidate、同图有实际 C3 transit 或其他 owner 等负控；完整已证旧路径不受影响，无法验证才明确拒绝，不在外部服务造成静默值。Runtime 已有受证逻辑不能降低校验来过测试，变异测试要保持原审计。
* 完整 workspace/HIR/MIR/runtime/E2E/实际 PE provenance、原预算/无普通热路变化；比较标准 fixed20 只计真正原入口完成，不将局部结果当整包，不用无有效测时宿主声称速度。

## 实施顺序

先让 v19 最小明确拒绝修复通过标准与真实交叉门；本文只供下一独立功能候选。以新已验精确 tree 再开放本提案的首个 closed pure hard family + independent nested-only 组合。先实际 JIT physical authority，再分离 AOT payload/anchor 并核验 manifest/真实 relocated OneFile；缺一不可默认晋升。整合前保持 main/dev 原位。
