//! 模块级变量与 `import` 语句的 HIR 降级（M2.7）。
//!
//! 两件事放在这里：
//! 1. **收集模块级变量**：顶层赋值、`global` 声明、导入绑定与 `__name__` 等特殊名字；
//! 2. **降级导入语句**：`import a.b` / `from .x import y` 展开成带绝对模块名的
//!    [`StmtKind::Import`] / [`StmtKind::ImportFrom`]；导入语句本身见 imports_lower。
//!
//! 相对导入的绝对化只依赖 driver 给的 `__package__`，不读文件。

use la_arena::Arena;
use rustc_hash::FxHashMap;
use ryupy_base::Ranged;
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast;

use crate::hir::{
    AssignTarget, Binding, Expr, ExprKind, Literal, ModuleInfo, ModuleVar, ModuleVarId, Name, Stmt,
    StmtKind, TypeRef,
};
use crate::imports;
use crate::lower::StmtLowerCtx;
use crate::scope::collect_assigned_names;

/// 收集模块级变量；同名只登记一次，`global` 声明的名字标记为动态。
pub(crate) fn collect_module_vars(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    deleted_names: &rustc_hash::FxHashSet<Name>,
    ordinary_module_annotations: bool,
) -> (Arena<ModuleVar>, FxHashMap<Name, ModuleVarId>) {
    // ── 模块级变量（M2.7）────────────────────────────────────────────
    //
    // 顶层赋值、`global` 声明的名字、导入绑定以及 `__name__` / `__package__` /
    // `__file__` 都占一个模块槽位。先统一收集，后续名字解析只需要一张表。
    let mut vars: Arena<ModuleVar> = Arena::default();
    let mut module_var_ids: FxHashMap<Name, ModuleVarId> = FxHashMap::default();
    let mut ensure_var =
        |name: &Name, range: ryupy_base::TextRange, annotation: Option<TypeRef>| {
            *module_var_ids.entry(name.clone()).or_insert_with(|| {
                vars.alloc(ModuleVar {
                    name: name.clone(),
                    range,
                    annotation,
                    is_global: false,
                    may_delete: deleted_names.contains(name),
                    star_builtin_fallback: false,
                })
            })
        };
    // 特殊名字：值在模块入口开头写入（见下面的 main 前言）。
    for special in ["__name__", "__package__", "__file__"] {
        ensure_var(
            &Name::from(special),
            parsed.module.range,
            Some(TypeRef::Str),
        );
    }
    if info.resolve_file_at_runtime {
        for name in ["__spec__", "__loader__", "__cached__", "__path__"] {
            ensure_var(&Name::from(name), parsed.module.range, None);
        }
    }
    if (crate::future_imports::annotations(&parsed.module.body)
        || info.instance_capabilities.provider_namespace
        || ordinary_module_annotations)
        && crate::annotation_stmts::has_module_annotations(&parsed.module.body)
    {
        ensure_var(
            &Name::from("__annotations__"),
            parsed.module.range,
            ordinary_module_annotations.then_some(TypeRef::Runtime),
        );
    }
    // 只有源码首字符串会在每次执行时写 __doc__；没有 docstring 时不重置旧值。
    if info.instance_globals
        && let Some(value) = parsed.module.body.first().and_then(source_docstring)
    {
        ensure_var(&Name::from("__doc__"), value.range(), None);
    }
    // 顶层赋值（含 for 目标、except as 等）。
    for (name, range) in collect_assigned_names(&parsed.module.body) {
        ensure_var(&name, range, None);
    }
    // 装饰定义的公开结果可以是任意值，独立于原FuncId/ClassId占动态模块槽。
    let mut decorated_names = Vec::new();
    let dataclass_markers = crate::decorators::dataclass_markers(&parsed.module.body);
    for stmt in crate::module_definitions::definitions(&parsed.module.body) {
        let name = match stmt {
            ast::Stmt::FunctionDef(def) if !def.decorator_list.is_empty() => Some(&def.name),
            ast::Stmt::ClassDef(class)
                if crate::decorators::has_runtime_class_decorators(class, &dataclass_markers) =>
            {
                Some(&class.name)
            }
            _ => None,
        };
        if let Some(name) = name {
            let name = Name::from(name.as_str());
            ensure_var(&name, stmt.range(), None);
            decorated_names.push(name);
        }
    }
    // 模块语句块里的 def 绑定到模块；直接顶层 def 继续使用已有函数槽位。
    for stmt in &parsed.module.body {
        if !matches!(stmt, ast::Stmt::FunctionDef(_) | ast::Stmt::ClassDef(_)) {
            for name in crate::closures_find::collect_def_names(std::slice::from_ref(stmt)) {
                ensure_var(&name, parsed.module.range, None);
            }
        }
    }
    // global 可以出现在任意深度的嵌套函数。这里遍历全部函数体，统一登记模块槽位。
    use ryupy_syntax::ast::visitor::{Visitor, walk_stmt};
    #[derive(Default)]
    struct Globals(Vec<Name>);
    impl<'a> Visitor<'a> for Globals {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            if let ast::Stmt::Global(global) = stmt {
                self.0
                    .extend(global.names.iter().map(|n| Name::from(n.as_str())));
            } else {
                walk_stmt(self, stmt);
            }
        }
    }
    let mut collector = Globals::default();
    for stmt in &parsed.module.body {
        collector.visit_stmt(stmt);
    }
    let global_names = collector.0;
    for name in &global_names {
        ensure_var(name, parsed.module.range, None);
    }
    // 模块级导入绑定的名字。
    for request in imports::collect_imports(&parsed.module.body, &info.package) {
        let name = Name::from(request.bind.as_str());
        ensure_var(&name, parsed.module.range, None);
    }
    // 标记 `global` 声明的变量：它们的读写走动态路径。
    for name in global_names.into_iter().chain(decorated_names) {
        if let Some(&var) = module_var_ids.get(&name) {
            vars[var].is_global = true;
        }
    }

    if crate::future_imports::annotations(&parsed.module.body)
        && let Some(&var) = module_var_ids.get(&Name::from("__annotations__"))
    {
        // 注解字典可被用户替换为自定义mapping，不能固定为静态dict布局。
        vars[var].is_global = true;
    }
    // 元数据允许任意类型重绑定；包括普通非包的未绑定__path__哨兵。
    if info.resolve_file_at_runtime {
        for name in ["__spec__", "__loader__", "__cached__", "__path__"] {
            vars[module_var_ids[&Name::from(name)]].is_global = true;
        }
    }
    (vars, module_var_ids)
}

