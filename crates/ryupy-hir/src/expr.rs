//! 表达式 AST → HIR 降级。
//!
//! 流程与要点：
//! 1. **字面量与变量**：
//!    - 将各类数值、布尔、字符串与 None 转换为 [`Literal`]；
//!    - 按照 LEGB 规则（局部变量 → 全局函数/类 → 内建）解析变量；
//!    - 模块级读取保留共享槽身份；真正未知名字在模块降级结束后登记，运行时检查绑定。
//! 2. **运算符与去糖**：
//!    - 二元与一元算符：映射为 [`BinOp`] 与 [`UnaryOp`](crate::hir::UnaryOp)；
//!    - 链式比较（`a < b < c`）：保留操作数顺序，MIR 负责单次求值与短路；
//!    - 多元布尔逻辑（`a and b and c`）：展开为左结合的二元 [`BoolOp`] 树；
//!    - 条件表达式（`then_ if cond else else_`）：降级为 [`IfExp`]。
//! 3. **健壮性**：
//!    - 遇到不受支持的语法结构，生成 [`Diagnostic`] 并产出 [`ExprKind::Missing`]，绝不 panic。

use rustc_hash::FxHashMap;
use ryupy_base::{Diagnostic, FileId, Ranged, Span, TextRange};
use ryupy_syntax::ast;

use crate::hir::{Body, Expr, ExprId, ExprKind, FuncId, Literal, ModuleVarId, Name};
use crate::operator::{map_bin_op, map_bool_op, map_unary_op};
use crate::scope::{FunctionScope, GlobalScope, Resolution, resolve_builtin};

pub struct ExprLowerCtx<'a> {
    /// 仅类体当前已绑定名称；方法/lambda函数体不继承该命名空间。
    pub class_names: Option<&'a crate::class_scope::ClassScope>,
    /// 模块默认值和类体不能包含 yield；函数体/嵌套默认值可以。
    pub allow_yield: bool,
    pub file: FileId,
    pub global_scope: &'a GlobalScope,
    pub func_scope: &'a FunctionScope,
    /// 模块级变量表；模块作用域里的名字直接解析到这里。
    pub module_vars: &'a FxHashMap<Name, ModuleVarId>,
    /// 嵌套 def / lambda 的 AST 位置 → FuncId（M3.0）。lambda 表达式靠它找到
    /// 分析阶段分配的函数；类体等未分析位置查不到，明确拒绝。
    pub nested_funcs: &'a FxHashMap<TextRange, FuncId>,
    /// lambda 参数默认值：在**外层作用域** lambda 位置求值，先暂存、
    /// 循环结束后回填进对应函数的 `Param::default`（与嵌套 def 一致）。
    pub nested_defaults: &'a mut crate::definition_metadata::DefinitionMetadata,
    pub body: &'a mut Body,
    pub diagnostics: &'a mut Vec<Diagnostic>,
}

