//! 仅独占、单硬源的数值/列表静态注册根实验；拒未知，非通用Python可达性分析或沙箱。
use crate::{
    Session,
    modules::{self, SourceKind, SourceModule},
};
use anyhow::{Result, ensure};
use ryupy_mir::{ClosedNativeRegistrationPlan, ClosedNativeRoots};
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_expr, walk_stmt},
};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

pub(crate) struct Proof(ClosedNativeRoots);
impl Proof {
    pub(crate) fn finish(
        self,
        linked: &ryupy_mir::LinkedProgram,
        resources_absent: bool,
    ) -> Result<ClosedNativeRegistrationPlan> {
        ensure!(resources_absent, "静态原生注册根：实际资源计划不为空");
        ClosedNativeRegistrationPlan::check_linked_source(self.0, linked)
            .map_err(anyhow::Error::msg)
    }
}

pub(crate) fn freeze(
    sess: &Session,
    sources: &[SourceModule],
    entry: usize,
    roots: &[PathBuf],
    search_paths: &[PathBuf],
    aot: bool,
    resource_request: Option<&Path>,
) -> Result<Option<Proof>> {
    if !sess.experimental_closed_native_registration {
        return Ok(None);
    }
    #[cfg(feature = "native-forward")]
    ensure!(
        sess.frozen_forward_bank.is_none(),
        "静态原生注册根：不接受forward实验"
    );
    #[cfg(feature = "native-text-abi")]
    ensure!(
        !sess.experimental_native_text_abi,
        "静态原生注册根：不接受外部ABI实验"
    );
    ensure!(
        aot && !sess.legacy_onefile_layout
            && !sess.detached_onefile
            && resource_request.is_none()
            && search_paths.is_empty()
            && roots.len() == 1
            && sess.include_modules.is_empty()
            && !sess.fixed_binding_build
            && sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
            && !sess.cpython_entry
            && sess.cpython_modules.is_empty()
            && sess.cpython_dynamic_modules.is_empty()
            && sess.cpython_native_components.is_none()
            && sess.bundle_data.is_none()
            && sess.native_locales.is_none()
            && sess.distribution_metadata.is_none()
            && !sess.require_cil_import_plan
            && !sess.omit_compiled_sources
            && !sess.trace_product_v1
            && sess.instance_modules.is_empty()
            && !sess.instance_direct_globals
            && !sess.experimental_package_globals
            && !sess.native_aot_package
            && !sess.experimental_stock_module_namespaces
            && !sess.experimental_stock_thin_functions
            && !sess.experimental_instance_star_overlap
            && sess.experimental_instance_star_source.is_none()
            && sess.experimental_instance_star_plan.is_none()
            && !sess.experimental_direct_accumulator
            && !sess.experimental_records_increment
            && !sess.experimental_foreach_accumulator
            && !sess.experimental_leaf_inline
            && !sess.diagnostic_scalar_slp
            && !sess.experimental_packed_slp,
        "静态原生注册根：仅支持无provider/绑定/资源/并行实验的单硬源直接目录AOT"
    );
    ensure!(
        sources.len() == 1 && entry == 0,
        "静态原生注册根：实际来源不唯一（含本地遮蔽或候选）"
    );
    let source = &sources[entry];
    ensure!(
        source.hard
            && !source.candidate
            && source.catalog.is_none()
            && source.resource_discovery.is_none()
            && source.parse_diagnostics.is_empty()
            && source.kind == SourceKind::Entry
            && source.name == "__main__"
            && source.package.is_empty()
            && source.logical_source == format!("entry/{}", source.file),
        "静态原生注册根：真实入口owner不符合合同"
    );
    let body = &source.parsed.module.body;
    let imports = ryupy_hir::imports::collect_all_imports(body, "");
    let math = !imports.is_empty();
    if math {
        ensure!(
            imports.len() == 1
                && imports[0].module == "math"
                && imports[0].bind == "math"
                && imports[0].name.is_none()
                && !imports[0].bind_root
                && modules::resolve_in(roots, "math").is_none(),
            "静态原生注册根：未知导入或真实同名源码遮蔽"
        );
    }
    let mut functions = BTreeSet::new();
    for stmt in body {
        if let ast::Stmt::FunctionDef(f) = stmt {
            ensure!(
                !reserved(f.name.as_str()) && functions.insert(f.name.as_str().to_owned()),
                "静态原生注册根：重复或保留名函数"
            );
        }
    }
    let mut scan = Scan {
        functions,
        math,
        imports: 0,
        depth: 0,
        valid: true,
    };
    for stmt in body {
        scan.visit_stmt(stmt);
    }
    ensure!(
        scan.valid && scan.imports == if math { 1 } else { 0 },
        "静态原生注册根：不在已证的数值、列表与普通直调源码域（未知、别名、反射或外部文件能力）"
    );
    Ok(Some(Proof(if math {
        ClosedNativeRoots::CoreMath
    } else {
        ClosedNativeRoots::Core
    })))
}

