//! HIR 数据结构定义。只有数据，不含逻辑。

use la_arena::{Arena, Idx};
use ryupy_base::{FileId, TextRange};

pub type FuncId = Idx<Function>;
pub type ModuleVarId = Idx<ModuleVar>;
pub type ClassId = Idx<Class>;
pub type LocalId = Idx<Local>;
pub type ExprId = Idx<Expr>;
pub type StmtId = Idx<Stmt>;
pub type HandlerId = Idx<Handler>;

/// 标识符。先用最朴素的 `Box<str>`，等 profile 证明有必要再换成字符串驻留（lasso）。
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct Name(pub Box<str>);

impl Name {
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl From<&str> for Name {
    fn from(s: &str) -> Self {
        Name(s.into())
    }
}

impl std::fmt::Display for Name {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(self.as_str())
    }
}

// ───────────────────────────── 模块级 ─────────────────────────────

/// 模块的身份信息，全部由 driver 提供（HIR 不读文件）。
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ModuleInfo {
    /// 显式候选合同；只允许顶层单参数return-name函数。
    pub stock_thin_functions: bool,
    /// driver 冻结的外部类构造能力；只有该域需要类体失败时的原生命名空间清理。
    pub foreign_class_construction: bool,
    /// 显式inspect provider profile才发布受信函数种类；普通构建保持原def发射。
    pub introspection_profile: bool,
    /// 模块真实名字绑定到每个模块对象独立的运行时命名空间。
    pub instance_globals: bool,
    pub instance_capabilities: ryupy_base::InstanceCapabilities,
    /// 仅实际构建开启：前言从本次导入对象获取冷位置与四个元数据初值。
    pub resolve_file_at_runtime: bool,
    /// 点分绝对模块名；入口文件固定为 `__main__`。
    pub name: String,
    /// `__package__`：包内的模块是所在包名，包的 `__init__.py` 是自身名字，入口为空串。
    pub package: String,
    /// `__file__`：traceback 与模块属性展示用的文件名。
    pub file: String,
}

/// 模块级变量（M2.7）。
///
/// 模块顶层赋值、导入绑定、`global` 声明以及 `__name__` 等特殊名字都落在这里。
/// 它们在 MIR 里是静态槽位，模块对象通过生成的 getter/setter 暴露给导入方。
#[derive(Debug)]
pub struct ModuleVar {
    pub name: Name,
    pub range: TextRange,
    /// 模块级 `x: int = ...` 的标注，供类型推导取提示。
    pub annotation: Option<TypeRef>,
    /// 被函数里的 `global` 声明过。这类名字的读写走动态路径。
    pub is_global: bool,
    /// 源码可能删除此模块绑定；独立于值类型，普通数值仍保typed槽。
    pub may_delete: bool,
    /// 星号导入候选未绑定时允许裸名回退；不伪造删除，也不改变模块属性。
    pub star_builtin_fallback: bool,
}

/// 没有真实实例包的构建不创建集合；多单元仅共享一份不可变目标索引。
#[derive(Debug)]
pub struct NativePackageChildren {
    /// 当前源包目录一次完整扫描所得的第一段文件名；None 表示没有任何缺失证明。
    pub occupied: Option<std::collections::BTreeSet<String>>,
}
impl NativePackageChildren {
    pub fn proves_absent(&self, name: &str) -> bool {
        self.occupied
            .as_ref()
            .is_some_and(|entries| !entries.contains(name))
    }
}
pub type NativeFromListTargets =
    Option<std::sync::Arc<std::collections::BTreeMap<String, NativePackageChildren>>>;

/// 默认闭合类体的源位置证据；空集合不影响其他模块或 JIT。
#[derive(Debug, Default)]
pub struct LinkedClassSites {
    /// 已认证父表达式的实际模块接收者及其属性。
    pub qualified_bases: rustc_hash::FxHashMap<TextRange, (String, String)>,
    /// 仅在实际选中类父链上，且精确匹配顶层单成员语句时签发。
    pub package_members: rustc_hash::FxHashMap<TextRange, (String, String)>,
    /// 仅在已认证源模块中的真实顶层定义执行点签发。
    pub issued: rustc_hash::FxHashSet<FuncId>,
    /// 单个外层名字读取所允许的准确源模块与词法定义名。
    pub function_reads: rustc_hash::FxHashMap<TextRange, (String, String)>,
    /// 在真正的 def 位置读取的单个描述符装饰器。
    pub descriptors: rustc_hash::FxHashMap<FuncId, (Name, bool)>,
    /// 外层值按本模块的实际赋值语句区间读取。
    pub values: rustc_hash::FxHashMap<TextRange, Name>,
    /// 独立 helper 收据；真实直属 ClassId、原公开绑定、定义源码 token。
    pub setter_helpers: rustc_hash::FxHashMap<ClassId, (Name, String)>,
    /// 实际已选 class Attr 构造站点；同次 helper ClassId 与实际源 token。
    pub setter_calls: rustc_hash::FxHashMap<TextRange, (ClassId, ClassId, Name, String)>,
    /// 实际同类raw property的setter更新；不签发其它访问器或布局。
    pub property_setters: rustc_hash::FxHashMap<FuncId, (ClassId, Name)>,
}