impl<'a> ExprLowerCtx<'a> {
    pub fn lower_expr(&mut self, expr: &ast::Expr) -> ExprId {
        let range = expr.range();
        let kind = match expr {
            ast::Expr::Await(value) if cfg!(feature = "native-coroutines") => ExprKind::Await {
                value: self.lower_expr(&value.value),
                context: crate::AwaitContext::Expression,
            },
            ast::Expr::Named(named) => {
                let target = match named.target.as_ref() {
                    ast::Expr::Name(name)
                        if self.class_names.is_none()
                            && self.func_scope.named_candidates.contains(&range) =>
                    {
                        let name = Name::from(name.id.as_str());
                        self.func_scope
                            .locals
                            .get(&name)
                            .filter(|_| !self.func_scope.cells.contains(&name))
                            .copied()
                    }
                    _ => None,
                };
                if let Some(target) = target {
                    ExprKind::NamedLocal {
                        target,
                        value: self.lower_expr(&named.value),
                    }
                } else if self.func_scope.outer_writes.contains(&range)
                    && let ast::Expr::Name(name) = named.target.as_ref()
                    && let Some(free) = self.func_scope.free_index(&Name::from(name.id.as_str()))
                {
                    ExprKind::NamedOuter {
                        free,
                        value: self.lower_expr(&named.value),
                    }
                } else if let Some(&slot) = self.global_scope.named_module.get(&range)
                    && self.class_names.is_none()
                    && let ast::Expr::Name(name) = named.target.as_ref()
                    && !self
                        .func_scope
                        .locals
                        .contains_key(&Name::from(name.id.as_str()))
                    && !self
                        .func_scope
                        .free
                        .contains_key(&Name::from(name.id.as_str()))
                {
                    ExprKind::NamedModule {
                        slot,
                        value: self.lower_expr(&named.value),
                    }
                } else {
                    self.diagnostics.push(
                        Diagnostic::error(
                            Span::new(self.file, range),
                            "赋值表达式目标并非已验证的模块槽、普通函数快槽或推导外层槽",
                        )
                        .with_code("E0100"),
                    );
                    ExprKind::Missing
                }
            }
            ast::Expr::Yield(value) => {
                if self.allow_yield {
                    ExprKind::Yield(value.value.as_deref().map(|value| self.lower_expr(value)))
                } else {
                    self.diagnostics.push(
                        Diagnostic::error(Span::new(self.file, range), "yield 只能出现在函数体内")
                            .with_code("E0100"),
                    );
                    ExprKind::Missing
                }
            }
            ast::Expr::YieldFrom(value) => {
                if self.allow_yield {
                    ExprKind::YieldFrom(self.lower_expr(&value.value))
                } else {
                    self.diagnostics.push(
                        Diagnostic::error(
                            Span::new(self.file, range),
                            "yield from 只能出现在函数体内",
                        )
                        .with_code("E0100"),
                    );
                    ExprKind::Missing
                }
            }
            ast::Expr::NumberLiteral(num) => match &num.value {
                ast::Number::Int(int_val) => {
                    // 先试 i64 快路径；其余不超过 u64 的正整数字面量进入 HIR，由 ty 决定动态降级。
                    if let Some(val) = int_val.as_i64() {
                        ExprKind::Literal(Literal::Int(i128::from(val)))
                    } else if let Some(val) = int_val.as_u64() {
                        ExprKind::Literal(Literal::Int(i128::from(val)))
                    } else {
                        match crate::integer_literal::decimal_integer(&int_val.to_string()) {
                            Ok(decimal) => ExprKind::Literal(Literal::BigInt(decimal)),
                            Err(error) => {
                                let label = match error {
                                    crate::integer_literal::IntegerLiteralError::Capacity => {
                                        "超过本实现4300有效十进制位的整数字面量容量"
                                    }
                                    crate::integer_literal::IntegerLiteralError::InvalidToken => {
                                        "无法正规化已解析的整数字面量"
                                    }
                                };
                                self.diagnostics.push(
                                    Diagnostic::error(
                                        Span::new(self.file, num.range),
                                        "整数字面量超出支持范围",
                                    )
                                    .with_code("E0100")
                                    .with_primary_label(label),
                                );
                                ExprKind::Missing
                            }
                        }
                    }
                }
                ast::Number::Float(f) => ExprKind::Literal(Literal::Float(*f)),
                ast::Number::Complex { real, imag } if real.is_finite() && imag.is_finite() => {
                    ExprKind::Literal(Literal::Complex {
                        real: *real,
                        imag: *imag,
                    })
                }
                _ => {
                    self.diagnostics.push(
                        Diagnostic::error(Span::new(self.file, num.range), "暂不支持该数值字面量")
                            .with_code("E0100")
                            .with_primary_label("暂不支持此类数值"),
                    );
                    ExprKind::Missing
                }
            },
            ast::Expr::BooleanLiteral(b) => ExprKind::Literal(Literal::Bool(b.value)),
            ast::Expr::EllipsisLiteral(_) => {
                ExprKind::Builtin(crate::hir::Builtin::Dynamic("Ellipsis"))
            }
            ast::Expr::NoneLiteral(_) => ExprKind::Literal(Literal::None),
            ast::Expr::StringLiteral(s) => ExprKind::Literal(
                ryupy_syntax::string_codepoints(&s.value, &self.global_scope.source_text)
                    .map_or_else(
                        || Literal::Str(s.value.to_str().into()),
                        |points| Literal::Unicode(points.into_boxed_slice()),
                    ),
            ),
            ast::Expr::Name(name_expr) => self.lower_name(name_expr),
            ast::Expr::BinOp(bin) => {
                if let Some(op) = map_bin_op(bin.op) {
                    let lhs = self.lower_expr(&bin.left);
                    let rhs = self.lower_expr(&bin.right);
                    ExprKind::Binary {
                        op,
                        lhs,
                        rhs,
                        inplace: false,
                    }
                } else {
                    self.diagnostics.push(
                        Diagnostic::error(Span::new(self.file, bin.range), "暂不支持该二元运算符")
                            .with_code("E0100")
                            .with_primary_label("暂不支持此运算"),
                    );
                    ExprKind::Missing
                }
            }
            ast::Expr::UnaryOp(u) => {
                if let Some(op) = map_unary_op(u.op) {
                    let operand = self.lower_expr(&u.operand);
                    ExprKind::Unary { op, operand }
                } else {
                    self.diagnostics.push(
                        Diagnostic::error(Span::new(self.file, u.range), "暂不支持该一元运算符")
                            .with_code("E0100")
                            .with_primary_label("暂不支持此一元操作"),
                    );
                    ExprKind::Missing
                }
            }
            ast::Expr::Compare(cmp) => self.lower_compare(cmp),
            ast::Expr::BoolOp(b) => self.lower_bool_op(b),
            ast::Expr::If(if_exp) => {
                let cond = self.lower_expr(&if_exp.test);
                let then_ = self.lower_expr(&if_exp.body);
                let else_ = self.lower_expr(&if_exp.orelse);
                ExprKind::IfExp { cond, then_, else_ }
            }
            ast::Expr::Call(call) => self.lower_call(call),
            ast::Expr::Attribute(attr) => {
                let base = self.lower_expr(&attr.value);
                let name = Name::from(attr.attr.as_str());
                ExprKind::Attribute { base, name }
            }
            ast::Expr::ListComp(_)
            | ast::Expr::DictComp(_)
            | ast::Expr::SetComp(_)
            | ast::Expr::Generator(_) => {
                match crate::comprehension_ast::Comprehension::from_expr(expr) {
                    Some(comp) => self.lower_comprehension(comp),
                    None => ExprKind::Missing,
                }
            }
            ast::Expr::List(list) => ExprKind::List(self.lower_elements(&list.elts)),
            ast::Expr::Tuple(tuple) => ExprKind::Tuple(self.lower_elements(&tuple.elts)),
            ast::Expr::Set(set) => ExprKind::Set(self.lower_elements(&set.elts)),
            ast::Expr::Dict(dict) => self.lower_dict(dict),
            ast::Expr::FString(fstring) => self.lower_fstring(fstring),
            ast::Expr::BytesLiteral(bytes) => {
                ExprKind::Bytes(bytes.value.bytes().collect::<Vec<u8>>().into_boxed_slice())
            }
            ast::Expr::Subscript(sub) => {
                let base = self.lower_expr(&sub.value);
                let index = self.lower_subscript_index(&sub.slice);
                ExprKind::Subscript { base, index }
            }
            ast::Expr::Slice(_) => return self.lower_subscript_index(expr),
            ast::Expr::Starred(starred) => {
                let inner = self.lower_expr(&starred.value);
                ExprKind::Starred(inner)
            }
            ast::Expr::Lambda(lambda) => self.lower_lambda(lambda),
            _ => {
                self.diagnostics.push(
                    Diagnostic::error(Span::new(self.file, range), "暂不支持该表达式")
                        .with_code("E0100")
                        .with_primary_label("Phase 1 暂不支持该语法"),
                );
                ExprKind::Missing
            }
        };

        let id = self.body.exprs.alloc(Expr { kind, range });
        crate::direct_globals::record(self.body, expr, id);
        id
    }

