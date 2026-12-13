//! 权威模块字典的可选静态门。冻结的内建注册表与真实源码图是输入，
//! 部署报告只是输出。动态求值、启动胶水、原生回调仍须独立的运行期证据。
use crate::{Session, modules::SourceModule};
use anyhow::{Context, Result, ensure};
use ryupy_base::{Diagnostic, Ranged, Span};
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_expr, walk_stmt},
};
use std::{collections::BTreeSet, path::Path};

#[derive(serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct BuiltinInventory {
    pub(crate) version: [u32; 3],
    pub(crate) names: BTreeSet<String>,
}

/// 在发现环境、启动构建工具之前拒绝委派；裸 driver 调用与 CLI 遵守同一合同。
pub(crate) fn validate_request(sess: &Session) -> Result<()> {
    ensure!(
        !sess.omit_compiled_sources || sess.require_cil_import_plan,
        "--omit-compiled-sources 需要 --require-cil-import-plan"
    );
    if !sess.require_cil_import_plan {
        return Ok(());
    }
    ensure!(
        sess.experimental_stock_module_namespaces
            && sess.cpython_provider.as_deref() == Some(Path::new("auto"))
            && !sess.fixed_binding_build
            && !sess.experimental_stock_thin_functions,
        "--require-cil-import-plan 要求自动 provider 和权威模块字典，禁止绑定或薄函数混选"
    );
    ensure!(!sess.cpython_entry, "静态导入门：__main__ 不可委派 CPython");
    ensure!(
        sess.cpython_modules.is_empty() && sess.cpython_dynamic_modules.is_empty(),
        "静态导入门：不接受本地或动态 CPython 委派：{:?} {:?}",
        sess.cpython_modules,
        sess.cpython_dynamic_modules
    );
    ensure!(
        sess.cpython_native_components.is_none() && sess.exclude_site_hook.is_none(),
        "静态导入门：未证明额外组件和 site 钩子，不能混选"
    );
    Ok(())
}

/// 只从已通过链接的静态证明构造；不能从部署报告反序列化得到权限。
#[derive(serde::Serialize)]
pub(crate) struct RuntimePolicy {
    schema: u32,
    compiled_modules: BTreeSet<String>,
    builtin_interfaces: BTreeSet<String>,
    // 只给本次部署核验；虚拟路径不是运行时权限，绝不写进宿主配置。
    #[serde(skip)]
    pub(crate) omitted_anchors: Option<Vec<String>>,
}

#[derive(Default)]
pub(crate) struct Checked {
    builtins: BTreeSet<String>,
}

pub(crate) fn check(sess: &mut Session, sources: &[SourceModule]) -> Result<Option<Checked>> {
    sess.cpython_provider_state.runtime_policy = None;
    validate_request(sess)?;
    if !sess.require_cil_import_plan {
        return Ok(None);
    }
    let state = &sess.cpython_provider_state;
    let provider = state
        .plan
        .as_ref()
        .context("静态导入门：缺少冻结 provider")?;
    let inventory = state
        .builtins
        .as_ref()
        .context("静态导入门：缺少内建注册表")?;
    let version = provider.version;
    ensure!(
        inventory.version == [version.major, version.minor, version.micro]
            && !inventory.names.is_empty(),
        "静态导入门：内建注册表版本不符或为空"
    );
    let delegation = &provider.delegation;
    ensure!(
        delegation.entry_script.is_none()
            && delegation.local_modules.is_empty()
            && delegation.local_payloads.is_empty()
            && delegation.dynamic_modules.is_empty(),
        "静态导入门：冻结计划含入口、本地模块或动态委派"
    );
    ensure!(
        provider.declared.is_empty()
            && provider.packages.is_empty()
            && provider.payloads.is_empty()
            && provider.modules.iter().eq(provider.stdlib.iter()),
        "静态导入门：冻结计划含额外 CPython 模块或未证明的包载荷：{:?} {:?}",
        provider.declared,
        provider.packages
    );

    let names: BTreeSet<_> = sources.iter().map(|s| s.name.as_str()).collect();
    ensure!(
        names.len() == sources.len() && names.contains("__main__"),
        "静态导入门：编译图身份重复或缺少入口"
    );
    for name in &names {
        ensure!(
            crate::module_hints::valid_name(name)
                && crate::modules::package_prefixes(name)
                    .iter()
                    .all(|p| names.contains(p.as_str())),
            "静态导入门：运行时首切要求完整的 ASCII 包身份：{name}"
        );
    }
    let mut checked = Checked::default();
    for source in sources {
        ensure!(
            source.hard
                && !source.candidate
                && source.catalog.is_none()
                && !crate::cpython_provider::selected(sess, &source.name)
                && !inventory
                    .names
                    .contains(source.name.split('.').next().unwrap_or_default()),
            "静态导入门：{} 的源码身份或强制编译资格不确定",
            source.name
        );
        let mut scan = Scan {
            source,
            names: &names,
            stdlib: &provider.stdlib,
            inventory,
            checked: &mut checked,
            errors: Vec::new(),
        };
        for statement in &source.parsed.module.body {
            scan.visit_stmt(statement);
        }
        sess.diagnostics.extend(scan.errors);
    }
    crate::stop_if_errors(sess)?;
    Ok(Some(checked))
}

struct Scan<'a> {
    source: &'a SourceModule,
    names: &'a BTreeSet<&'a str>,
    stdlib: &'a BTreeSet<String>,
    inventory: &'a BuiltinInventory,
    checked: &'a mut Checked,
    errors: Vec<Diagnostic>,
}

