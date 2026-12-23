//! 单函数语句降级的借用上下文与默认表达式降级。
use super::{
    Arena, Body, Diagnostic, ExprId, ExprLowerCtx, FileId, FunctionScope, FxHashMap, GlobalScope,
    ModuleVar, ModuleVarId, Name, ast,
};

pub(crate) struct StmtLowerCtx<'a> {
    pub(crate) file: FileId,
    pub(crate) diagnostics: &'a mut Vec<Diagnostic>,
    pub(crate) global_scope: &'a GlobalScope,
    pub(crate) func_scope: &'a mut FunctionScope,
    /// 模块级变量表：模块作用域里的名字直接落到这里。
    pub(crate) module_vars: &'a FxHashMap<Name, ModuleVarId>,
    /// 模块级变量 arena；`x: T = ...` 要在 lowering 时补上标注。
    pub(crate) vars: &'a mut Arena<ModuleVar>,
    /// 当前函数直属语句索引；嵌套suite不更新，用于局部导入的结构化支配证明。
    pub(crate) direct_stmt_index: usize,
    /// 是否位于模块顶层；函数导入仍在原语句位置执行。
    pub(crate) module_scope: bool,
    pub(crate) lexical_owner: crate::lexical_class_lower::Owner,
    /// 动态局部删除无须暴露 f_locals；同步生成器只开放无闭包的 Legacy 快槽。
    pub(crate) allow_local_delete: bool,
    /// 仅普通 Legacy 函数可以删除自己拥有的共享槽，不能删除自由变量。
    pub(crate) allow_cell_delete: bool,
    /// 当前模块的 `__package__`，用于把相对导入换算成绝对模块名。
    pub(crate) package: &'a str,
    /// 已解析的类（`except` 需要判断用户类是否属于异常家族）。
    pub(crate) classes: &'a Arena<crate::hir::Class>,
    /// 嵌套 def / lambda 的 AST 位置 → FuncId（M3.0，见 closures.rs）。
    pub(crate) nested_funcs: &'a FxHashMap<ryupy_base::TextRange, crate::hir::FuncId>,
    /// 嵌套函数的默认值：在**外层作用域** def 位置求值，先暂存、循环结束后
    /// 回填进对应函数的 `Param::default`。
    pub(crate) nested_defaults: &'a mut crate::definition_metadata::DefinitionMetadata,
    pub(crate) body: &'a mut Body,
    pub(crate) loop_depth: usize,
    /// 当前所处的 `except` 体层数。只有 > 0 时裸 `raise` 才有意义。
    pub(crate) handler_depth: usize,
    /// 每一行的起始字节偏移，用于把 `TextRange` 换算成行号。
    pub(crate) line_starts: &'a [usize],
}

/// 把参数默认值表达式降级到模块入口函数的 body。
///
/// 默认值在模块作用域求值，因此这里用空函数作用域 + 模块变量表解析名字；
/// 默认值里若还有 lambda（带参数默认值），同样登记进 `nested_defaults`。
#[allow(clippy::too_many_arguments)]
pub(crate) fn lower_default_expr(
    class_names: Option<&crate::class_scope::ClassScope>,
    file: FileId,
    global_scope: &GlobalScope,
    module_vars: &FxHashMap<Name, ModuleVarId>,
    nested_funcs: &FxHashMap<ryupy_base::TextRange, crate::hir::FuncId>,
    nested_defaults: &mut crate::definition_metadata::DefinitionMetadata,
    body: &mut Body,
    diagnostics: &mut Vec<Diagnostic>,
    expr: &ast::Expr,
) -> ExprId {
    let scope = FunctionScope::default();
    let mut ctx = ExprLowerCtx {
        class_names,
        allow_yield: false,
        file,
        global_scope,
        func_scope: &scope,
        module_vars,
        nested_funcs,
        nested_defaults,
        body,
        diagnostics,
    };
    ctx.lower_expr(expr)
}