    /// 容器字面量的元素列表，保留 `*x` 星号标记。
    fn lower_elements(&mut self, elements: &[ast::Expr]) -> Vec<ExprId> {
        elements.iter().map(|e| self.lower_expr(e)).collect()
    }

    /// `{k: v}` 字典字面量。`**other` 需要运行时合并，留到后续竖切。
    fn lower_dict(&mut self, dict: &ast::ExprDict) -> ExprKind {
        // >17项的动态键交给MIR逐对插入的精确标量守卫；用户键仍明确运行时拒绝。
        // 不能按类型标注猜测键安全，也不删除未执行分支中的整个字典表达式。
        if dict.items.iter().any(|item| item.key.is_none()) {
            let mut items = Vec::new();
            for item in &dict.items {
                items.push(if let Some(key) = &item.key {
                    let key = self.lower_expr(key);
                    let value = self.lower_expr(&item.value);
                    crate::DictItem::Pair(key, value)
                } else {
                    crate::DictItem::Unpack(self.lower_expr(&item.value))
                });
            }
            return ExprKind::DictUnpack(items);
        }
        let mut pairs = Vec::new();
        for item in &dict.items {
            let Some(key) = &item.key else {
                // 已在上方按是否含解包分支；错误恢复仍继续，绝不panic。
                continue;
            };
            let key_id = self.lower_expr(key);
            let value_id = self.lower_expr(&item.value);
            pairs.push((key_id, value_id));
        }
        ExprKind::Dict(pairs)
    }

