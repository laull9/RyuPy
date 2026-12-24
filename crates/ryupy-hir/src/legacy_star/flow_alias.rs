//! 只考虑真实普通模块的运行期导入槽与星号写回冲突；静态消费者保持原认证并在完结时核销。
//! 候选并非源值相等的证明，实际 source 导入/全键值核验/有序 setter 仍使用已有 flow ABI。
use super::{Leaves, edges};
use crate::{
    AssignTarget, Binding, ExprKind, LexicalBinding, Module, ModuleInfo, ModuleVarId, Name,
    SequenceItem, SequenceTarget, StmtKind, hir::FlowAliasSlot,
};
use ryupy_base::{Diagnostic, Span, TextRange};
use ryupy_syntax::{
    ParsedModule,
    ast::{
        self,
        visitor::{Visitor, walk_expr, walk_stmt},
    },
};
use std::collections::{BTreeMap, BTreeSet};

/// 仅筛选本图真实 flow 与普通 import 重名的目标。driver 才能签发物理文件角色。
pub fn has_flow_alias_conflicts(parsed: &ParsedModule, package: &str, leaves: &Leaves) -> bool {
    let plans: Vec<_> = edges(parsed, package)
        .filter_map(|(_, source)| leaves.get(&source))
        .filter(|p| p.flow && !p.facade && !p.explicit && !p.exception_flow && p.instance.is_none())
        .collect();
    if plans.is_empty() {
        return false;
    }
    crate::imports::collect_imports(&parsed.module.body, package)
        .iter()
        .any(|i| plans.iter().any(|p| p.names.contains(&i.bind)))
}

/// 只枚举原有 flow 真实冲突的直属相对叶子。物理 owner/leaf 及运行位置由 driver 另行验证。
#[derive(Debug, Clone)]
pub struct PackageFlowEdge {
    pub range: TextRange,
    pub raw: String,
    pub source: String,
    /// 1=flow，2=hidden，3=annotation；运行时必须消费相同的旧发布收据。
    pub mode: i64,
    pub keys: Vec<String>,
    pub aliases: Vec<String>,
}

pub fn package_flow_edges(
    parsed: &ParsedModule,
    package: &str,
    leaves: &Leaves,
) -> Vec<PackageFlowEdge> {
    let imports = crate::imports::collect_imports(&parsed.module.body, package);
    parsed
        .module
        .body
        .iter()
        .filter_map(|stmt| {
            let ast::Stmt::ImportFrom(from) = stmt else {
                return None;
            };
            if from.level != 1 || !matches!(&from.names[..], [a] if a.name.as_str()=="*") {
                return None;
            }
            let raw = from.module.as_ref()?.as_str();
            if raw.is_empty() || !raw.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') {
                return None;
            }
            let source = format!("{package}.{raw}");
            let plan = leaves.get(&source)?;
            if !plan.flow
                || plan.facade
                || plan.explicit
                || plan.exception_flow
                || plan.instance.is_some()
            {
                return None;
            }
            let aliases: Vec<_> = plan
                .names
                .iter()
                .filter(|n| imports.iter().any(|i| i.bind.as_str() == n.as_str()))
                .cloned()
                .collect();
            if aliases.is_empty() {
                return None;
            }
            Some(PackageFlowEdge {
                range: from.range,
                raw: raw.to_owned(),
                source,
                mode: if plan.annotation_flow {
                    3
                } else if plan.hidden_flow {
                    2
                } else {
                    1
                },
                keys: plan.names.clone(),
                aliases,
            })
        })
        .collect()
}

#[derive(Default)]
struct Names(BTreeSet<String>);
impl<'a> Visitor<'a> for Names {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if let ast::Expr::Name(n) = expr {
            self.0.insert(n.id.to_string());
        }
        walk_expr(self, expr);
    }
}

/// 保守保护可能影响类、decorator或注解布局的语义位置；默认参数仍是实际值读取。
#[derive(Default)]
struct StaticSites {
    names: Names,
    type_params: bool,
}
impl<'a> Visitor<'a> for StaticSites {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::ClassDef(class) => {
                self.type_params |= class.type_params.is_some();
                if let Some(args) = &class.arguments {
                    for base in &args.args {
                        self.names.visit_expr(base);
                    }
                    for keyword in &args.keywords {
                        self.names.visit_expr(&keyword.value);
                    }
                }
                for d in &class.decorator_list {
                    self.names.visit_expr(&d.expression);
                }
            }
            ast::Stmt::FunctionDef(f) => {
                self.type_params |= f.type_params.is_some();
                for d in &f.decorator_list {
                    self.names.visit_expr(&d.expression);
                }
                for p in f.parameters.iter() {
                    if let Some(annotation) = p.annotation() {
                        self.names.visit_expr(annotation);
                    }
                }
                if let Some(result) = &f.returns {
                    self.names.visit_expr(result);
                }
            }
            ast::Stmt::AnnAssign(a) => self.names.visit_expr(&a.annotation),
            _ => {}
        }
        walk_stmt(self, stmt);
    }
}

