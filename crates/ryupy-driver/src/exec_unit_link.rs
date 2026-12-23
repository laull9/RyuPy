//! 从编译器已经编好的调用点冻结正文，不读外部清单，不登记为 Python 模块。
//! 顶层/函数仍使用同一 MIR 所有者不变式。最终 CIL 只对独立顶层的方法 ID 选择 locals ABI。
use super::{
    Session,
    exec_units::{self, Staging},
};
use anyhow::{Result, ensure};
use ryupy_mir::{
    Callee, Constant, ModuleExecutionKind, Operand, Program, RuntimeFn, Rvalue, Statement, UnitMeta,
};
use ryupy_syntax::ast::{self, PythonVersion};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
#[derive(Clone)]
enum Site {
    Compiled(u32),
    Syntax(usize),
    Refused,
}

pub(crate) fn append(
    sess: &mut Session,
    modules: &mut Vec<(Program, UnitMeta)>,
    trace: bool,
) -> Result<()> {
    let mut plans = BTreeMap::<(String, String, bool), Site>::new();
    let mut append = Vec::new();
    let mut total = 0;
    let competing_builtin_source = modules.iter().any(|(_, meta)| meta.name == "builtins");
    for (program, meta) in modules.iter_mut() {
        for (id, f) in program.functions.iter_mut() {
            for (_, block) in f.body.blocks.iter_mut() {
                for stmt in &mut block.stmts {
                    let (Statement::Assign { value, .. } | Statement::Eval(value)) = stmt else {
                        continue;
                    };
                    let Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::DynBuiltin),
                        args,
                    } = value
                    else {
                        continue;
                    };
                    let [
                        Operand::Const(Constant::Str(op)),
                        Operand::Array(pos),
                        Operand::Array(kw),
                        Operand::Array(vals),
                    ] = args.as_mut_slice()
                    else {
                        continue;
                    };
                    if op == "@exec-callable-value"
                        || (cfg!(feature = "native-compile-units")
                            && matches!(
                                op.as_str(),
                                "@compile-callable-value"
                                    | "@eval-callable-value"
                                    | "@imported-exec-value"
                                    | "@imported-compile-value"
                                    | "@imported-eval-value"
                            ))
                    {
                        ensure!(
                            !trace
                                && sess.cpython_provider.is_none()
                                && sess.cpython_provider_state.plan.is_none()
                                && matches!(pos.as_slice(), [Operand::Local(_)])
                                && kw.is_empty()
                                && vals.is_empty(),
                            "未准入域或参数形状的 exec 对象读取"
                        );
                        if matches!(
                            op.as_str(),
                            "@imported-exec-value"
                                | "@imported-compile-value"
                                | "@imported-eval-value"
                        ) {
                            ensure!(
                                !competing_builtin_source
                                    && meta.execution == ModuleExecutionKind::LegacySingleton,
                                "内建导入别名缺少唯一原生闭图来源：存在同名源码或非普通静态执行域"
                            );
                        }
                        continue;
                    }
                    let persistent_scope = cfg!(feature = "native-compile-units")
                        && meta.instance_capabilities.module_top_exec
                        && meta.instance_capabilities.direct_globals
                        && !meta.is_package
                        && meta.name != "__main__"
                        && meta.execution == ModuleExecutionKind::InstanceGlobals
                        && sess.instance_modules.contains(&meta.name)
                        && !meta.instance_capabilities.provider_namespace
                        && f.module_state.is_some();
                    if cfg!(feature = "native-compile-units")
                        && matches!(
                            op.as_str(),
                            "@persistent-alias-store" | "@persistent-alias-read"
                        )
                    {
                        let shape = match (op.as_str(), pos.as_slice()) {
                            (
                                "@persistent-alias-store",
                                [
                                    Operand::Local(_),
                                    Operand::Const(Constant::Str(key)),
                                    Operand::Const(Constant::Str(mode)),
                                ],
                            ) => {
                                id == program.entry
                                    && !key.is_empty()
                                    && matches!(mode.as_str(), "exec" | "compile" | "eval")
                            }
                            (
                                "@persistent-alias-read",
                                [
                                    Operand::Const(Constant::Str(key)),
                                    Operand::Const(Constant::Str(mode)),
                                ],
                            ) => {
                                !key.is_empty()
                                    && matches!(mode.as_str(), "exec" | "compile" | "eval")
                            }
                            _ => false,
                        };
                        ensure!(
                            persistent_scope
                                && !competing_builtin_source
                                && !trace
                                && sess.cpython_provider.is_none()
                                && sess.cpython_provider_state.plan.is_none()
                                && shape
                                && kw.is_empty()
                                && vals.is_empty(),
                            "持久内建捕获缺少真实普通模块源码实例和调用形状"
                        );
                        continue;
                    }
                    if cfg!(feature = "native-compile-units")
                        && matches!(op.as_str(), "@getattr-code-target" | "@getattr-eval-call")
                    {
                        let shape = if op == "@getattr-code-target" {
                            matches!(pos.as_slice(),[Operand::Local(_),_,Operand::Const(Constant::Str(kind))] if matches!(kind.as_str(),"exec"|"compile"|"eval"))
                        } else {
                            matches!(
                                pos.as_slice(),
                                [Operand::Local(_), _, _] | [Operand::Local(_), _, _, _]
                            )
                        };
                        let eligible = meta.execution == ModuleExecutionKind::LegacySingleton
                            || (persistent_scope
                                && (op == "@getattr-eval-call" || id == program.entry));
                        ensure!(
                            !competing_builtin_source
                                && eligible
                                && !trace
                                && sess.cpython_provider.is_none()
                                && sess.cpython_provider_state.plan.is_none()
                                && shape
                                && kw.is_empty()
                                && vals.is_empty(),
                            "反射内建冻结调用缺少唯一原生闭图来源或显式调用形状"
                        );
                        continue;
                    }
                    if cfg!(feature = "native-source-companion") && op == "@source-companion-guard"
                    {
                        ensure!(
                            meta.execution == ModuleExecutionKind::LegacySingleton
                                && meta.name == "__main__"
                                && !meta.is_package
                                && f.module_state.is_none()
                                && !trace
                                && sess.cpython_provider.is_none()
                                && sess.cpython_provider_state.plan.is_none()
                                && kw.is_empty()
                                && vals.is_empty()
                                && matches!(
                                    pos.as_slice(),
                                    [
                                        Operand::Local(_),
                                        Operand::Local(_),
                                        Operand::Const(Constant::Str(_)),
                                        Operand::Local(_),
                                        Operand::Local(_),
                                        Operand::Local(_)
                                    ]
                                ),
                            "源码伴生守卫不是同源普通调用"
                        );
                        continue;
                    }
                    let generated = cfg!(feature = "native-source-generator-proof")
                        && op == "@compile-generated-unit";
                    let compiling = (cfg!(feature = "native-compile-units")
                        && op == "@compile-unit")
                        || generated;
                    if generated {
                        ensure!(
                            meta.execution == ModuleExecutionKind::LegacySingleton
                                && meta.name == "__main__"
                                && !meta.is_package
                                && f.module_state.is_none()
                                && matches!(
                                    pos.as_slice(),
                                    [Operand::Const(Constant::Str(_)), Operand::Local(_),
                                     Operand::Const(Constant::Str(_)), Operand::Const(Constant::Str(_)),
                                     Operand::Const(Constant::Str(mode)), Operand::Local(_),
                                     Operand::Local(_), Operand::Local(_)] if mode=="exec"
                                ),
                            "生成源码单元缺少真实普通静态调用和生成者捕获形状"
                        );
                    }
                    let implicit = op == "@exec-module-unit";
                    if implicit {
                        ensure!(
                            id == program.entry
                                && f.module_state.is_some()
                                && meta.instance_capabilities.module_top_exec
                                && meta.instance_capabilities.direct_globals
                                && !meta.is_package
                                && meta.name != "__main__"
                                && meta.execution == ModuleExecutionKind::InstanceGlobals
                                && sess.instance_modules.contains(&meta.name)
                                && !meta.instance_capabilities.provider_namespace
                                && matches!(pos.as_slice(), [_, Operand::Local(_), _]),
                            "隐式 exec 未持有本次显式普通模块入口的真实环境"
                        );
                    }
                    if op != "@exec-unit" && !compiling && !implicit {
                        continue;
                    }
                    ensure!(
                        !trace
                            && sess.cpython_provider.is_none()
                            && sess.cpython_provider_state.plan.is_none(),
                        "独立 exec 单元未准入 provider / trace"
                    );
                    ensure!(
                        kw.is_empty()
                            && vals.is_empty()
                            && (if generated {
                                pos.len() == 8
                            } else if implicit {
                                pos.len() == 3
                            } else {
                                (4..=5).contains(&pos.len())
                            }),
                        "无效的编译器 exec 调用形状"
                    );
                    let (filename, expression) = if compiling {
                        let [
                            _,
                            _,
                            _,
                            Operand::Const(Constant::Str(file)),
                            Operand::Const(Constant::Str(mode)),
                            ..,
                        ] = pos.as_slice()
                        else {
                            anyhow::bail!("编译目标失去不可变来源");
                        };
                        ensure!(
                            matches!(mode.as_str(), "exec" | "eval")
                                && !file.is_empty()
                                && file.len() <= 1024
                                && file.bytes().all(|b| (32..127).contains(&b)),
                            "不支持的显式 compile 单元模式/文件名"
                        );
                        (file.clone(), mode == "eval")
                    } else {
                        ("<string>".into(), false)
                    };
                    let [
                        Operand::Const(Constant::Str(token)),
                        _,
                        Operand::Const(Constant::Str(source)),
                        ..,
                    ] = pos.as_mut_slice()
                    else {
                        anyhow::bail!("静态 exec 单元失去不可变来源");
                    };
                    ensure!(token == source, "静态 exec 原文不一致");
                    let key = (source.clone(), filename.clone(), expression);
                    let plan = if let Some(plan) = plans.get(&key) {
                        plan.clone()
                    } else if plans.len() >= 128 || total + source.len() > 131072 {
                        Site::Refused
                    } else {
                        total += source.len();
                        let plan = match exec_units::stage_mode(
                            &mut sess.sources,
                            source,
                            PythonVersion::PY312,
                            0,
                            &filename,
                            expression,
                        ) {
                            Ok(Staging::Unlinked(unit))
                                if expression || permitted(&mut sess.sources, source) =>
                            {
                                let slot = u32::try_from(append.len())?;
                                append.push((
                                    unit.into_link_input(),
                                    UnitMeta {
                                        instance_capabilities: Default::default(),
                                        execution: ModuleExecutionKind::CompiledExec {
                                            slot,
                                            source_sha256: Sha256::digest(source.as_bytes()).into(),
                                            expression,
                                        },
                                        environment_reason: "immutable-exec-unit".into(),
                                        location: ryupy_mir::ModuleLocation::LegacyDiagnostic,
                                        file_backed_by_global: false,
                                        is_package: false,
                                        protected_exports: vec![],
                                        name: format!("<exec-unit:{slot}>"),
                                        package: String::new(),
                                        file: filename,
                                        exports: vec![],
                                    },
                                ));
                                Site::Compiled(slot)
                            }
                            Ok(Staging::ParseRejected { diagnostics, .. })
                                if !expression && diagnostics.len() == 1 =>
                            {
                                syntax_line(&mut sess.sources, source)
                                    .map_or(Site::Refused, Site::Syntax)
                            }
                            _ => Site::Refused,
                        };
                        plans.insert(key, plan.clone());
                        plan
                    };
                    match plan {
                        Site::Compiled(slot) => *token = slot.to_string(),
                        Site::Syntax(line) => {
                            *op = if generated {
                                "@compile-generated-unit-syntax"
                            } else if compiling {
                                "@compile-unit-syntax"
                            } else if implicit {
                                "@exec-module-unit-syntax"
                            } else {
                                "@exec-unit-syntax"
                            }
                            .into();
                            *token = line.to_string();
                        }
                        Site::Refused => {
                            *op = if generated {
                                "@compile-generated-unit-refused"
                            } else if compiling {
                                "@compile-unit-refused"
                            } else if implicit {
                                "@exec-module-unit-refused"
                            } else {
                                "@exec-unit-refused"
                            }
                            .into();
                            token.clear();
                        }
                    }
                }
            }
        }
    }
    modules.extend(append);
    Ok(())
}