    /// 下标表达式：整数下标或切片。
    pub(crate) fn lower_subscript_index(&mut self, slice: &ast::Expr) -> ExprId {
        if let ast::Expr::Slice(slice_expr) = slice {
            let start = slice_expr.lower.as_deref().map(|e| self.lower_expr(e));
            let stop = slice_expr.upper.as_deref().map(|e| self.lower_expr(e));
            let step = slice_expr.step.as_deref().map(|e| self.lower_expr(e));
            return self.body.exprs.alloc(Expr {
                kind: ExprKind::Slice { start, stop, step },
                range: slice_expr.range,
            });
        }
        self.lower_expr(slice)
    }

    /// lambda 表达式（M3.0）：分析阶段已为它分配匿名函数，这里记录引用；
    /// 参数默认值在当前位置（外层作用域）求值——每次执行 lambda 表达式都
    /// 重新求值，与嵌套 def 一致。
    fn lower_lambda(&mut self, lambda: &ast::ExprLambda) -> ExprKind {
        let Some(&func_id) = self.nested_funcs.get(&lambda.range) else {
            self.diagnostics.push(
                Diagnostic::error(
                    Span::new(self.file, lambda.range),
                    "lambda 暂不支持出现在此位置",
                )
                .with_code("E0100")
                .with_primary_label("类体等位置的 lambda 尚未支持"),
            );
            return ExprKind::Missing;
        };
        if let Some(parameters) = &lambda.parameters {
            let mut aligned: Vec<Option<ExprId>> = Vec::new();
            for param_def in parameters.posonlyargs.iter().chain(&parameters.args) {
                aligned.push(
                    param_def
                        .default
                        .as_deref()
                        .map(|expr| self.lower_expr(expr)),
                );
            }
            if parameters.vararg.is_some() {
                aligned.push(None);
            }
            for param_def in &parameters.kwonlyargs {
                aligned.push(
                    param_def
                        .default
                        .as_deref()
                        .map(|expr| self.lower_expr(expr)),
                );
            }
            if parameters.kwarg.is_some() {
                aligned.push(None);
            }
            if aligned.iter().any(Option::is_some) {
                self.nested_defaults.insert(func_id, aligned);
            }
        }
        ExprKind::Lambda(func_id)
    }