pub(super) fn has_static_use(parsed: &ParsedModule, names: &[String]) -> bool {
    let mut sites = StaticSites::default();
    sites.visit_body(&parsed.module.body);
    sites.type_params || names.iter().any(|n| sites.names.0.contains(n))
}

// 采集真实直属导入的准确HIR位置（Import按alias，From按整条语句）。
fn direct_ranges(body: &[ast::Stmt], name: &str) -> Vec<TextRange> {
    let mut out = vec![];
    for stmt in body {
        match stmt {
            ast::Stmt::Import(import) => {
                for a in &import.names {
                    let bind = a
                        .asname
                        .as_ref()
                        .map(|n| n.as_str())
                        .unwrap_or_else(|| a.name.as_str().split('.').next().unwrap_or(""));
                    if bind == name {
                        out.push(a.range);
                    }
                }
            }
            ast::Stmt::ImportFrom(from)
                if from.names.iter().any(|a| {
                    a.name.as_str() != "*" && a.asname.as_ref().unwrap_or(&a.name).as_str() == name
                }) =>
            {
                out.push(from.range);
            }
            _ => {}
        }
    }
    out
}

pub(super) fn qualify(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    leaves: &Leaves,
    star_range: TextRange,
    conflicts: &BTreeSet<&str>,
) -> Option<BTreeMap<String, FlowAliasSlot>> {
    let body = &parsed.module.body;
    // 同一冲突槽不允许另一种导出协议共用；尤其不能让旧静态重名特例
    // 撤销为当前动态 flow 保留的静态证据。
    if edges(parsed, &info.package).any(|(_, source)| {
        leaves.get(&source).is_some_and(|p| {
            (!p.flow || p.explicit || p.facade || p.exception_flow || p.instance.is_some())
                && p.names.iter().any(|name| conflicts.contains(name.as_str()))
        })
    }) {
        return None;
    }
    let imports = crate::imports::collect_imports(body, &info.package);
    let (written, attrs) = crate::exception_imports::binding_writes(body);
    let assigned = crate::scope::collect_assigned_names(body);
    let mut static_sites = StaticSites::default();
    static_sites.visit_body(body);
    if static_sites.type_params {
        return None;
    }
    let mut result = BTreeMap::new();
    for &name in conflicts {
        // 所有冲突必须有唯一普通直属导入，不以来源对象当前相同或静态模块名推测身份。
        let ranges = direct_ranges(body, name);
        let [range] = ranges.as_slice() else {
            return None;
        };
        let key = Name::from(name);
        if imports.iter().filter(|r| r.bind == name).count() != 1
            || static_sites.names.0.contains(name)
            || written.contains(&key)
            || attrs.contains_key(&key)
            || assigned.iter().any(|(n, _)| n == &key)
        {
            return None;
        }
        result.insert(
            name.to_owned(),
            FlowAliasSlot {
                import_range: *range,
                star_ranges: vec![star_range],
            },
        );
    }
    Some(result)
}

// 从真正的HIR绑定身份核销此槽的全部写入；普通局部/自由变量、类命名空间或属性写入
// 不因同名而被误当模块槽。模块条件def、未选分支、嵌套global等同样是潜在真实写入。
fn sequence_writes(items: &[SequenceItem], slot: ModuleVarId) -> bool {
    items.iter().any(|item| {
        let target = match item {
            SequenceItem::One(target) | SequenceItem::Rest(target) => target,
        };
        match target {
            SequenceTarget::Sequence(children) => sequence_writes(children, slot),
            SequenceTarget::Binding(bind) => *bind == Binding::ModuleVar(slot),
            SequenceTarget::Attribute { .. } | SequenceTarget::Subscript { .. } => false,
        }
    })
}

fn target_writes(target: &AssignTarget, slot: ModuleVarId) -> bool {
    match target {
        AssignTarget::ModuleVar(var) => *var == slot,
        AssignTarget::Sequence(items) => sequence_writes(items, slot),
        AssignTarget::Local(_)
        | AssignTarget::Free(_)
        | AssignTarget::Attribute { .. }
        | AssignTarget::Subscript { .. } => false,
    }
}