fn permitted(db: &mut ryupy_base::SourceDb, source: &str) -> bool {
    use ryupy_syntax::ast::visitor::{Visitor, walk_stmt};
    struct Check(bool);
    impl<'a> Visitor<'a> for Check {
        fn visit_stmt(&mut self, s: &'a ast::Stmt) {
            if matches!(
                s,
                ast::Stmt::Global(_)
                    | ast::Stmt::Nonlocal(_)
                    | ast::Stmt::ClassDef(_)
                    | ast::Stmt::Import(_)
                    | ast::Stmt::ImportFrom(_)
            ) {
                self.0 = false;
            }
            walk_stmt(self, s);
        }
    }
    let file = db.add("<string>", source);
    let (parsed, errors) = ryupy_syntax::parse_for_version(
        file,
        source,
        ast::PySourceType::Python,
        PythonVersion::PY312,
    );
    if !errors.is_empty() {
        return false;
    }
    let mut check = Check(true);
    for s in &parsed.module.body {
        match s {
            ast::Stmt::Assign(a) if matches!(&a.targets[..], [ast::Expr::Name(_)]) => {}
            ast::Stmt::FunctionDef(f)
                if !f.is_async && f.decorator_list.is_empty() && f.type_params.is_none() => {}
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(x)
                if cfg!(feature = "native-compile-units")
                    && !matches!(&*x.value, ast::Expr::StringLiteral(_))
                    && ryupy_syntax::certified_expression(&x.value) => {}
            _ => return false,
        }
        check.visit_stmt(s);
    }
    check.0
}