    pub(crate) fn lower_name(&mut self, name_expr: &ast::ExprName) -> ExprKind {
        // 当前没有 Python -O，不能用宿主的 debug_assertions 或可变 globals 选择值。
        if name_expr.id.as_str() == "__debug__" && name_expr.ctx == ast::ExprContext::Load {
            return ExprKind::Literal(Literal::Bool(true));
        }
        let name = Name::from(name_expr.id.as_str());
        if let Some(kind) = self.lower_lexical_name(name_expr) {
            return kind;
        }
        if let Some(scope) = self.class_names
            && (scope.contains(&name) || scope.prepared_namespace)
        {
            if scope.definite(&name) && !scope.prepared_namespace {
                return ExprKind::ClassLocal(name);
            }
            let saved = self.class_names.take();
            // 未执行的回退不能提前诊断未实现内建；真正读取时复用模块缺绑定冷诊断。
            let kind = if crate::unresolved_globals::unsupported_builtin(name.as_str())
                && resolve_builtin(name.as_str()).is_none()
                && !self.module_vars.contains_key(&name)
                && !self.global_scope.names.contains_key(&name)
            {
                ExprKind::UnresolvedGlobal(name.clone())
            } else {
                self.lower_name(name_expr)
            };
            self.class_names = saved;
            let fallback = self.body.exprs.alloc(Expr {
                kind,
                range: name_expr.range,
            });
            return ExprKind::ClassLookup { name, fallback };
        }
        // `global` 声明的名字优先落到模块命名空间（即使同名的局部变量预扫描过）。
        if self.func_scope.is_global(&name)
            && let Some(&var) = self.module_vars.get(&name)
        {
            return ExprKind::ModuleVar(var);
        }
        // 外层 cell（M3.0 闭包）：`nonlocal` 声明的名字与捕获的自由变量。
        // cell 读取在运行时有未赋值检查，返回装箱值。
        if let Some(&idx) = self.func_scope.free.get(&name) {
            return ExprKind::Free(idx);
        }
        if self.global_scope.dynamic_names.contains(&name)
            && !self.func_scope.locals.contains_key(&name)
            && let Some(&var) = self.module_vars.get(&name)
        {
            return ExprKind::ModuleVar(var);
        }
        if self.global_scope.instance_globals && !self.func_scope.locals.contains_key(&name) {
            // 包括内建在内的所有源码名字，都服从当前实例的读写与回退。
            return self.module_vars.get(&name).map_or_else(
                || ExprKind::UnresolvedGlobal(name.clone()),
                |&var| ExprKind::ModuleVar(var),
            );
        }
        // LEGB 查找顺序：Local → 顶层函数/类 → 模块变量 → Builtin。
        if let Some(&loc_id) = self.func_scope.locals.get(&name) {
            ExprKind::Local(loc_id)
        } else if let Some(&res) = self.global_scope.names.get(&name) {
            match res {
                Resolution::Func(fn_id) => ExprKind::Func(fn_id),
                Resolution::Class(cls_id) => ExprKind::Class(cls_id),
                Resolution::Local(_) | Resolution::Builtin(_) => ExprKind::Missing,
            }
        } else if let Some(&var) = self.module_vars.get(&name) {
            // 模块级变量：函数体内读写同一份静态槽位（M2.7）。
            ExprKind::ModuleVar(var)
        } else if let Some(builtin) = resolve_builtin(name.as_str()) {
            ExprKind::Builtin(builtin)
        } else if crate::unresolved_globals::unsupported_builtin(name.as_str()) {
            #[cfg(feature = "native-forward")]
            if let Some(sites) = &self.global_scope.forward_sites {
                let off = name_expr.start().to_usize();
                if name.as_str() == "compile" && off == sites.compile {
                    return ExprKind::Builtin(crate::Builtin::Dynamic("@frozen-forward-compile"));
                }
                if name.as_str() == "exec" && off == sites.exec {
                    return ExprKind::Builtin(crate::Builtin::Dynamic("@frozen-forward-exec"));
                }
            }
            self.diagnostics.push(
                Diagnostic::error(
                    Span::new(self.file, name_expr.range),
                    format!("内建名称 `{name}` 尚未实现"),
                )
                .with_code("E0100")
                .with_primary_label("不把标准内建伪装成未知全局变量"),
            );
            ExprKind::Missing
        } else {
            ExprKind::UnresolvedGlobal(name)
        }
    }