// Python内建由实际HIR解析表确认；补充特殊内建槽与未支持动态请求的名字。
// 不能将这些值保存/覆盖后经动态调用或默认fallback获得模块、反射、文件权限。
fn reserved(name: &str) -> bool {
    name == "math"
        || name.starts_with("__")
        || ryupy_hir::known_builtin_name(name)
        || matches!(
            name,
            "globals"
                | "exec"
                | "eval"
                | "compile"
                | "breakpoint"
                | "help"
                | "license"
                | "copyright"
                | "credits"
                | "aiter"
                | "anext"
                | "memoryview"
                | "sys"
                | "builtins"
                | "importlib"
                | "inspect"
                | "sqlite3"
                | "os"
        )
}

struct Scan {
    functions: BTreeSet<String>,
    math: bool,
    imports: usize,
    depth: usize,
    valid: bool,
}
impl Scan {
    fn variable(&self, name: &str) -> bool {
        !reserved(name) && !self.functions.contains(name)
    }
    fn math_member(&self, expr: &ast::Expr, call: bool) -> bool {
        self.math
            && matches!(expr, ast::Expr::Attribute(a)
            if a.ctx == ast::ExprContext::Load && matches!(a.value.as_ref(), ast::Expr::Name(n)
                if n.ctx == ast::ExprContext::Load && n.id.as_str() == "math")
                && if call { ryupy_mir::closed_math_function(a.attr.as_str()) }
                   else { ryupy_mir::closed_math_constant(a.attr.as_str()) })
    }
}

impl<'a> Visitor<'a> for Scan {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::Import(i) => {
                self.valid &= self.depth == 0
                    && self.math
                    && i.names.len() == 1
                    && i.names[0].name.as_str() == "math"
                    && i.names[0].asname.is_none();
                self.imports += 1;
                return;
            }
            ast::Stmt::FunctionDef(d) => {
                self.valid &= self.depth == 0
                    && !d.is_async
                    && d.decorator_list.is_empty()
                    && d.type_params.is_none()
                    && d.returns.is_none()
                    && d.parameters.vararg.is_none()
                    && d.parameters.kwarg.is_none()
                    && d.parameters
                        .iter()
                        .all(|p| p.annotation().is_none() && self.variable(p.name().as_str()))
                    && d.parameters
                        .posonlyargs
                        .iter()
                        .chain(&d.parameters.args)
                        .chain(&d.parameters.kwonlyargs)
                        .all(|p| p.default.is_none());
                self.depth += 1;
                for child in &d.body {
                    self.visit_stmt(child);
                }
                self.depth -= 1;
                return;
            }
            ast::Stmt::Assign(_)
            | ast::Stmt::AugAssign(_)
            | ast::Stmt::Expr(_)
            | ast::Stmt::If(_)
            | ast::Stmt::While(_)
            | ast::Stmt::Return(_)
            | ast::Stmt::Break(_)
            | ast::Stmt::Continue(_)
            | ast::Stmt::Pass(_) => {}
            ast::Stmt::For(s) => self.valid &= !s.is_async,
            _ => {
                self.valid = false;
                return;
            }
        }
        self.depth += 1;
        walk_stmt(self, stmt);
        self.depth -= 1;
    }

    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Call(c) => {
                self.valid &= match c.func.as_ref() {
                    ast::Expr::Name(n) => {
                        n.ctx == ast::ExprContext::Load
                            && (self.functions.contains(n.id.as_str())
                                || ryupy_mir::closed_numeric_builtin(n.id.as_str()))
                    }
                    target => self.math_member(target, true),
                };
                self.valid &= c.arguments.keywords.is_empty();
                // 不遍历callee作为普通值；只认可这里已验证的真实直接调用语法。
                for arg in &c.arguments.args {
                    self.visit_expr(arg);
                }
                return;
            }
            ast::Expr::Attribute(_) => {
                self.valid &= self.math_member(expr, false);
                return;
            }
            ast::Expr::Name(n) => {
                self.valid &= self.variable(n.id.as_str())
                    && matches!(n.ctx, ast::ExprContext::Load | ast::ExprContext::Store)
            }
            ast::Expr::NumberLiteral(n) => {
                self.valid &= matches!(n.value, ast::Number::Int(_) | ast::Number::Float(_))
            }
            ast::Expr::StringLiteral(_)
            | ast::Expr::BooleanLiteral(_)
            | ast::Expr::NoneLiteral(_)
            | ast::Expr::List(_)
            | ast::Expr::Tuple(_)
            | ast::Expr::Subscript(_)
            | ast::Expr::BinOp(_)
            | ast::Expr::UnaryOp(_)
            | ast::Expr::BoolOp(_)
            | ast::Expr::Compare(_) => {}
            _ => {
                self.valid = false;
                return;
            }
        }
        walk_expr(self, expr);
    }
}
