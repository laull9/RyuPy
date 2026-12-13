//! 仅诊断树可用。语法只认模块级无装饰普通根类中的一条裸单名导入。
//! 解析仍走既有 ImportModule；不推断模块身份，不预执行导入，不新增标准库权限。
use crate::hir::Name;
use crate::scope::GlobalScope;
use ryupy_base::Ranged;
use ryupy_syntax::ast;

pub(crate) fn register(statements: &[ast::Stmt], globals: &mut GlobalScope) {
    if globals.instance_globals || globals.provider_namespace || globals.foreign_class_construction {
        return;
    }
    let starts = crate::source_lines::line_starts(&globals.source_text);
    for stmt in crate::module_definitions::definitions(statements) {
        let ast::Stmt::ClassDef(class) = stmt else { continue };
        if class.arguments.is_some() || !class.decorator_list.is_empty() || class.type_params.is_some() {
            continue;
        }
        let mut imports = Vec::new();
        scan(&class.body, 0, &mut imports);
        let [(statement, depth)] = imports.as_slice() else { continue };
        let ast::Stmt::Import(import) = statement else { continue };
        let [alias] = &import.names[..] else { continue };
        let raw = alias.name.as_str();
        if *depth > 1 || alias.asname.is_some() || raw.contains('.') || raw.starts_with("__")
            || raw == class.name.as_str()
        {
            continue;
        }
        let range = statement.range();
        let line = starts.partition_point(|&pos| pos <= range.start().to_usize());
        globals.class_imports.insert(range, (Name::from(raw), line as u32));
        // 类体导入或后续语句若失败，原模块绑定必须继续可见。
        globals.dynamic_names.insert(Name::from(class.name.as_str()));
    }
}

fn scan<'a>(items: &'a [ast::Stmt], depth: usize, imports: &mut Vec<(&'a ast::Stmt, usize)>) {
    for stmt in items {
        match stmt {
            ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_) => imports.push((stmt, depth)),
            ast::Stmt::If(branch) => {
                scan(&branch.body, depth + 1, imports);
                for clause in &branch.elif_else_clauses {
                    scan(&clause.body, depth + 1, imports);
                }
            }
            // 方法及内嵌类属于另一命名空间，不能传播其导入绑定。
            _ => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use crate::*;
    fn lower(source: &str, info: &ModuleInfo) -> (Module, Vec<ryupy_base::Diagnostic>) {
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, errors) = ryupy_syntax::parse(db.add("class_edge.py", source), source);
        assert!(errors.is_empty(), "{errors:?}");
        lower_module(&parsed, info, source)
    }

    #[test]
    fn class_import_trial_discovery_scope_and_utf8_range() {
        let source = "flag = True\nclass 示范:\n    if flag:\n        import edge\n        item = edge\n";
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, errors) = ryupy_syntax::parse(db.add("edge.py", source), source);
        assert!(errors.is_empty());
        assert!(crate::imports::collect_imports(&parsed.module.body, "").is_empty());
        let all = crate::imports::collect_all_imports(&parsed.module.body, "");
        assert_eq!(all.len(), 1);
        assert_eq!(all[0].module, "edge");
        let (module, errors) = lower(source, &Default::default());
        assert!(errors.is_empty(), "{errors:?}");
        assert!(!module.vars.iter().any(|(_, var)| var.name.as_str() == "edge"));
        let class = module.classes.iter().next().unwrap().1;
        assert!(class.decorated_binding.is_some());
        let ClassItemKind::If { body, .. } = &class.body[0].kind else { panic!() };
        assert!(matches!(&body[0].kind, ClassItemKind::ClassImport { name, line: 4 }
            if name.as_str() == "edge"));
        let span = body[0].range;
        assert_eq!(&source[span.start().to_usize()..span.end().to_usize()], "import edge");
        let ClassItemKind::Attr { value, .. } = body[1].kind else { panic!() };
        assert!(matches!(&module.functions[module.main].body.exprs[value].kind,
            ExprKind::ClassLocal(name) if name.as_str() == "edge"));
    }

    #[test]
    fn class_import_trial_refuses_other_source_forms() {
        for source in [
            "class C:\n    import x as y\n",
            "class C:\n    import x.y\n",
            "class C:\n    import x, y\n",
            "class C:\n    import x\n    import y\n",
            "class C:\n    from x import y\n",
            "class C:\n    import __class__\n",
            "class C:\n    if True:\n        if True:\n            import x\n",
            "class Base: pass\nclass C(Base):\n    import x\n",
            "def d(c): return c\n@d\nclass C:\n    import x\n",
        ] {
            let (_, errors) = lower(source, &Default::default());
            assert!(errors.iter().any(|e| e.code == Some("E0100") &&
                e.message.contains("类体内暂不支持该语句")), "{source}: {errors:?}");
        }
        for info in [
            ModuleInfo { instance_globals: true, ..Default::default() },
            ModuleInfo { foreign_class_construction: true, ..Default::default() },
        ] {
            let (_, errors) = lower("class C:\n    import edge\n", &info);
            assert!(!errors.is_empty());
        }
    }
}