/// 仅认已实测的 ASCII 简单赋值末尾缺 RHS；其它语法错误暂不承诺 CPython 错误对象。
fn syntax_line(db: &mut ryupy_base::SourceDb, source: &str) -> Option<usize> {
    let mut lines = source
        .strip_suffix('\n')
        .unwrap_or(source)
        .split('\n')
        .collect::<Vec<_>>();
    let last = lines.pop()?;
    fn id(s: &str) -> bool {
        !s.is_empty()
            && s.bytes().next().is_some_and(|b| b.is_ascii_alphabetic())
            && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
    }
    let (name, tail) = last.split_once('=')?;
    if !tail.trim_matches(' ').is_empty()
        || !id(name.trim_end_matches(' '))
        || !name.starts_with(|c: char| c.is_ascii_alphabetic())
    {
        return None;
    }
    if !lines.iter().all(|l| {
        l.split_once('=').is_some_and(|(k, v)| {
            id(k.trim_end_matches(' '))
                && !v.trim().is_empty()
                && v.trim().len() <= 640
                && v.trim().bytes().all(|c| c.is_ascii_digit())
        })
    }) {
        return None;
    }
    // 最后一行的标识符可能是关键字，前面的语句也可能并非简单赋值。
    // 用同一目标解析器修补缺失的操作数，确认没有更早的真正语法错误。
    let repaired = format!("{}0", source.strip_suffix('\n').unwrap_or(source));
    let fid = db.add("<exec-syntax-check>", repaired.as_str());
    let (parsed, errors) = ryupy_syntax::parse_for_version(
        fid,
        &repaired,
        ast::PySourceType::Python,
        PythonVersion::PY312,
    );
    if !errors.is_empty()
        || !parsed.module.body.iter().all(|s| match s {
            ast::Stmt::Assign(a) => {
                matches!(&a.targets[..],[ast::Expr::Name(n)] if n.id.as_str()!="__debug__")
            }
            _ => false,
        })
    {
        return None;
    }
    Some(lines.len() + 1)
}
