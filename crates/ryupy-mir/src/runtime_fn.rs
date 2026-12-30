//! 运行时 ABI：内建异常名称与静态调用入口。新增入口须同步 codegen 引用及 C# 实现。

/// 编译器认识的 Python 内建及已注册原生模块异常类型名。
///
/// codegen 的异常类型引用表按此与运行时 CLR 类对齐。模块异常不能因此成为
/// 全局内建名字；HIR 必须先验证导入身份，再使用这里的运行时类型名。
pub const EXCEPTION_TYPE_NAMES: &[&str] = &[
    "BaseException",
    "Exception",
    "Warning",
    "UserWarning",
    "DeprecationWarning",
    "PendingDeprecationWarning",
    "RuntimeWarning",
    "SyntaxWarning",
    "FutureWarning",
    "ImportWarning",
    "UnicodeWarning",
    "BytesWarning",
    "ResourceWarning",
    "SystemExit",
    "KeyboardInterrupt",
    "GeneratorExit",
    "ArithmeticError",
    "BufferError",
    "ZeroDivisionError",
    "OverflowError",
    "LookupError",
    "IndexError",
    "KeyError",
    "ValueError",
    "UnicodeError",
    "UnicodeDecodeError",
    "UnicodeEncodeError",
    "TypeError",
    "NameError",
    "UnboundLocalError",
    "AttributeError",
    "RuntimeError",
    "NotImplementedError",
    "RecursionError",
    "AssertionError",
    "ImportError",
    "ModuleNotFoundError",
    "OSError",
    "FileNotFoundError",
    "FileExistsError",
    "PermissionError",
    "IsADirectoryError",
    "NotADirectoryError",
    "StopIteration",
    "StopAsyncIteration",
    "EOFError",
    "json.JSONDecodeError",
    "zipfile.BadZipFile",
    "getopt.GetoptError",
    "optparse.OptParseError",
    "optparse.OptionError",
    "optparse.OptionConflictError",
    "optparse.OptionValueError",
    "optparse.BadOptionError",
    "optparse.AmbiguousOptionError",
    "dataclasses.FrozenInstanceError",
    "re.error",
    "io.UnsupportedOperation",
    "SyntaxError",
    "xml.etree.ElementTree.ParseError",
    "binascii.Error",
    // 新异常只追加，保留既有异常 token 的编号与相对顺序。
    "zlib.error",
    "gzip.BadGzipFile",
    "MemoryError",
    "TimeoutError",
    "ConnectionError",
    "BrokenPipeError",
    "ConnectionAbortedError",
    "ConnectionRefusedError",
    "ConnectionResetError",
];