/// 非授予性语句收据：MIR 复核真实绝对模块、成员顺序与同一源范围，再使用目录缺失事实。
#[derive(Debug, Clone)]
pub struct HardRelativeSite {
    pub level: u32,
    pub raw: String,
    /// 每一候选目标均有独立物理来源；包另携针对本语句成员的真实缺项。
    pub targets: std::collections::BTreeMap<String, Vec<String>>,
}
#[derive(Debug, Clone)]
pub struct HardNamedSite {
    pub relative: Option<HardRelativeSite>,
    pub module: String,
    pub members: Vec<String>,
    pub absent: Vec<String>,
}

/// 同一普通模块实际导入位置与逐个已选星号语句共享的动态目标槽。
#[derive(Debug, Clone)]
pub struct FlowAliasSlot {
    pub import_range: ryupy_base::TextRange,
    pub star_ranges: Vec<ryupy_base::TextRange>,
}

#[derive(Debug)]
pub struct Module {
    /// 同图可选入两阶段命名导入的原生包目标；未选中的模块不改变既有调用成本。
    pub native_fromlist_targets: NativeFromListTargets,
    pub linked_class_sites: LinkedClassSites,
    /// 经认证的纯导入包：显式导入与子模块挂接共用模块 setter，保留首次发布顺序。
    pub legacy_facade: bool,
    /// 实际绝对命名语句范围映射到已证缺少的源子项；仅链接器填入。
    pub hard_named_sites: std::collections::BTreeMap<(usize, usize), HardNamedSite>,
    /// 只有通过同次编译图核定的来源开启真实公开键写入收据。
    pub legacy_star_flow: bool,
    pub legacy_hidden_flow: bool,
    pub legacy_annotation_flow: bool,
    pub legacy_deleted_exports: std::collections::BTreeSet<String>,
    pub star_deletion_flow_sources: std::collections::BTreeSet<String>,
    pub flow_alias_slots: std::collections::BTreeMap<String, FlowAliasSlot>,
    /// 真实 ordinary Package 接收方的已证冲突站点；不成为 flow 来源。
    pub package_flow_alias_sites: rustc_hash::FxHashSet<ryupy_base::TextRange>,
    /// 精确同文件星号站点；仅新显式普通Instance接收域。
    pub receiver_star_sites: rustc_hash::FxHashMap<ryupy_base::TextRange, crate::ReceiverStarSite>,
    pub star_annotation_flow_sources: std::collections::BTreeSet<String>,
    pub star_hidden_flow_sources: std::collections::BTreeSet<String>,
    pub star_flow_sources: std::collections::BTreeSet<String>,
    /// 被静态模块异常 handler 使用的稳定导入别名；外部重绑定明确拒绝。
    pub protected_exports: Vec<String>,
    pub file: FileId,
    /// 源文件名。traceback 的 `File "..."` 与诊断都要用它，由 driver 提供。
    pub source_name: String,
    pub info: ModuleInfo,
    pub functions: Arena<Function>,
    pub classes: Arena<Class>,
    /// 模块级变量。
    pub vars: Arena<ModuleVar>,
    /// 模块顶层定义的函数（不含类方法），按源码顺序。
    pub top_functions: Vec<FuncId>,
    /// 模块顶层定义的类，按源码顺序。
    pub top_classes: Vec<ClassId>,
    /// 顶层语句组成的隐式入口函数。
    pub main: FuncId,
    /// 所有参数默认值表达式；它们的 `ExprId` 都位于 `main` 的 body 中。
    ///
    /// Python 在模块作用域、`def` 执行时求值默认值，因此它们不是任何用户函数体的一部分。
    /// 单独列出是为了让类型检查（在 main 上下文）覆盖它们。
    pub default_exprs: Vec<ExprId>,
}