/// 普通静态模块也需要真实的初始文档槽；外部属性和裸名字使用同一可重绑值。
/// 仅由 lower 的普通、无星号隔离条件选入，不为实例或其它执行权新增槽。
pub(crate) fn reserve_ordinary_docstring(
    parsed: &ParsedModule,
    vars: &mut Arena<ModuleVar>,
    module_var_ids: &mut FxHashMap<Name, ModuleVarId>,
) {
    let name = Name::from("__doc__");
    let range = parsed
        .module
        .body
        .first()
        .and_then(source_docstring)
        .map_or(parsed.module.range, |value| value.range());
    let var = *module_var_ids.entry(name.clone()).or_insert_with(|| {
        vars.alloc(ModuleVar {
            name,
            range,
            annotation: Some(TypeRef::Runtime),
            is_global: true,
            may_delete: false,
            star_builtin_fallback: false,
        })
    });
    // 已有显式赋值或导入不能让槽静态化，外部也可把文档重绑成任意对象。
    vars[var].is_global = true;
}

/// 与函数 docstring 一样，只认 AST 首条普通字符串（包括括号与相邻字面量）。
fn source_docstring(statement: &ast::Stmt) -> Option<&ast::Expr> {
    let ast::Stmt::Expr(statement) = statement else {
        return None;
    };
    matches!(statement.value.as_ref(), ast::Expr::StringLiteral(_))
        .then_some(statement.value.as_ref())
}

