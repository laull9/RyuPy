//! 只考虑真实普通模块的运行期导入槽与星号写回冲突；静态消费者保持原认证并在完结时核销。
//! 候选并非源值相等的证明，实际 source 导入/全键值核验/有序 setter 仍使用已有 flow ABI。
use super::{Leaves, edges};
use crate::{Binding, Module, ModuleInfo, Name, StmtKind, hir::FlowAliasSlot};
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
        .filter(|p| p.flow && !p.facade && !p.explicit && p.instance.is_none())
        .collect();
    if plans.is_empty() {
        return false;
    }
    crate::imports::collect_imports(&parsed.module.body, package)
        .iter()
        .any(|i| plans.iter().any(|p| p.names.contains(&i.bind)))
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
            ast::Stmt::ImportFrom(from) => {
                if from.names.iter().any(|a| {
                    a.name.as_str() != "*" && a.asname.as_ref().unwrap_or(&a.name).as_str() == name
                }) {
                    out.push(from.range);
                }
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
            (!p.flow || p.explicit || p.facade || p.instance.is_some())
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

/// HIR 完结时核对实际普通import与每条真实星号语句共享目标槽，且没有消耗既有静态导入身份。
pub(crate) fn validate_slots(module: &Module, errors: &mut Vec<Diagnostic>) {
    let body = &module.functions[module.main].body;
    for (name, proof) in &module.flow_alias_slots {
        let mut matching = module.vars.iter().filter(|(_, v)| v.name.as_str() == name);
        let slot = matching
            .next()
            .filter(|(_, v)| v.is_global && v.annotation.is_none());
        let valid = matching.next().is_none()
            && slot.is_some_and(|(id, _)| {
                let imports = body.root.iter().map(|&i| &body.stmts[i]).filter(|s| {
                    s.range == proof.import_range && match &s.kind {
                        StmtKind::Import { bind: Binding::ModuleVar(v), .. } => *v == id,
                        StmtKind::ImportFrom { star_explicit: None, names, .. } => names.iter()
                            .any(|(_, b)| matches!(b, Binding::ModuleVar(v) if *v == id)),
                        _ => false,
                    }
                }).count();
                imports == 1 && proof.star_ranges.iter().all(|range| {
                    body.root.iter().map(|&i| &body.stmts[i]).filter(|s| {
                        &s.range == range && matches!(&s.kind,
                            StmtKind::ImportFrom { star_explicit: Some(false), names, .. }
                            if names.iter().any(|(key, b)| key == name && matches!(b, Binding::ModuleVar(v) if *v == id)))
                    }).count() == 1
                })
            });
        if !valid || module.protected_exports.contains(name) {
            let range = proof
                .star_ranges
                .first()
                .copied()
                .unwrap_or(proof.import_range);
            errors.push(
                Diagnostic::error(
                    Span::new(module.file, range),
                    format!("普通流星号不能覆盖未验证或实际静态消费的导入槽 `{name}`"),
                )
                .with_code("E0100"),
            );
        }
    }
}