#[derive(Debug)]
pub struct Function {
    /// 合成推导式来源，和用户def/lambda分开登记。
    pub is_comprehension: bool,
    /// 真实源码定义来源；隐式函数保持未知。
    pub definition: Option<crate::DefinitionInfo>,
    pub name: Name,
    pub kind: FunctionKind,
    pub params: Vec<Param>,
    pub ret: Option<TypeRef>,
    pub body: Body,
    pub range: TextRange,
    /// 闭包信息（M3.0）：free 变量、被捕获的 cell 局部与嵌套函数标记。
    ///
    /// 由 `closures.rs` 在 lowering 之前分析整个 AST 填写；对顶层函数
    /// `free` / `cells` 通常为空，`has_nested` 标记体内是否有嵌套 def / lambda。
    pub closure: ClosureInfo,
    /// 需要惰性显式状态机：含 yield（包括不可达分支）或 async def；具体协议由 is_coroutine 区分。
    pub is_generator: bool,
    /// 函数来自 async def，允许 await；异步生成器另有独立发布协议。
    pub is_coroutine: bool,
    /// 当前 async def 的词法作用域包含 yield；包括优化前不可达的产出。
    pub is_async_generator: bool,
    /// 首条字符串语句的文档内容；没有文档时为 None。
    pub docstring: Option<FunctionDocstring>,
    /// 定义位置求值的真实注解对象，与静态类型线索分开保存。
    pub annotation_values: Vec<(Name, ExprId)>,
}