impl StmtLowerCtx<'_> {
    /// 普通模块每次执行先绑定 None，包括失败后的重新初始化。
    pub(crate) fn emit_ordinary_docstring_default(&mut self, range: ryupy_base::TextRange) {
        let var = self.module_vars[&Name::from("__doc__")];
        let value = self.body.exprs.alloc(Expr {
            kind: ExprKind::Literal(Literal::None),
            range,
        });
        let id = self.body.stmts.alloc(Stmt {
            kind: StmtKind::Assign {
                target: AssignTarget::ModuleVar(var),
                value,
            },
            range,
            line: 1,
        });
        self.body.root.push(id);
    }

    /// 调用方只在模块首语句调用；这是源码赋值而非模块元数据初始化前言。
    pub(crate) fn lower_module_docstring(
        &mut self,
        statement: &ast::Stmt,
        ordinary_docstring: bool,
    ) -> bool {
        if !self.global_scope.instance_globals && !ordinary_docstring {
            return false;
        }
        let Some(value) = source_docstring(statement) else {
            return false;
        };
        let Some(&var) = self.module_vars.get(&Name::from("__doc__")) else {
            return false;
        };
        let value = self.lower_expr(value);
        let id = self.body.stmts.alloc(Stmt {
            kind: StmtKind::Assign {
                target: AssignTarget::ModuleVar(var),
                value,
            },
            range: statement.range(),
            line: self.line_of(statement.range().start().to_usize()),
        });
        self.body.root.push(id);
        true
    }

    /// 写入模块身份；实际构建还复制本次导入的四个动态元数据初值。
    pub(crate) fn emit_special_module_vars(
        &mut self,
        info: &ModuleInfo,
        range: ryupy_base::TextRange,
        script_package: bool,
    ) {
        if info.instance_globals {
            return;
        }
        let specials = [
            ("__name__", info.name.as_str()),
            ("__package__", info.package.as_str()),
            ("__file__", info.file.as_str()),
        ];
        for (name, value) in specials {
            let name = Name::from(name);
            let Some(&var) = self.module_vars.get(&name) else {
                continue;
            };
            let value = self.body.exprs.alloc(Expr {
                kind: if script_package && name.as_str() == "__package__" {
                    ExprKind::Literal(Literal::None)
                } else if name.as_str() == "__file__" && info.resolve_file_at_runtime {
                    ExprKind::ModuleFile(Name::from(info.name.as_str()))
                } else {
                    ExprKind::Literal(Literal::Str(value.into()))
                },
                range,
            });
            let id = self.body.stmts.alloc(Stmt {
                kind: StmtKind::Assign {
                    target: AssignTarget::ModuleVar(var),
                    value,
                },
                range,
                line: 1,
            });
            self.body.root.push(id);
        }
        if info.resolve_file_at_runtime {
            // 初值从已发布的本次模块读取；后续裸名字与外部属性共享真实槽。
            for name in ["__spec__", "__loader__", "__cached__", "__path__"] {
                let name = Name::from(name);
                let var = self.module_vars[&name];
                let value = self.body.exprs.alloc(Expr {
                    kind: ExprKind::ModuleMetadata(Name::from(info.name.as_str()), name),
                    range,
                });
                let stmt = self.body.stmts.alloc(Stmt {
                    kind: StmtKind::Assign {
                        target: AssignTarget::ModuleVar(var),
                        value,
                    },
                    range,
                    line: 1,
                });
                self.body.root.push(stmt);
            }
        }
    }

    /// 名字在当前位置绑定到哪里：`global` 声明与模块顶层都是模块变量；
    /// `nonlocal` 声明 / 捕获的外层 cell 是 Free（M3.0）。
    pub(crate) fn resolve_binding(&self, name: &Name) -> Option<Binding> {
        if !self.func_scope.is_global(name) {
            if let Some(&idx) = self.func_scope.free.get(name) {
                return Some(Binding::Free(idx));
            }
            if let Some(&local) = self.func_scope.locals.get(name) {
                return Some(Binding::Local(local));
            }
        }
        self.module_vars.get(name).copied().map(Binding::ModuleVar)
    }
}

#[cfg(test)]
mod ordinary_docstring_tests {
    use super::*;

    fn info() -> ModuleInfo {
        ModuleInfo {
            name: "sample".into(),
            file: "sample.py".into(),
            ..Default::default()
        }
    }

    fn lower(source: &str, info: &ModuleInfo) -> (crate::Module, Vec<ryupy_base::Diagnostic>) {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("sample.py", source);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        crate::lower_module(&parsed, info, source)
    }

    fn doc_slot(module: &crate::Module) -> Option<ModuleVarId> {
        module
            .vars
            .iter()
            .find_map(|(id, var)| (var.name.as_str() == "__doc__").then_some(id))
    }

    fn writes(module: &crate::Module) -> Vec<(&ExprKind, u32)> {
        let Some(doc) = doc_slot(module) else {
            return Vec::new();
        };
        let body = &module.functions[module.main].body;
        body.root
            .iter()
            .filter_map(|id| {
                let stmt = &body.stmts[*id];
                match &stmt.kind {
                    StmtKind::Assign {
                        target: AssignTarget::ModuleVar(var),
                        value,
                    } if *var == doc => Some((&body.exprs[*value].kind, stmt.line)),
                    _ => None,
                }
            })
            .collect()
    }

    #[test]
    fn ordinary_docstring_default_and_first_source_literal() {
        let source = "# leading comment\n(\"α\\n\" \"β\")\nx = 1\n\"later\"\n";
        let (module, diagnostics) = lower(source, &info());
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let slot = doc_slot(&module).expect("ordinary doc slot");
        assert!(module.vars[slot].is_global);
        let assigned = writes(&module);
        assert_eq!(assigned.len(), 2);
        assert!(matches!(assigned[0].0, ExprKind::Literal(Literal::None)));
        assert!(
            matches!(assigned[1].0, ExprKind::Literal(Literal::Str(s)) if s.as_ref() == "α\nβ")
        );
        assert_eq!(assigned[1].1, 2);
    }