    fn lower_bool_op(&mut self, b: &ast::ExprBoolOp) -> ExprKind {
        let op = map_bool_op(b.op);
        if b.values.is_empty() {
            return ExprKind::Missing;
        }
        if b.values.len() == 1 {
            let single = self.lower_expr(&b.values[0]);
            return self.body.exprs[single].kind.clone();
        }

        // 多元布尔左结合展开：a and b and c => (a and b) and c
        let mut cur = self.lower_expr(&b.values[0]);
        for val_expr in &b.values[1..] {
            let rhs = self.lower_expr(val_expr);
            cur = self.body.exprs.alloc(Expr {
                kind: ExprKind::BoolOp { op, lhs: cur, rhs },
                range: b.range(),
            });
        }
        self.body.exprs[cur].kind.clone()
    }

    /// 调用实参完整保留四种形态：位置、`*args`、关键字、`**kwargs`。
    ///
    /// 绑定（谁对应哪个参数、默认值、重复绑定报错）属于语义层，放在 ty / MIR 处理，
    /// HIR 只负责忠实记录源码里写出来的形态。
    fn lower_call(&mut self, call: &ast::ExprCall) -> ExprKind {
        if let Some(kind) = self.static_exec(call) {
            return kind;
        }
        let suspends = crate::generator_scan::call_suspends(call);
        if suspends && call.arguments.keywords.iter().any(|arg| arg.arg.is_none()) {
            self.diagnostics.push(
                Diagnostic::error(
                    Span::new(self.file, call.arguments.range),
                    "调用双星号实参暂未支持跨暂停的映射快照",
                )
                .with_code("E0100")
                .with_primary_label("先把 yield 的接收值赋给局部，再进行调用"),
            );
            return ExprKind::Missing;
        }
        use crate::hir::CallArg;

        #[cfg(feature = "native-forward")]
        if let Some(sites) = &self.global_scope.forward_sites
            && call.start().to_usize() == sites.merge
            && let ast::Expr::Attribute(op) = &*call.func
            && let ast::Expr::Attribute(dst) = &*op.value
            && let [ast::Expr::Attribute(src)] = &*call.arguments.args
        {
            let callee = self.body.exprs.alloc(Expr {
                kind: ExprKind::Builtin(crate::Builtin::Dynamic("@frozen-forward-update")),
                range: call.func.range(),
            });
            return ExprKind::Call {
                callee,
                args: vec![
                    CallArg::Positional(self.lower_expr(&dst.value)),
                    CallArg::Positional(self.lower_expr(&src.value)),
                ],
            };
        }
        let callee = self.lower_expr(&call.func);
        let mut args = Vec::new();
        #[cfg(feature = "native-forward")]
        if let Some(sites) = &self.global_scope.forward_sites
            && matches!(
                self.body.exprs[callee].kind,
                ExprKind::Builtin(crate::Builtin::Dynamic("@frozen-forward-compile"))
            )
        {
            let fields = sites
                .payload
                .iter()
                .map(|value| {
                    self.body.exprs.alloc(Expr {
                        kind: ExprKind::Literal(Literal::Str(value.as_str().into())),
                        range: call.range(),
                    })
                })
                .collect();
            args.push(CallArg::Positional(self.body.exprs.alloc(Expr {
                kind: ExprKind::Tuple(fields),
                range: call.range(),
            })));
        }
        for arg in &*call.arguments.args {
            match arg {
                ast::Expr::Starred(starred) => {
                    args.push(CallArg::Starred(self.lower_expr(&starred.value)));
                }
                _ => args.push(CallArg::Positional(self.lower_expr(arg))),
            }
        }
        for keyword in &call.arguments.keywords {
            match &keyword.arg {
                Some(name) => {
                    let value = self.lower_expr(&keyword.value);
                    args.push(CallArg::Keyword(Name::from(name.as_str()), value));
                }
                None => {
                    let value = self.lower_expr(&keyword.value);
                    args.push(CallArg::DoubleStarred(value));
                }
            }
        }
        if suspends
            && let ExprKind::Builtin(builtin) = self.body.exprs[callee].kind
            && !crate::generator_scan::prepared_builtin_supported(builtin, &args)
        {
            self.diagnostics.push(
                Diagnostic::error(
                    Span::new(self.file, call.arguments.range),
                    "该内建的多参数或关键字暂停调用尚未支持完整构造协议",
                )
                .with_code("E0100"),
            );
            return ExprKind::Missing;
        }
        if suspends {
            ExprKind::PreparedCall { callee, args }
        } else {
            ExprKind::Call { callee, args }
        }
    }
}