/// 一个函数作用域的闭包分析结果。
#[derive(Debug, Default, Clone)]
pub struct ClosureInfo {
    /// 真实隐式 __class__ 自由绑定的词法类来源；局部同名 cell 不使用此标记。
    pub class_cell: Option<ClassId>,
    /// 本函数引用的外层 cell（含 `nonlocal`），顺序即 env 数组下标。
    ///
    /// 创建本函数对象时，外层按此顺序把对应的 cell 装进 env；
    /// 函数体内通过 `ExprKind::Free(idx)` / `AssignTarget::Free(idx)` 访问。
    pub free: Vec<Name>,
    /// 本函数内被嵌套函数捕获的局部名（需要装箱成 cell），按发现顺序。
    pub cells: Vec<Name>,
    /// 体内存在嵌套 `def` / lambda：本函数降级为动态路径并在 def 位置创建函数对象。
    pub has_nested: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FunctionKind {
    /// 用户写的 `def`。
    User,
    /// 嵌套 `def` / lambda（M3.0）：在 def 位置通过 `MakeFunction` 创建运行时对象，
    /// 没有模块级静态槽位；调用一律走运行时 `call_value`。
    Nested,
    /// 由顶层语句合成的入口。
    ModuleMain,
}

/// 参数在调用绑定中的角色（对应 Python 的 `/` 与 `*` 分隔）。
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ParamKind {
    /// `/` 之前：只能按位置传入。
    PositionalOnly,
    /// 普通参数：位置或关键字都可以。
    PositionalOrKeyword,
    /// `*args`：收集多出来的位置实参。
    VarPositional,
    /// `*` 之后：只能按关键字传入。
    KeywordOnly,
    /// `**kwargs`：收集未知的关键字实参。
    VarKeyword,
}

#[derive(Debug)]
pub struct Param {
    pub local: LocalId,
    pub annotation: Option<TypeRef>,
    /// 默认值表达式。**该 `ExprId` 属于模块入口函数（main）的 body**：
    /// Python 在 `def` 执行时（模块作用域）求值默认值，而不是每次调用时求值。
    pub default: Option<ExprId>,
    pub kind: ParamKind,
    pub range: TextRange,
}

/// 调用实参：位置、`*args`、关键字、`**kwargs` 四种形态。
#[derive(Clone, Debug)]
pub enum CallArg {
    Positional(ExprId),
    Starred(ExprId),
    Keyword(Name, ExprId),
    DoubleStarred(ExprId),
}

impl CallArg {
    /// 该实参对应的表达式（关键字实参取右侧的值）。
    pub fn expr(&self) -> ExprId {
        match self {
            CallArg::Positional(id)
            | CallArg::Starred(id)
            | CallArg::Keyword(_, id)
            | CallArg::DoubleStarred(id) => *id,
        }
    }
}

pub use crate::class_hir::*;

/// 源码中写出来的类型标注（尚未检查）。
#[derive(Clone, Debug, PartialEq)]
pub enum TypeRef {
    Int,
    Float,
    Bool,
    Str,
    None,
    /// 合法运行时注解，不据此限制实参或推断存储布局。
    Runtime,
    /// 用户定义的类，名字已解析。
    Class(ClassId),
    /// 无法识别的标注；已经报过错，下游当作 `Error` 类型处理。
    Error,
}

// ───────────────────────────── 函数体 ─────────────────────────────

#[derive(Debug, Default)]
pub struct Body {
    /// 仅真实 if/elif 中跨到其他行的单行叶：求值行与成功后恢复的语句行。
    pub condition_lines: rustc_hash::FxHashMap<ExprId, (u32, u32)>,
    /// 仅本函数实际拥有、由推导写入的局部槽；只对急切读取恢复本地未绑定语义。
    pub eager_named_cells: Vec<LocalId>,
    /// AST零参直接Name globals调用的源码事实；MIR仍须独立能力/context。
    pub direct_globals_calls: Vec<(ExprId, ExprId)>,
    /// 可支持直接 locals() 的普通函数；源码可见槽按 CPython 编译访问顺序排列。
    pub function_locals: Option<Vec<LocalId>>,
    pub locals: Arena<Local>,
    pub exprs: Arena<Expr>,
    pub stmts: Arena<Stmt>,
    /// `except` 分支：与语句分开存放，避免 `StmtKind` 过大。
    pub handlers: Arena<Handler>,
    /// 函数体顶层语句序列。
    pub root: Vec<StmtId>,
}

#[derive(Debug)]
pub struct Local {
    pub name: Name,
    /// `x: int = ...` 这种带标注的声明会填在这里。
    pub annotation: Option<TypeRef>,
    pub is_param: bool,
    /// 第一次出现的位置，用于诊断。
    pub range: TextRange,
}

pub use crate::expr_types::*;

#[derive(Debug)]
pub struct Stmt {
    pub kind: StmtKind,
    pub range: TextRange,
    /// 语句起始行号（1 起）。traceback 直接用它，MIR 不需要再回查源码。
    /// 0表示纯合成控制流，没有新的源码执行位置，不能覆盖最后一条真实语句行号。
    pub line: u32,
}

#[derive(Debug)]
pub enum StmtKind {
    Expr(ExprId),
    /// 普通赋值、带标注赋值、增量赋值（已展开）都落到这里。
    Assign {
        target: AssignTarget,
        value: ExprId,
    },
    Return(Option<ExprId>),
    /// 语句型暂停；生成器表达式与 send 的结果值另行接入。
    Yield(Option<ExprId>),
    If {
        cond: ExprId,
        then_: Vec<StmtId>,
        else_: Vec<StmtId>,
    },
    While {
        cond: ExprId,
        body: Vec<StmtId>,
        /// `while ... else:`：循环**正常结束**（条件变假）时执行；`break` 跳过。
        orelse: Vec<StmtId>,
    },
    /// `for var in <可迭代对象>`：通用迭代协议。
    ForEach {
        var: Binding,
        iter: ExprId,
        body: Vec<StmtId>,
        /// `for ... else:`：迭代耗尽时执行；`break` 跳过。
        orelse: Vec<StmtId>,
    },
    /// `for var in range(start, stop, step)` 的专用形式，编译为原生计数循环，不产生迭代器对象。
    ForRange {
        var: Binding,
        start: ExprId,
        stop: ExprId,
        step: Option<ExprId>,
        body: Vec<StmtId>,
        /// `for ... else:`：迭代耗尽时执行；`break` 跳过。
        orelse: Vec<StmtId>,
    },
    Break,
    Continue,
    Pass,
    /// 在真实模块D中执行SETUP_ANNOTATIONS，不覆盖已存在的对象。
    SetupAnnotations,
    /// 内部节点：普通静态绑定def的执行点，准备默认值/注解并创建、发布新函数。
    ///
    /// Python 在 `def` 执行时求值默认值；把它保留成一条语句（而不是统一提到开头），
    /// 默认值才能引用此前的模块变量；节点不把该函数降级为动态公开绑定。
    FunctionDefaults(FuncId),
    /// 嵌套 `def`（M3.0）：在执行位置创建函数对象并写入绑定名。
    ///
    /// 参数默认值也在此时于**外层作用域**求值（每次执行 def 都会产生新的默认值数组）。
    /// `target` 是函数对象写入的位置：外层函数里是局部变量，模块顶层是模块变量。
    NestedDef {
        func: FuncId,
        target: AssignTarget,
    },
    /// 装饰定义：表达式属于定义位置的外层 body，源码顺序求值、逆序应用。
    /// defaults / 原函数对象在装饰表达式之后创建，全部成功后才更新 target。
    DecoratedDef {
        func: FuncId,
        target: AssignTarget,
        decorators: Vec<ExprId>,
    },
    /// `raise [exc [from cause]]`；两者都为 `None` 表示裸重抛。
    Raise {
        value: Option<ExprId>,
        cause: Option<ExprId>,
    },
    /// 顺序删除模块绑定、已支持局部或属性/下标；目标本身不执行普通名字读取。
    Delete(Vec<ExprId>),
    /// 顶层 `class` 定义。MIR 在**定义位置**创建类对象并顺序执行类体，
    /// 保证类属性求值、方法对象创建与模块语句的先后关系正确。
    ClassDef(ClassId),
    /// `import x` / `import x as y` / `import a.b`（M2.7）。
    ///
    /// `bind_root` 表示 `import a.b` 没有别名：Python 只把顶层包 `a` 绑定到命名空间。
    Import {
        /// 绝对模块名。
        module: String,
        bind: Binding,
        bind_root: bool,
    },
    /// 普通 from 导入或经来源和槽位认证的模块级星号导入。
    ImportFrom {
        /// None 为普通导入；Some 指明运行时是否必须有显式 __all__。
        star_explicit: Option<bool>,
        /// 实例执行保留原始相对信息，静态发现不决定运行期包。
        relative: Option<(u32, String)>,
        /// 绝对模块名。
        module: String,
        /// 依次绑定：导入方看到的名字 → 目标模块里的名字。
        names: Vec<(String, Binding)>,
    },
    /// `try` 语句：`body` / `handlers` / `else` / `finally` 四部分，任意一部分可以为空。
    ///
    /// HIR 保留 Python 的四段结构，不提前去糖成「嵌套 try」：MIR 需要知道
    /// 「哪些块属于受保护区域」「哪些块属于 else」「finally 要包住哪些部分」，
    /// 这些信息一旦被去糖就失去了。
    Try {
        body: Vec<StmtId>,
        handlers: Vec<HandlerId>,
        orelse: Vec<StmtId>,
        finalbody: Vec<StmtId>,
    },
}

/// `except` 分支。独立分配在 [`Body::handlers`] 里，`Try` 只持有 ID。
#[derive(Debug)]
pub struct Handler {
    /// 来源与分派显式保存，裸链不能从type_expr存在性推断。
    pub semantics: crate::HandlerSemantics,
    /// 匹配的异常类型名；`None` 表示裸 `except:`。
    ///
    /// 之所以在 HIR 就把 `except ValueError` 解析成名字而不是保留表达式：
    /// 匹配交给 CIL 的类型化 catch，需要的是**类型**而不是运行时可调用对象。
    /// `except (TypeError, ValueError)` 展开成多个名字。用户自定义异常类在 M2.6
    /// 接入：类名与内建异常名一样作为 catch 的类型标识（codegen 会生成对应的
    /// CLR 异常子类，保持 CLR 与 Python 继承树同构）。
    pub types: Option<Vec<String>>,
    /// 动态链的真实目标表达式；与types互斥，两者皆None仅表示裸except。
    /// 仅mixed链保存全部非bare目标，静态链不增加表达式arena或改变旧EH。
    pub type_expr: Option<ExprId>,
    /// 动态目标开始求值时使用的except头行；静态/裸handler不发射此行。
    pub type_line: u32,
    /// `as name` 绑定的目标（函数内是局部变量，模块顶层是模块变量）。
    pub name: Option<Binding>,
    pub body: Vec<StmtId>,
    pub range: TextRange,
}

/// 一个可赋值目标。函数内是局部变量，模块顶层是模块变量（M2.7）；
/// `nonlocal` 声明的名字是外层 cell（M3.0）。
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Binding {
    Local(LocalId),
    ModuleVar(ModuleVarId),
    /// 外层函数的 cell（`nonlocal`）。
    Free(usize),
}

pub use crate::assign_target::{AssignTarget, SequenceItem, SequenceTarget};

/// 函数文档字符串保留精确码点，避免非字符串值进入定义元数据。
#[derive(Clone, Debug)]
pub enum FunctionDocstring {
    Text(Box<str>),
    Unicode(Box<[u32]>),
}