    #[test]
    fn ordinary_absence_does_not_promote_non_doc_expressions() {
        for source in [
            "x = 1\n\"late\"\n",
            "b\"bytes\"\n",
            "f\"f-string {1}\"\n",
            "",
        ] {
            let (module, diagnostics) = lower(source, &info());
            assert!(diagnostics.is_empty(), "{diagnostics:?}");
            let slot = doc_slot(&module).expect("ordinary None slot");
            assert!(module.vars[slot].is_global);
            let assigned = writes(&module);
            assert_eq!(assigned.len(), 1);
            assert!(matches!(assigned[0].0, ExprKind::Literal(Literal::None)));
        }
    }

    #[test]
    fn existing_explicit_binding_and_bare_function_share_doc_slot() {
        let source = concat!(
            "\"source\"\n",
            "def read():\n    return __doc__\n",
            "def change(value):\n    global __doc__\n    __doc__ = value\n",
            "__doc__ = 17\n",
        );
        let (module, diagnostics) = lower(source, &info());
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let slot = doc_slot(&module).expect("shared doc slot");
        assert!(module.vars[slot].is_global);
        let assigned = writes(&module);
        assert_eq!(assigned.len(), 3);
        assert!(matches!(assigned[0].0, ExprKind::Literal(Literal::None)));
        assert!(
            matches!(assigned[1].0, ExprKind::Literal(Literal::Str(s)) if s.as_ref() == "source")
        );
        assert!(matches!(assigned[2].0, ExprKind::Literal(Literal::Int(17))));
        let read = module
            .functions
            .iter()
            .find_map(|(_, f)| (f.name.as_str() == "read").then_some(f))
            .expect("read function");
        assert!(
            read.body
                .exprs
                .iter()
                .any(|(_, expr)| matches!(&expr.kind, ExprKind::ModuleVar(var) if *var == slot))
        );
        let change = module
            .functions
            .iter()
            .find_map(|(_, f)| (f.name.as_str() == "change").then_some(f))
            .expect("change function");
        assert!(change.body.stmts.iter().any(|(_, stmt)| matches!(
            &stmt.kind,
            StmtKind::Assign {
                target: AssignTarget::ModuleVar(var),
                ..
            } if *var == slot
        )));
    }

    #[test]
    fn instance_source_doc_keeps_existing_assignment_without_default() {
        let mut instance = info();
        instance.instance_globals = true;
        let (module, diagnostics) = lower("\"instance\"\n", &instance);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let assigned = writes(&module);
        assert_eq!(assigned.len(), 1);
        assert!(
            matches!(assigned[0].0, ExprKind::Literal(Literal::Str(s)) if s.as_ref() == "instance")
        );
    }

    #[test]
    fn nonordinary_profiles_and_definition_collisions_keep_old_path() {
        for excluded in [
            ModuleInfo {
                foreign_class_construction: true,
                ..info()
            },
            ModuleInfo {
                stock_thin_functions: true,
                ..info()
            },
            ModuleInfo {
                introspection_profile: true,
                ..info()
            },
        ] {
            let (module, _) = lower("\"doc\"\n", &excluded);
            assert!(writes(&module).is_empty());
        }
        for source in [
            "\"doc\"\ndef __doc__():\n    return 1\n",
            "\"doc\"\nclass __doc__:\n    pass\n",
        ] {
            let (module, _) = lower(source, &info());
            assert!(writes(&module).is_empty());
        }
    }

    #[test]
    fn named_doc_import_reuses_existing_slot() {
        let package = ModuleInfo {
            name: "p".into(),
            package: "p".into(),
            ..info()
        };
        let (module, diagnostics) = lower("\"pkg\"\nfrom .child import __doc__\n", &package);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let slot = doc_slot(&module).expect("package doc slot");
        assert!(module.vars[slot].is_global);
        assert_eq!(writes(&module).len(), 2);
        let body = &module.functions[module.main].body;
        assert!(body.root.iter().any(|id| matches!(
            &body.stmts[*id].kind,
            StmtKind::ImportFrom { module, names, .. } if module == "p.child"
                && names.iter().any(|(name, binding)| name == "__doc__"
                    && matches!(binding, Binding::ModuleVar(var) if *var == slot))
        )));
    }

    #[test]
    fn ordinary_docstring_deletion_retains_explicit_rejection() {
        let (module, diagnostics) = lower("\"doc\"\ndel __doc__\n", &info());
        assert!(diagnostics.iter().any(|d| d.code == Some("E0100")));
        assert!(writes(&module).is_empty());
    }
}