fn writes_are_exact(module: &Module, slot: ModuleVarId, proof: &FlowAliasSlot) -> bool {
    let name = &module.vars[slot].name;
    // 真实静态公开定义亦不能借另一套发布路径占用此名字。词法类须核实际外层绑定，
    // 不拒局部/类namespace内同名定义。
    if module.top_functions.iter().any(|&f| &module.functions[f].name == name)
        || module.classes.iter().any(|(_, c)| {
            c.decorated_binding == Some(slot)
                || c.lexical.as_ref().is_some_and(|definition| {
                    matches!(&definition.target, Some(LexicalBinding::Outer(Binding::ModuleVar(v))) if *v == slot)
                })
        })
        || module.top_classes.iter().any(|&c| &module.classes[c].name == name)
    {
        return false;
    }
    let expected: rustc_hash::FxHashSet<_> = proof.star_ranges.iter().copied().collect();
    if expected.len() != proof.star_ranges.len() {
        return false;
    }
    let mut imports = 0usize;
    let mut stars = rustc_hash::FxHashSet::default();
    for (function, f) in module.functions.iter() {
        let body = &f.body;
        if body.exprs.iter().any(
            |(_, expr)| matches!(expr.kind, ExprKind::NamedModule { slot: v, .. } if v == slot),
        ) || body
            .handlers
            .iter()
            .any(|(_, handler)| handler.name == Some(Binding::ModuleVar(slot)))
        {
            return false;
        }
        // 全部实际arena位置，包括控制流中未进入的分支；被允许的导入必须处于唯一真实根。
        for (id, stmt) in body.stmts.iter() {
            let root = || {
                function == module.main && body.root.iter().filter(|&&root| root == id).count() == 1
            };
            match &stmt.kind {
                StmtKind::Import { bind, .. } if *bind == Binding::ModuleVar(slot) => {
                    if !root() || stmt.range != proof.import_range {
                        return false;
                    }
                    imports += 1;
                }
                StmtKind::ImportFrom {
                    star_explicit,
                    names,
                    ..
                } => {
                    let mut writes = names
                        .iter()
                        .filter(|(_, bind)| *bind == Binding::ModuleVar(slot));
                    if let Some((key, _)) = writes.next() {
                        if !root() || writes.next().is_some() {
                            return false;
                        }
                        match star_explicit {
                            None if stmt.range == proof.import_range => imports += 1,
                            Some(false)
                                if key == name.as_str()
                                    && expected.contains(&stmt.range)
                                    && stars.insert(stmt.range) => {}
                            _ => return false,
                        }
                    }
                }
                StmtKind::Assign { target, .. }
                | StmtKind::NestedDef { target, .. }
                | StmtKind::DecoratedDef { target, .. }
                    if target_writes(target, slot) =>
                {
                    return false;
                }
                StmtKind::ForEach { var, .. } | StmtKind::ForRange { var, .. }
                    if *var == Binding::ModuleVar(slot) =>
                {
                    return false;
                }
                StmtKind::Delete(targets)
                    if targets.iter().any(
                        |&t| matches!(body.exprs[t].kind, ExprKind::ModuleVar(v) if v == slot),
                    ) =>
                {
                    return false;
                }
                // 定义公开槽和handler/海象已按真实身份在上方核对；其余节点不写模块绑定。
                // 控制流的子语句在同一arena循环核对，而不是按是否会进入猜测。
                StmtKind::Import { .. }
                | StmtKind::Assign { .. }
                | StmtKind::NestedDef { .. }
                | StmtKind::DecoratedDef { .. }
                | StmtKind::ForEach { .. }
                | StmtKind::ForRange { .. }
                | StmtKind::Delete(_)
                | StmtKind::FunctionDefaults(_)
                | StmtKind::ClassDef(_)
                | StmtKind::Try { .. }
                | StmtKind::Expr(_)
                | StmtKind::Return(_)
                | StmtKind::Yield(_)
                | StmtKind::If { .. }
                | StmtKind::While { .. }
                | StmtKind::Break
                | StmtKind::Continue
                | StmtKind::Pass
                | StmtKind::SetupAnnotations
                | StmtKind::Raise { .. } => {}
            }
        }
    }
    imports == 1 && stars == expected
}

/// HIR 完结时核对实际普通import与每条真实星号语句共享目标槽，且没有额外写或静态消费。
pub(crate) fn validate_slots(module: &Module, errors: &mut Vec<Diagnostic>) {
    for (name, proof) in &module.flow_alias_slots {
        let mut matching = module.vars.iter().filter(|(_, v)| v.name.as_str() == name);
        let slot = matching
            .next()
            .filter(|(_, v)| v.is_global && v.annotation.is_none());
        let valid = matching.next().is_none()
            && slot.is_some_and(|(id, _)| writes_are_exact(module, id, proof));
        if !valid || module.protected_exports.contains(name) {
            let range = proof
                .star_ranges
                .first()
                .copied()
                .unwrap_or(proof.import_range);
            errors.push(
                Diagnostic::error(
                    Span::new(module.file, range),
                    format!("普通流星号不能覆盖含额外写入、未验证或实际静态消费的导入槽 `{name}`"),
                )
                .with_code("E0100"),
            );
        }
    }
}