#[cfg(test)]
mod imaginary_literal_tests {
    use crate::{ExprKind, Literal, UnaryOp, lower_module};

    #[test]
    fn finite_imaginary_literal_keeps_binary64_parts_and_unary_sign() {
        let source = "complex = 7\ndef literal(complex):\n    return (1.25j, -0j)\n";
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("imaginary.py", source);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (hir, diagnostics) = lower_module(&parsed, &Default::default(), source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (_, function) = hir
            .functions
            .iter()
            .find(|(_, f)| f.name.as_str() == "literal")
            .unwrap();
        let expressions = &function.body.exprs;
        assert!(expressions.iter().any(|(_, expr)| matches!(
            expr.kind,
            ExprKind::Literal(Literal::Complex { real, imag })
                if real.to_bits() == 0.0f64.to_bits() && imag.to_bits() == 1.25f64.to_bits()
        )));
        assert!(expressions.iter().any(|(_, expr)| matches!(
            expr.kind,
            ExprKind::Unary { op: UnaryOp::Neg, operand }
                if matches!(
                    expressions[operand].kind,
                    ExprKind::Literal(Literal::Complex { real, imag })
                        if real.to_bits() == 0.0f64.to_bits() && imag.to_bits() == 0.0f64.to_bits()
                )
        )));
    }

    #[test]
    fn nonfinite_imaginary_literal_keeps_static_boundary() {
        let source = "value = 1e400j\n";
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("imaginary.py", source);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (_, diagnostics) = lower_module(&parsed, &Default::default(), source);
        assert!(
            diagnostics
                .iter()
                .any(|d| d.code == Some("E0100") && d.is_error())
        );
    }
}

#[cfg(test)]
mod unary_plus_tests {
    use crate::{ExprKind, UnaryOp, lower_module};

    #[test]
    fn unary_plus_keeps_each_source_operation_in_hir() {
        let source = "def positive(x):\n    return (+x, ++x, +True)\n";
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("positive.py", source);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (hir, diagnostics) = lower_module(&parsed, &Default::default(), source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let (_, function) = hir
            .functions
            .iter()
            .find(|(_, f)| f.name.as_str() == "positive")
            .unwrap();
        let expressions = &function.body.exprs;
        assert_eq!(
            expressions
                .iter()
                .filter(|(_, expr)| {
                    matches!(
                        expr.kind,
                        ExprKind::Unary {
                            op: UnaryOp::Pos,
                            ..
                        }
                    )
                })
                .count(),
            4
        );
        assert!(expressions.iter().any(|(_, expr)| matches!(
            expr.kind,
            ExprKind::Unary { op: UnaryOp::Pos, operand }
                if matches!(
                    expressions[operand].kind,
                    ExprKind::Unary { op: UnaryOp::Pos, .. }
                )
        )));
    }
}
