"""只在锁定投影中加入候选与测试；核对完整前后像再写，不触碰工作检出。"""
from hashlib import sha256
import os
from pathlib import Path

ROOT = Path.cwd().resolve()
HERE = Path(__file__).resolve().parent
assert __debug__ and not (ROOT / '.git').exists() and ROOT != HERE.parents[2]
assert ROOT == Path(os.environ['RECORD_TRIAL']).resolve()
assert ROOT.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
rows = [s.split() for s in (HERE / 'sources.txt').read_text().splitlines()]
files = {}
for key, pre, post in rows:
    path = ROOT / key
    assert path.resolve() == path and path.is_relative_to(ROOT) and key not in files
    if pre == '-':
        assert not path.exists() and not path.is_symlink()
        files[key] = (HERE / path.name).read_text()
    else:
        assert sha256(path.read_bytes()).hexdigest() == pre, key
        files[key] = path.read_text()


def change(key, old, new):
    assert files[key].count(old) == 1, key
    files[key] = files[key].replace(old, new)


change('crates/ryupy-codegen-cil/src/stackify_runtime.rs', r'''        RuntimeFn::LexicalNamedTuplePrepare => ins.push(Instruction::call(
            ctx.runtime_refs.classes.lexical_named_tuple,
        )),
''', r'''        RuntimeFn::LexicalNamedTuplePrepare | RuntimeFn::InstanceRecordPrepare => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_named_tuple))
        }
''')
change('crates/ryupy-hir/src/instance_aot.rs', r'''        direct,
''', r'''        direct,
        &[],
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''    validate_profile(body, file, capabilities, false, None)
''', r'''    validate_profile(body, file, capabilities, false, None, &[])
''')
change('crates/ryupy-hir/src/instance_globals.rs', r''') -> Vec<Diagnostic> {
    let mut check = Check {
''', r'''    native_origins: &[&str],
) -> Vec<Diagnostic> {
    let mut check = Check {
        record_fields: false,
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''    for statement in body {
        check.visit_stmt(statement);
''', r'''    let records = ordinary
        && capabilities == (ryupy_base::InstanceCapabilities {
            package_globals: true,
            direct_globals: true,
            ordinary_name_handlers: true,
            relative_from_import: true,
            ..Default::default()
        })
        // build/dump 同一来源门排除搜索根和候选中遮蔽的 typing；值身份仍须运行时检查。
        && native_origins.contains(&"typing")
        && !crate::future_imports::annotations(body);
    let mut previous = None;
    for statement in body {
        check.record_fields = records && record_fields(previous, statement);
        check.visit_stmt(statement);
        previous = Some(statement);
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''        .collect()
''', r'''        .collect()
}

// 只在显式原生包入口认证本次相邻的两条 AST。导入的拼写不是基身份，
// 真实模块、类 frame 和单根仍由独立的冷入口核验。没有 RHS/方法或任何嵌套语句。
fn record_fields(previous: Option<&ast::Stmt>, current: &ast::Stmt) -> bool {
    let (Some(ast::Stmt::ImportFrom(import)), ast::Stmt::ClassDef(class)) = (previous, current)
    else {
        return false;
    };
    let (Some(args), [alias]) = (&class.arguments, import.names.as_slice()) else {
        return false;
    };
    let [ast::Expr::Name(base)] = args.args.as_slice() else {
        return false;
    };
    import.level == 0
        && import.module.as_ref().is_some_and(|m| m.as_str() == "typing")
        && alias.name.as_str() == "NamedTuple"
        && alias.asname.as_ref().unwrap_or(&alias.name).as_str() == base.id.as_str()
        && !base.id.as_str().starts_with("__")
        && class.type_params.is_none()
        && class.decorator_list.is_empty()
        && args.keywords.is_empty()
        && !class.body.is_empty()
        && class.body.iter().all(|stmt| {
            matches!(stmt, ast::Stmt::AnnAssign(field)
                if field.simple && field.value.is_none()
                    && matches!(field.target.as_ref(), ast::Expr::Name(n) if !n.id.as_str().starts_with("__"))
                    && matches!(field.annotation.as_ref(), ast::Expr::Name(n) if !n.id.as_str().starts_with("__")))
        })
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''struct Check<'s> {
''', r'''struct Check<'s> {
    record_fields: bool,
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''            ast::Stmt::AnnAssign(_) if self.provider_namespace => {}
''', r'''            ast::Stmt::AnnAssign(_) if self.provider_namespace || self.record_fields => {}
''')
change('crates/ryupy-hir/src/lower_entry.rs', r'''                direct,
''', r'''                direct,
                native_exceptions,
''')
change('crates/ryupy-mir/src/build_class.rs', r'''mod build_owned_type;
''', r'''mod build_owned_type;

#[path = "build_instance_record.rs"]
mod build_instance_record;
''')
change('crates/ryupy-mir/src/build_class.rs', r'''            self.build_owned_type(cls_id);
''', r'''            self.build_owned_type(cls_id);
            return;
        }
        if self.hir.info.instance_capabilities.package_globals
            && self.hir.classes[cls_id].has_annotations
        {
            self.build_instance_record(cls_id);
''')
change('crates/ryupy-mir/src/lexical_class_abi.rs', r'''        RuntimeFn::LexicalClassPrepare | RuntimeFn::LexicalNamedTuplePrepare => {
''', r'''        RuntimeFn::LexicalClassPrepare
        | RuntimeFn::LexicalNamedTuplePrepare
        | RuntimeFn::InstanceRecordPrepare => {
''')
change('crates/ryupy-mir/src/runtime_fn.rs', r'''    InstanceDirectGlobals,
''', r'''    InstanceDirectGlobals,
    /// 复用词法单根签名；第三项必须是类定义点的实例捕获，不是公开模块元数据。
    InstanceRecordPrepare,
''')
change('crates/ryupy-mir/src/validate_exports.rs', r'''            for s in &b.stmts {
                let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = s else {
                    continue;
                };
''', r'''            for (index, s) in b.stmts.iter().enumerate() {
                let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = s else {
                    continue;
                };
                // 在已有遍历内复核同一初始化器及实际导入槽；本地同名模块不签发原生类型资格。
                if let Rvalue::Call { callee: Callee::Runtime(op), .. } = v {
                    if *op == RuntimeFn::InstanceRecordPrepare {
                        let mut owners = program.modules.iter().filter(|(_, m)| m.init == id);
                        if !crate::validate_instance_module::valid_record_site(f, &b.stmts[..index], s)
                            || program.external_provider.is_some()
                            || !matches!(owners.next(), Some((mid, m)) if mid != program.entry
                                && m.is_package && m.name == m.package
                                && !program.candidate_modules.contains(&m.name)
                                && program.modules.iter().filter(|(_, other)| other.name == m.name).count() == 1)
                            || owners.next().is_some()
                            || program.modules.iter().any(|(_, m)| m.name == "typing")
                            || program.candidate_modules.iter().any(|name| name == "typing")
                        {
                            errors.push("实例记录类与已链接包、原生类型或真实导入不一致".into());
                        }
                    } else if *op == RuntimeFn::LexicalNamedTuplePrepare && f.instance_capabilities.package_globals {
                        errors.push("实例包不能借用旧词法记录入口".into());
                    }
                }
''')
change('crates/ryupy-mir/src/validate_instance_module.rs', r'''                    crate::provider_import::validate(function, value, errors);
''', r'''                    crate::provider_import::validate(function, value, errors);
                    if let Rvalue::Call { callee: Callee::Runtime(op), .. } = value
                        && ((*op == RuntimeFn::InstanceRecordPrepare
                            && (id != program.entry || !valid_record_site(function, &block.stmts[..statement_index], stmt)))
                            || (*op == RuntimeFn::LexicalNamedTuplePrepare && caps.package_globals))
                    {
                        errors.push("实例记录类缺少原始导入、捕获或唯一基值".into());
                    }
''')
change('crates/ryupy-mir/src/validate_instance_module.rs', r'''                || matches!(value, Operand::Local(state)
                if Some(*state) == function.module_state && context_dominates(function, *state, block, index))
        }
        _ => false,
    };
    if !valid {
        errors.push(format!(
            "函数 `{}` 的生成器owner槽仅允许恢复后原state写回，禁止未知槽写入",
            function.name
        ));
    }
}
''', r'''                || matches!(value, Operand::Local(state)
                if Some(*state) == function.module_state && context_dominates(function, *state, block, index))
        }
        _ => false,
    };
    if !valid {
        errors.push(format!(
            "函数 `{}` 的生成器owner槽仅允许恢复后原state写回，禁止未知槽写入",
            function.name
        ));
    }
}

#[path = "validate_instance_record.rs"]
mod record;
pub(crate) use record::valid_record_site;
''')
change('runtime/RyuPy.Runtime/PyLexicalClassFactory.cs', r'''    private sealed class NamedTupleFrame(string name, PyClass shell)
''', r'''    private class NamedTupleFrame(string name, PyClass shell)
''')
change('runtime/RyuPy.Runtime/PyLexicalClassFactory.cs', r'''            PyClass shell = PyTypingNamedTuple.BeginLexical(name, root, module);
''', r'''            // 编译器的实例记录入口传入内部捕获，绝不从 Python 可写名字或普通对象推断。
            if (module is PyModuleExecutionContext context) return PrepareRecord(name, qualname, context, root);
            PyClass shell = PyTypingNamedTuple.BeginLexical(name, root, module);
''')
change('runtime/RyuPy.Runtime/PyLexicalClassFactory.cs', r'''        if (current is OwnedFrame owned) { owned.Fields.Set(name, value); return; }
#endif
''', r'''        if (current is OwnedFrame owned) { owned.Fields.Set(name, value); return; }
#endif
        if (current is InstanceRecordFrame)
            throw (PyBaseException)PyErrors.PrepareRaise(Unsupported("instance record namespace is annotation-only"));
''')
change('runtime/RyuPy.Runtime/PyLexicalClassFactory.cs', r'''            throw (PyBaseException)PyErrors.PrepareRaise(Unsupported("inactive definition namespace"));
''', r'''            throw (PyBaseException)PyErrors.PrepareRaise(Unsupported("inactive definition namespace"));
        if (frame is InstanceRecordFrame record) record.CheckOwner();
''')
change('crates/ryupy-driver/src/lib.rs', r'''mod instance_module_tests;
''', r'''mod instance_module_tests;
#[cfg(test)]
mod instance_record_tests;
''')

assert len(files) == 17
for key, _, post in rows:
    assert sha256(files[key].encode()).hexdigest() == post, key
for key, _, post in rows:
    (ROOT / key).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / key).write_text(files[key])
    assert sha256((ROOT / key).read_bytes()).hexdigest() == post
    print(post, key)