impl Scan<'_> {
    fn reject(&mut self, node: &impl Ranged, name: &str, reason: &str) {
        self.errors.push(
            Diagnostic::error(
                Span::new(self.source.parsed.file, node.range()),
                format!("静态导入门：{} → {name}：{reason}", self.source.name),
            )
            .with_code("E0100"),
        );
    }

    fn edge(&mut self, statement: &ast::Stmt, module: &str) {
        if self.names.contains(module) {
            return;
        }
        if self.stdlib.contains(module) && self.inventory.names.contains(module) {
            // 内建身份是必要条件；目前只有这两个接口具备原生模块对象核验。
            if !matches!(module, "sys" | "builtins") {
                self.reject(statement, module, "缺少运行时内建对象身份核验");
                return;
            }
            self.checked.builtins.insert(module.to_owned());
            return;
        }
        self.reject(
            statement,
            module,
            "未进入 CIL 源码图，也没有同版 CPython 内建加载器证明；不允许整包委派",
        );
    }
}

impl<'a> Visitor<'a> for Scan<'_> {
    fn visit_stmt(&mut self, statement: &'a ast::Stmt) {
        match statement {
            ast::Stmt::Import(import) => {
                for alias in &import.names {
                    self.edge(statement, alias.name.as_str());
                }
            }
            ast::Stmt::ImportFrom(from) => {
                if from.names.iter().any(|alias| alias.name.as_str() == "*") {
                    self.reject(statement, "*", "星号展开尚未证明");
                } else if let Some(module) = ryupy_hir::imports::absolute_module(
                    from.module.as_ref().map(|m| m.as_str()),
                    from.level,
                    &self.source.package,
                ) {
                    for alias in &from.names {
                        if dynamic_entry(alias.name.as_str()) {
                            self.reject(statement, alias.name.as_str(), "动态入口别名未证明");
                        }
                    }
                    // from m import x 中 x 可以是属性；实际发现的 m.x 源码另按全图验证。
                    self.edge(statement, &module);
                } else {
                    self.reject(statement, "from", "相对导入无法解析");
                }
            }
            _ => {}
        }
        walk_stmt(self, statement);
    }

    fn visit_expr(&mut self, expression: &'a ast::Expr) {
        // 仅拒绝语法上可见的动态入口；别名、反射及回调不能靠 AST 证明。
        let name = match expression {
            ast::Expr::Name(n) => n.id.as_str(),
            ast::Expr::Attribute(a) => a.attr.as_str(),
            _ => "",
        };
        if let ast::Expr::Call(call) = expression
            && matches!(&*call.func, ast::Expr::Name(n) if n.id.as_str() == "getattr")
            && let Some(ast::Expr::StringLiteral(attr)) = call.arguments.args.get(1)
            && dynamic_entry(attr.value.to_str())
        {
            self.reject(expression, attr.value.to_str(), "动态入口属性未证明");
        }
        if dynamic_entry(name) {
            self.reject(expression, name, "动态执行目标未证明");
        }
        walk_expr(self, expression);
    }
}

fn dynamic_entry(name: &str) -> bool {
    matches!(name, "__import__" | "import_module" | "exec" | "eval")
}

impl Checked {
    /// 只在同一次真实链接后记录结构证据；编译失败、空壳入口或漏模块一律不能得到报告。
    pub(crate) fn finish(
        self,
        sess: &mut Session,
        sources: &[SourceModule],
        linked: &ryupy_mir::LinkedProgram,
    ) -> Result<()> {
        ensure!(
            linked.modules.iter().count() == sources.len()
                && linked.modules.iter().zip(sources).all(|((_, m), src)| {
                    m.name == src.name
                        && m.package == src.package
                        && m.instance_capabilities.provider_namespace
                        && m.execution == ryupy_mir::ModuleExecutionKind::InstanceGlobals
                })
                && sess.module_environment_report.len() == sources.len()
                && sess
                    .module_environment_report
                    .iter()
                    .zip(sources)
                    .all(|(row, src)| {
                        row.module == src.name && row.compiled && row.provider_namespace
                    }),
            "静态导入门：链接结果与已检查的源码身份或执行计划不符"
        );
        let plan = sess
            .cpython_provider_state
            .plan
            .as_mut()
            .context("静态导入门：冻结计划丢失")?;
        plan.dependency_report["cil_import_plan"] = serde_json::json!({
            "schema": 1, "coverage": "static_imports_only", "runtime_complete": false,
            "dynamic_execution": "unverified", "builtin_imports": self.builtins,
            "source_modules": sources.iter().map(|s| &s.name).collect::<Vec<_>>(),
        });
        let omitted_anchors = if sess.omit_compiled_sources {
            let anchors = &plan.delegation.compiled_sources;
            ensure!(
                anchors.len() == sources.len()
                    && anchors
                        .iter()
                        .zip(sources)
                        .all(|(a, s)| a.source == s.resolved_source_path),
                "仅保留虚拟位置时编译来源必须与已链接模块逐一对应"
            );
            Some(anchors.iter().map(|a| a.destination.clone()).collect())
        } else {
            None
        };
        sess.cpython_provider_state.runtime_policy = Some(RuntimePolicy {
            omitted_anchors,
            schema: 1,
            compiled_modules: sources.iter().map(|s| s.name.clone()).collect(),
            builtin_interfaces: self.builtins,
        });
        Ok(())
    }
}