/// `RyuPy.Runtime` 中的静态方法。新增条目时同步修改 C# 侧与 codegen 的引用表。
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum RuntimeFn {
    /// 字段状态机载体及原生PC；控制对象只在编译器恢复入口内使用。
    GeneratorSumTryConsume,
    GeneratorSumRangeGuard,
    GeneratorStateData,
    GeneratorStateGetPC,
    GeneratorStateSetPC,
    /// 真实实例字典名称读取、写入与执行来源。
    InstanceLoadName,
    InstanceStoreName,
    /// 显式frame的唯一globals删除；不读取或修改捕获的builtins。
    InstanceDeleteName,
    InstanceExecutionSource,
    InstanceCaptureDefinitionContext,
    /// 真实模块D的SETUP_ANNOTATIONS；缺键才建立目标域字典。
    InstanceSetupAnnotations,
    InstanceDefinitionModule,
    InstanceClassGuard,
    /// 类体/普通终结之后，词法class cell填充之前的冷能力检查。
    InstanceClassCellGuard,
    /// 仅显式实例普通单基 class cell：冷检查、填入原类、执行继承回调。
    InstanceFinishSubclassCell,
    InstanceMakeClass,
    /// 每次真实import消费前检查该frame捕获的导入函数。
    InstanceImportGuard,
    /// 单条受控的实例包星号边；只接受初始化入口的 context。
    InstanceImportStar,
    /// 单条显式实验边；没有运行时可替换的授权参数。
    InstanceImportStableStar,
    /// 有序实例初始化专用；下一站由注册时的不可变代码序列决定。
    InstanceImportOrderedStar,
    /// 仅显式普通接收站点，同一活Instance context与已冻结真实source。
    InstanceImportReceiverStar,
    /// 仅已登记的有序父子站点；不会降级到通用 IMPORT_FROM。
    InstancePublishOrderedName,
    InstanceReadOrderedParent,
    /// 真实捕获builtins中活读hook；模块D/D，普通函数D/None，返回任意Python值。
    InstanceImportName,
    /// 原生IMPORT_FROM：属性访问、权威sys.modules缓存回退及ImportError字段。
    InstanceImportAttribute,
    /// 两阶段运行期相对导入；仅显式实例能力可调用。
    InstanceRelativeImport,
    InstanceRelativeImportAttr,
    /// 数值背板仍是真list；读预检不触发用户协议，最终新鲜F64可不先装箱。
    NumericListCreate,
    NumericListAppendF64,
    NumericListPeekList,
    NumericListCanReadF64,
    NumericListReadF64,
    /// 仅同一冻结(list,index)的CanRead真边且无潜在写入后调用。
    NumericListReadCheckedF64,
    /// 无逃逸循环累加器：一次holder分配、受守卫数值累加、出口物化。
    RecordsTryIncrementMaterialized,
    NumericAccumulatorCreate,
    NumericAccumulatorAdd,
    NumericAccumulatorValue,
    /// 本次print的输出目标；实参准备完成后捕获一次，所有Write入口首参使用它。
    PrintTarget,
    // print(a,b) → target=PrintTarget(); WriteI64(target,a); WriteSep(target); ...
    WriteI64,
    WriteF64,
    WriteBool,
    WriteStr,
    WriteSep,
    WriteNewline,
    StrConcat,
    StrConcat3,
    FloorDivI64,
    ModI64,
    TrueDivF64,
    FloorDivF64,
    ModF64,
    PowI64,
    PowF64,
    F64ToI64,
    AbsI64,
    AbsF64,
    /// `PyMath.ShiftLeftI64(long, long)`：溢出转 `OverflowError`（CIL 的 shl 会取模）。
    ShlI64,
    /// `PyMath.ShiftRightI64(long, long)`：处理移位量 ≥ 64。
    ShrI64,
    /// `print` 动态值（等价 `print(str(v))`）。
    WriteObject,
    /// `PyOps.Binary(int, object, object)`。
    DynBinary,
    /// `PyOps.Compare(int, object, object) -> bool`。
    DynCompare,
    /// `PyOps.CompareValue(int, object, object) -> object`：保留富比较原始结果。
    DynRichCompareValue,
    /// `PyOps.Unary(int, object)`。
    DynUnary,
    /// `PyOps.Truthy(object) -> bool`。
    DynTruthy,
    /// `PyOps.None()`。
    DynNone,
    /// `PyOps.FromDecimalString(string)`。
    DynFromDecimal,
    /// 精确Unicode码点常量工厂；静态UTF32双单元输入，不重新解析Python源码。
    UnicodeFromCodePoints,
    /// `PyOps.ToIntValue` / `ToFloatValue` / `AbsValue`。
    DynToInt,
    DynToFloat,
    DynAbs,
    /// `PyOps.MakeException(string, object)`：构造异常对象。
    MakeException,
    /// `PyOps.WithCause(object, object)`：给异常挂显式原因。
    WithCause,
    /// `PyCast.RangeStep`：动态步长拆箱为 i64，且为 0 时报 ValueError。
    RangeStep,
    /// `PyCast.*`：动态值拆箱到静态槽位。
    CastToI64,
    CastToF64,
    CastToBool,
    CastToStr,
    /// `PyErrors.EnterHandler(object) -> object`：进入 except 体，返回上一层当前异常。
    HandlerEnter,
    /// 内部finally/匹配ambient保持真实传播，不建立新的异常接收边界。
    HandlerEnterGuard,
    /// `PyErrors.LeaveHandler(object)`：离开 except 体，恢复上一层当前异常。
    HandlerLeave,
    /// `PyErrors.MatchDynamicException(object, object) -> bool`：真实动态except目标校验与匹配。
    ExceptionMatch,
    /// `PyErrors.Reraise() -> object`：裸 `raise`。
    Reraise,
    /// `PyErrors.PrepareRaise(object) -> object`：抛前准备（挂上下文 + 记栈帧）。
    RaisePrepare,
    /// 源码显式raise开启新传播；真实接收与bare raise保持独立。
    RaisePrepareExplicit,
    /// 真实catch在弹帧前接收，深度是本激活的1基槽。
    TracebackReceive,
    /// 生成器物理catch按独立存储载体定位同一逻辑激活。
    GeneratorTracebackReceive,
    /// 合成上下文退出读取真实链头，跳过公开同名属性。
    TracebackOf,
    /// 动态except匹配后结束本次传播，不改变异常上下文token。
    TracebackHandled,
    /// 产品 V1 的源/动态分派/接收 ABI；整产物准入之前不得发射。
    TraceV1Explicit,
    TraceV1Park,
    TraceV1Match,
    TraceV1Abort,
    TraceV1AllMiss,
    TraceV1Handle,
    TraceV1Forward,
    TraceV1GeneratorCatch,
    TraceV1GeneratorDepth,
    /// 隔离S2a源raise入口：归一化后发行真实Explicit请求。
    #[cfg(feature = "trace-adapter-test")]
    TraceAdapterExplicit,
    /// 隔离S2a静态handler：必须在恢复帧之前接收。
    #[cfg(feature = "trace-adapter-test")]
    TraceAdapterHandle,
    /// 隔离S2a自动cleanup：同Q转发，不重复Begin。
    #[cfg(feature = "trace-adapter-test")]
    TraceAdapterForward,
    /// `PyRepr.StrValue(object) -> string`：`str(x)`。
    DynStr,
    /// `PyObject.TypeOf(object) -> object`：`type(x)`。
    DynType,
    /// `PyObject.GetAttr(object, string) -> object`：动态属性读取。
    DynGetAttr,
    /// `PyOps.PrepareMethod(object, string) -> object`：实参暂停前绑定方法。
    PrepareMethod,
    /// `PyOps.ContextMethod(object, string) -> object`：按类型绑定上下文槽。
    ContextMethod,
    /// 历史ABI：有界接收者在实参前冻结属性目标，其余原样返回。
    CaptureModuleTarget,
    /// 历史ABI：RequiresEarlyMethodCapture判据；不是Python模块类型判断，无用户回调。
    IsModule,
    /// 显式捕获标志与目标的数组调用；参数数组不可共享。
    CallCapturedMethod,
    /// `PyErrors.Load(object, string) -> object`：读取可能未赋值的局部变量。
    LoadChecked,
    /// `PyErrors.Unbound() -> object`：把变量标记为未赋值。
    MakeUnbound,
    /// `PyErrors.LoadName(object, string) -> object`：读取可能未赋值的模块级名字。
    LoadName,
    /// `PyOps.CheckGlobalBound(bool, string) -> void`：静态槽读取前检查绑定位。
    CheckGlobalBound,
    /// 删除专用存在性检查；与读取的builtin回退严格分离。
    CheckModuleDelete,
    CheckModuleDeleteValue,
    /// 仅可删除且有真实builtin对象的名字使用此读取冷能力。
    LoadDeletedModuleName,
    /// `PyTraceback.PushFrame(string, string) -> long`：压入栈帧并返回深度。
    TracePush,
    /// `PyTraceback.PushFrameWithOrigin(string, string, object) -> long`。
    TracePushWithOrigin,
    /// `PyTraceback.CreateModuleExecutionSource(object) -> object`，每次模块执行新建。
    ModuleExecutionSource,
    /// `CreateModuleExecutionSourceWithCode(object source, object context) -> object`；旧ABI不变。
    ModuleExecutionSourceWithCode,
    /// 与TracePush相同的递归深度检查，但不压入无回调叶快路的帧。
    TraceCheckDepth,
    /// `PyTraceback.SetLine(long)`：更新当前行号。
    TraceLine,
    /// `PyTraceback.PopTo(long)`：弹栈到指定深度。
    TracePopTo,
    /// `PyTraceback.Attach(object)`：把当前栈快照挂到异常上。
    TraceAttach,
    // ── 容器协议（M2.3）──
    /// `PyOps.MakeList(object[])` / `MakeTuple` / `MakeSet`。
    MakeList,
    MakeTuple,
    MakeSet,
    /// `PyOps.MakeDict()`。
    MakeDict,
    /// `PyOps.MakeSlice(object, object, object)`。
    MakeSlice,
    /// `PyOps.MakeBytes(string)`。
    MakeBytes,
    /// `PyOps.GetItem(object, object)`。
    GetItem,
    /// `PyOps.SetItem(object, object, object)`。
    SetItem,
    /// `PyOps.DelItem(object, object)`。
    DelItem,
    /// `PyOps.Contains(object, object) -> bool`。
    Contains,
    /// `PyOps.Len(object) -> long`。
    Len,
    /// `PyOps.Is(object, object) -> bool`。
    IsSame,
    /// `PyOps.ReprValue(object) -> string`。
    ReprValue,
    /// `PyOps.CallBuiltin(string, object[])`。
    DynBuiltin,
    /// 普通函数locals：先完整绑定，再逐槽同步，不构造快照数组。
    FunctionLocalsValidate,
    FunctionLocalsEnsure,
    FunctionLocalsSync,
    /// `PyOps.CallMethod(object, string, object[])`。
    CallMethod,
    /// `PyOps.ListAppend(list, item)`：星号字面量的增量构建。
    ListAppend,
    /// 精确列表/整数守卫的完整False写入循环；失败返回CLR null。
    GuardedListSetFalseLoop,
    /// `PyOps.SetAdd(object, object)` / `SetExtend(object, object)`：按求值顺序修改集合。
    SetAdd,
    SetExtend,
    /// `PyOps.ListExtend(list, seq)`。
    ListExtend,
    /// `PyOps.UnpackCheck(long, long, bool)`：解包数量不符时抛 ValueError（bool 表示有星号）。
    UnpackCheck,
    /// `PyOps.UnpackSequence(object, long) -> object`：非星号解包并冻结为精确 tuple。
    UnpackSequence,
    /// `PyOps.UnpackEx(object, long, long) -> object`：星号解包冻结为前项、新 list、后项 tuple。
    UnpackEx,
    /// `PyOps.IterStart(object) -> object`：建立迭代器。
    IterStart,
    /// `PyOps.IterNextOk(object) -> bool`：推进迭代器。
    IterNextOk,
    /// `PyOps.IterValue(object) -> object`：取当前元素。
    IterValue,
    /// 精确enumerate立即解包：守卫后分别取得索引盒与底层当前值。
    MakeComprehensionList,
    IsEnumerateIterator,
    EnumerateCurrentIndex,
    EnumerateCurrentValue,
    /// `PyOps.ArraySet(object, long, object)`：写数组元素。
    ArraySet,
    /// `PyOps.ArrayGet(object, long) -> object`：读数组元素。
    ArrayGet,
    /// 读取发送值或在真实yield恢复点抛注入异常。
    GeneratorInput,
    /// 内部异常分派完成，要求运行时重新进入resume而非暴露yield。
    GeneratorRetry,
    GeneratorDelegateStart,
    /// 将编译器生成的独立状态机包装为不可普通迭代的协程。
    CoroutineCreate,
    /// 包装异步生成器的编译帧，不可同步迭代。
    AsyncGeneratorCreate,
    /// 用户 yield 的内部封套，区别于委托 await 的挂起值。
    AsyncGeneratorItem,
    /// 通过类型级 __await__ 建立委托，不进行解释执行。
    CoroutineAwaitStart,
    CoroutineEnterAwaitStart,
    CoroutineExitAwaitStart,
    /// 异步迭代的同步入口、每轮槽调用、受信耗尽匹配与专用await获取。
    AsyncIterStart,
    AsyncIterNext,
    AsyncIterIsStop,
    CoroutineNextAwaitStart,
    GeneratorDelegateStep,
    GeneratorDelegateCurrent,
    GeneratorDelegateResult,
    /// `PyOps.CallValue(object, object[], object[], object[]) -> object`：调用一等函数对象。
    CallValue,
    /// 通用伴生体显式冷调用；真实函数弱键分派，不改普通CallValue热路。
    CallValueGeneric,
    // ── 闭包 cell（M3.0）──
    /// `PyOps.CellNew() -> object`：创建 `object[1]`，槽位放「未赋值」哨兵。
    CellNew,
    /// `PyOps.CellGet(object, string) -> object`：读 cell，未赋值抛 `UnboundLocalError`。
    CellGet,
    /// `PyOps.CellSet(object, object)`：写 cell。
    CellSet,
    /// `PyOps.CellGetFree(object[], long, string) -> object`：读外层 cell
    /// （env + 下标一步完成），未赋值抛 free variable 版 `NameError`。
    CellGetFree,
    /// `PyOps.TypeObject(string) -> object`：内建构造名作为值使用时的类型对象。
    TypeObject,
    /// `PyOps.LoadDefaultBuiltin(string) -> object`：默认域真实字典冷读取，可抛错且不可缓存。
    LoadDefaultBuiltin,
    BuiltinFunction,
    /// `PyOps.FunctionModule(object, object)`：定义点写入已冻结的真实模块成员。
    FunctionModule,
    /// PyStockThinFunctions.LoadGlobal(object lease, string name)。
    StockThinLoadGlobal,
    /// 实际canonical函数的受信Python语义kind冷登记；只有显式inspect profile发射。
    FunctionIntrospectionKind,
    /// 读取真实函数实例的Defaults；只在成功的静态def发布处更新直调默认值槽。
    FunctionDefaults,
    /// 比较真实callee和已验证私有def锚点，并拒绝已观察/改写的默认值状态。
    FunctionDefaultsUnobserved,
    FunctionMetadata,
    /// 新词法类事务的固定ABI；Prepare只建namespace，Finish才得到类。
    LexicalClassPrepare,
    /// 仅单个冻结的根对象，不接收普通基类数组。
    LexicalNamedTuplePrepare,
    /// provider 三参数前言：先完成真实 prepare，再由 CIL 查询并初始化元数据。
    ForeignClassPrepare,
    LexicalClassFinish,
    /// 类体或终结失败后清理外部构造事务；固定(object)->void，幂等且保留原异常。
    ClassDefinitionAbort,
    LexicalNamespaceContains,
    LexicalNamespaceGet,
    LexicalNamespaceSet,
    ClassNamespaceGet,
    /// 当前类自身原始字典是否包含名字，不执行描述符或继承查找。
    ClassNamespaceContains,
    DeclareDataclass,
    /// 普通类最终own namespace冷处理；固定(object)->void。
    FinalizeOrdinaryClass,
    FinalizeReflectedOrdinaryClass,
    /// 完成普通Enum成员规范化，成功后才允许公开类绑定。
    EnumFinalize,
    /// 仅普通 Enum 赋值；在当前位置核对 callee，再按此前整数成员求值。
    EnumAuto,
    /// 只有HIR已验证的原生Enum基类走此构造入口，普通类创建不能绕过成员转换。
    EnumCreate,
    /// 创建TypedDict私有类体命名空间，并验证真实基值。
    TypedDictBegin,
    /// 合并TypedDict字段元数据，返回可公开的真实类型。
    TypedDictFinish,
    /// `PyRuntimeBases.ValidatePreparedSingleBase(object) -> object`：检查普通类、整个祖先链或受限原生声明。
    ValidateOrdinaryBase,
    /// 大字典逐对插入：先拒绝非精确标量键，不调用用户hash/eq。
    DictSetScalarKey,
    /// `PyOps.DictUnpackMapping(object, object)`：字面量mapping-only合并。
    DictUnpackMapping,
    /// 仅真实 type 且需要交错求值时创建一次性查重状态。
    BeginTypeKeywords,
    /// type 关键字组即时快照，对其它真实目标是恒等映射。
    CaptureTypeKeyword,
    ApplyDataclass,
    /// `PyOps.ArgError(int, string) -> object`：绑定失败时抛 `TypeError`（永不返回）。
    ArgError,
    /// `PyOps.StarArg(object) -> object`：给 `*iterable` 实参打标记，由运行时展开。
    StarArg,
    /// `PyOps.FormatValue(object, string, int) -> string`：f-string 的单段格式化。
    FormatValue,
    // ── 类与属性协议（M2.5 / M2.6）──
    /// `PyOps.MakeClass(string, object[], object) -> object`：创建类对象。
    /// 第三个参数是异常类的工厂委托（普通类传 `null`）。
    MakeClass,
    /// 普通MI族冷准备；仅配合类体后Finalize及延后公开合同。
    PrepareOrdinaryMiClass,
    /// NativeAOT静态普通菱形成员；实基按模块令牌和编译期绑定键核对。
    PrepareSiblingClass,
    /// 由已审计的 ABC 视图来源图选择，运行时再次验证真实基对象。
    #[cfg(feature = "native-abc-views")]
    PrepareNativeViewClass,
    /// 动态单基的延后发布准备；真实布局仍由运行时沿原单基规则验证。
    PrepareRuntimeDerivedClass,
    #[cfg(feature = "native-type-factory")]
    PrepareOwnedType,
    #[cfg(feature = "native-type-factory")]
    CaptureOwnedTypeCall,
    #[cfg(feature = "native-int-subclass")]
    PrepareIntSubclass,
    /// `PyOps.SetAttr(object, string, object)`：实例 / 类属性写入。
    SetAttr,
    /// `PyOps.DelAttr(object, string)`：实例 / 类属性删除。
    DelAttr,
    /// `PyOps.Decorate(int, object) -> object`：应用 property / staticmethod / classmethod。
    Decorate,
    /// 默认 C3 的真实类域/模块/内建查找，核对当前描述符实物，绝不调用同名替代物。
    CaptureLinkedDescriptor,
    /// 当前真实类命名空间前序规范property的原生setter访问器。
    CaptureLinkedPropertySetter,
    /// 默认闭图中读取真实外层值；只接受无自定义描述符协议的受支持原生值。
    CaptureLinkedNamespaceValue,
    /// 已选的真实顶层 def 完成求值后签发当次执行凭据。
    PublishLinkedFunction,
    /// 实际前序普通 helper 完成后的独立收据，不授父图权限。
    PublishLinkedSetterHelper,
    /// 当前已选类体唯一零参构造站点，实际调用一次。
    ConstructLinkedSetterValue,
    /// 合法类域外层名字读取，普通 def 还须核指定源模块及其已提交的当次对象。
    CaptureLinkedFunctionValue,
    CaptureLinkedQualifiedBase,
    // ── 模块系统（M2.7）──
    /// `PyModules.Import(string) -> object`：导入并返回模块对象（带缓存与循环处理）。
    ImportModule,
    /// 读取已缓存模块的初始运行位置；不会触发import或用户属性协议。
    ModuleFile,
    /// 本次导入元数据快照：(str, str) -> Dynamic。
    ModuleMetadata,
    /// `PyModules.ImportAttr(string, string) -> object`：`from m import name` 的取值。
    ImportAttr,
    /// 已认证普通包的单个公开中转槽，不补读子模块。
    ReadLinkedPackageMember,
    /// 名称表在捕获的源包上全部预处理后方可写入调用者。
    PrepareNativeFromList,
    ReadNativeFromList,
    FrozenRelativeFromList,
    ReadFrozenRelative,
    PrepareHardNamedFromList,
    PrepareHardRelativeFromList,
    ReadHardNamedFromList,
    /// 在已运行的目标模块上，校验导出形状后逐项活读写回。
    ImportStar,
    ImportFlowStar,
    ImportHiddenFlowStar,
    ImportAnnotationFlowStar,
    ImportDeletionFlowStar,
    /// 仅实际普通包冲突接收位点：独立注册收据绑定原始相对目标。
    ImportPackageFlowStar,
    OpenFlowStar,
    OpenHiddenFlowStar,
    OpenAnnotationFlowStar,
    OpenDeletionFlowStar,
    RecordDeletionFlowStar,
    RecordFlowStar,
    OpenFacade,
    PackageKeyGuard,
    /// 调用者显式context与实际零参callee；只在direct_globals能力下使用。
    InstanceDirectGlobals,
}
