# 普通编译 Legacy callable 绑定与直调依赖统一计划（设计，未实现）

基线 `a2d8d1582d8b7b70895221c136cab08f2a0d49ec`（v17），不修改 v17/main/dev。
目标不是按库改写，而是对所有已认证的普通源码模块建立同一绑定权威，保原无写 typed/dynamic 快链。

## 实物与范围

- [普通旧实物](https://github.com/laull9/RyuPy/actions/runs/51473065817)：
  真实外部 module setter 成功替换 callable，内部原 CIL 仍直接调用私有旧来源；参数回调后下一调用仍错误。 
- [全部 Dynamic guard 候选实物](https://github.com/laull9/RyuPy/actions/runs/51475156224)：
  cdb1d50f 修复入口、跨模块、真实回调/异常/same-ref/复杂实参/非callable与不同签名，新增两个常驻 fixture。
  真实未降级跨模块 Int64 旧错误、外部 Legacy delete NI 保留。无写旧动态热路新增 identity+branch，HOLD；
  [性能原拒绝](https://github.com/laull9/RyuPy/actions/runs/51476348212) Runtime SHA 不同，未计时/分配。
  [真实差异复现](https://github.com/laull9/RyuPy/actions/runs/51479223512) 同 runtime subtree、8915 方法实际 IL/metadata
  方法合同相同，但 commit 版本信息、MVID、PDB 路径/SourceLink 不同；原 no-score 保留。
- [原 typed 三反例](https://github.com/laull9/RyuPy/actions/runs/51476997972)：
  源模块真正 `(Int64)->Int64` 直接调用；外部源赋值/第一类 generic setattr 实际替换为返回 str 的合法函数，
  公开值、早先 from-import 值、无内部联系的 solo/untouched 均可观察，而内部仍 6。
  真实文件入口零参数 `()->Int64` 在 sys.modules 重绑后仍 8。双 CP、JIT、真 ILC、搬迁 OneFile。
- [v17真实源码写路审计](https://github.com/laull9/RyuPy/actions/runs/51480289788)、
  [真实宿主/失败代际审计](https://github.com/laull9/RyuPy/actions/runs/51481286657)：
  须保护 C# public SetDynamic 可直接 overlay 的真实入口，不只生成 setter。

首切仅完整实际纯 native Legacy 编译源码（真实硬源、普通文件/认证入口；优先实际非包），不把 provider/Instance、
foreign、声明外部 binding、候选软源、explicit forward/code mutation、未认证包/layout/read/write 协议归入。
不能以源名字或公开元数据本身冒领执行/写入权限。完整包、失败重试及平台扩展分别真验证。

## 一个编译期计划、三种实际字段态

单一 `CallableBindingPlan` 由真实已选定 SourceModule 图和实际普通模块导出组成。Key 是源单元身份+HIR FuncId，
最终 receipt 是实际 MIR FnId、GlobalId、ModuleId 与对应 ModuleExport key，不是 Python 函数名字。

1. **Ordinary**：无受证静态直达语义依赖的普通公开字段。原 setter 与动态字典行为不改，不发 receipt。
2. **PublicDynamic**：有真实潜在直达依赖，且源图风险判断可能写此实际 callable slot。
   - typed 被调目标前置真实 Dynamic，调用者由原 types 单调不动点按实际表达式结果/参数/运算传播，
     不能把任意 str/list/None 结果拆进旧 Int64。
   - 复用一条已实物验证的 public capture 路：实际公共字段 LoadName 在所有实参前冻结；
     原私有 MakeFunction 实例真实身份相同才沿原Fn直调，替代值走普通 binder；
     所有实参仅求值一次，真实默认值/异常/回调顺序与原语义。无源证据则实际 callable 路，不补猜原定义。
   - 本态 host overlay 也必须更新同一真实字段，不可令公开 getter 与内部 globals 使用不同对象。
3. **FrozenDirect**： actual direct dependency 且风险分析未证明需要动态写。**原无写热 MIR/CIL 不新增 load、比较、分支或调用**。
   保原 direct CIL/优化；生成 setter 对真实受证字段的不同引用写，在任何 stsfld/cast/Publication 之前明确 NI。
   同引用写不必拒，沿原成功 store/必要元数据；其他字段照旧。未知写拒绝不计 CP 兼容。
   不因静态扫描没找到写来宣称对象不可变；冷写拒是静态假设与运行时写的实际边界。

### 风险判断不变式（保守影响，不是授权）

- 从 driver 实际 SourceModule 选择/位置/身份拓扑冻住风险事实，在 per-module type check 前广播；
  HIR lowered 后只对真实 `top_functions`、普通定义、实际 ModuleExport 资格以及直接调用候选 FuncId 求交。
  `check_module_with_mutable_public_functions` 接收实际 FuncId 集；旧 check_module 委托空集。
  非 direct 的 solo、真实已冻结 from-import 按对象调用、普通动态变量/类/装饰结果不因同名全局失去既有路径。
- 明确 source `import subject` 绑定与实际已解析源位置，证实的 `subject.field=...` 对应真实目标模块的导出 key。
  若 receiver/别名/跨函数传递无法证明实际模块，精确属性名只作为可能受影响的保守名字集合，
  查所有实际直达候选字段而不授予来源；动态属性名/反射 setter 别名来源不明时保守扩到所有可能直接依赖。
  `getattr`/setter alias、sys.modules、公开 namespace、真实回调、动态/soft 图不能凭名字静态安全；
  不可证直接写的 scope 仍受实际 cold setter 保护。
- 导入也是写：实际 `InitializeRegisteredModule` 成功 parent.SetAttr(childName,module) 与 fromlist
  `module.SetAttr(name,imported)`，应将实际可到达父子字段风险纳入，不只扫 Attribute(Store)。
  source 同名解析竞争/外部 provider/软候选不误作封闭图，未知可明确拒。
- HIR 语义已有正常内部写的隔离：module_vars 收顶层赋值/任意嵌套 global/导入/块内def；
  module_definition_bindings 将 direct 同名 def 与既有 ModuleVar、重复、装饰、删除归动态公开槽，
  lower 以 DecoratedDef/ModuleVar 发布，不新造静态 FuncId 权威。
  确定普通 FunctionDefaults 真实发布与 ModuleVar 导出优先由实际 HIR/MIR 验证，不重复实现 Python 名字语义。

### 类型与依赖不变式

- `ryupy_ty::check_module` 现有初始模式、default/reflection、签名不动点不改变；风险实际 FuncId 在迭代前
  单调降为 Dynamic。跨模块受影响由 driver 同一冻结图到各 SourceModule，而非等 link 后再把返回值硬拆箱。
  真 typed `direct -> stable` 消费结果时，Dynamic 调用若仍在 typed caller 不可表示任意返回，
  则原类型推导降 caller；无返回值用处的 typed caller 仍须真实调用替代对象并不丢副作用。
- `compile_module` 现先 build_program 再 run_pipeline，每单元再 link。
  必须在优化前以实际 `Callee::Fn` 或真实直接假设的等效 MIR 目标，记录 actual field/definition/owner
  依赖 receipt（不是最终只搜 call，数值融合/内联可吞掉语义依赖）。
  link remap actual FnId/GlobalId；任何 linked 优化新增直达假设也必须实际验证其对应 receipt/已有真 public guard。
  已从真实 import 捕获的独立对象（且已有真实 identity guard）不从动态模块名重新获得权限。
- 只有真正公开 `ModuleExport.value == function.function_global` 且唯一源定义的实际受证字段，才可发计划。
  检查实际 definition publication 的 MakeFunction FuncId、同局部赋给公开 field/私有 origin，非定义的实际写
  必须由公共槽计划或既有动态名字路径处理。重复/装饰/影子/module_var 重名不冒领公开原始 FuncId。
- receipt 由真实 build/link validator 显式验证 完整/唯一：字段类型、storage、模块、目标函数、
  export 唯一映射、原始语义依赖、代际/定义路径、实际模式、无任意写；优化可移除语法 call，
  不能遗失其语义依赖。彻底不可达且不依赖函数语义的边才可移除 receipt；不能把受保护但无实际依赖扩散到普通 setter。
  后端只消费已验 MIR 事实，不调用 HIR/类型检查或运行时从名字猜。

## 冷写入口和真实身份

现有实际路径：
- `PyObject.SetAttr` / builtin setattr → `PyModule.SetAttr` → immutable实际 set delegate →
  成功后 `Publications?.Record(name)`。codegen modules.rs 实际 export string match，stsfld，return；
  未声明才 `PyModules.SetDynamic`。py Object attr getter 先查 DynamicAttributes 再实际 get。
- `PyModules.SetDynamic` 是真实 public C# 宿主 API：Legacy 直接写 dictionary、可 shadow 已声明 field，
  Python内部 direct/public guard不会看该 overlay。实际宿主旧测试 Register/SourceLocated以SetDynamic作其 setter，
  PyModuleLocationsTests(__file__)明确验证 overlay 且原静态槽值不改；codec/native/legacy guard旧overlay保留。
- `DynamicAttributes` 的全部源码直接写除SetDynamic，仅真实textwrap、importlib.metadata原生注册闭包/初始化。
  必须以实际 native owner 条件保这两个，不能把编译源码同名、Provider/module subclass/foreign混入。
- 外部 module del → PyModuleInstances.DeleteAttr；非实例无state明确NI，实例唯一真实D/foreign各自保留。
  不以仅删DynamicAttributes假装Legacy field删除。默认公开 Legacy exec/code mutation 不在本合同。
- `RegisterRetryAwareSourceLocated/CallableRetrySourceLocated` 是 driver 现有实际 guard flags；
  escaping_initialization.bind_reentry_guard 真实源文件/位置/实际 LegacySingleton 与 callable_units证据确定，
  失败 RecordFailedGeneration/RejectFailedGeneration 以 GetterOwner+具体get delegate 的弱键保留，非公开模块名。
  原入口/包/provider/未认证域不扩；Initializer失败/缓存别名/旧实际实例 分别属于独立生命周期负控。

最小冷 receipt ABI（实现前需评审）：新实际编译注册仅对有依赖的真实普通callable export签发不可变 key集合，
与该次实际生成的 init/get/set delegate对象绑定，随 Registration构建实际 PyModule 对象不可变持有。
不可从当前 mutable Registry/cache 同名补注册、不可从通用 ModuleMetadata或公开属性假授权。
旧 Register/SourceLocated、foreign/native/Instance/声明固定绑定/explicit forward 等没有该 receipt。

- key集合仅由实际 linked ModuleExport GlobalId依赖生成；可选不可变短字符串/数组副本，冷存储，不在普通调用上 lookup。
  字符串仅用于 actual receipt 内键查找，不作为签发依据。实际 setter 仍是同一生成delegate、原 field；
  generated accessor match 必须验证每个 receipt key精确一次，并实际return/throw，禁止落 unknown fallback。
- host `SetDynamic(actualModule,key,value)` 在真实模块对象有该 receipt且该 key受证时走 normal `module.SetAttr` 一次；
  public mutable setter实际更新field，FrozenDirect比较当前真实引用（非特殊小整数等价），拒前不写不记Publication。
  matched generated setter 不再调用SetDynamic，未声明fallback不含receipt亦不重定向；普通成功写仅原 SetAttr记录一次。
  不能用实际get(name)试探键，因为getter可抛错/有副作用/未定义。旧宿主 setter 本身是SetDynamic且没有receipt，原行为不递归。
  若公开手工注册能传非法 key/delegate组合，冷重定向要实际 owner匹配并 fail-closed recursion防护，绝不 fallback写dict；
  编译验证必须拒生成非法receipt；宿主任意反射修改私有CLR字段不属于普通Python支持域。
- 既有失败generation三种guard enum与真实注册ABI保留。新receipt没有资格改变 failed cache/retry policy；
  实际旧escaped owner、静态共享field失败代际、成功cache alias、entry失败与非包失败重导分别负控。
  不声称Legacy已支持任意重新执行；不能借同名缓存重绑定授予新实例权限。

## 独立验收顺序

1. 原 typed 三真实旧红+Dynamic实物保持；新切只冻结上述一致结构。
   真实编译PE host直接SetDynamic/普通PyObject.SetAttr/源码attr store/第一类setattr/alias/不同和同引用/
   错误写后的原field/合法替代异型返回/无direct依赖solo/未声明动态key、真实删除拒、旧cache对象、失败重导负控。
   native/foreign/Instance/provider/forward旧host overlay正控不能回退；异常/Publication顺序实际实物。
2. 两独立复杂应用、旧自然 no-write typed/dynamic热函数 actual MIR与PE结构直接路径逐项比较，FrozenDirect hot CIL
   不新增任何guard，冷注册/size/startup成本独立；CLR实际分配、可信严格host A/A/CPU gate另验。
   不用一个toy或一个包特化提高成绩；unknown cold拒清晰标未支持。
3. 固定CP3.9.25/3.12.13，actual native JIT、ILC/PE、源删搬迁OneFile、2 loader、原complete make check及固定项目保护。
   共同Runtime资产开发覆盖先独立证明实际同SHA与全部原输出；之后另预注册严格计时。
   不从原无效计时/重试偶然绿/普通wall获取速度，不默认晋升。
