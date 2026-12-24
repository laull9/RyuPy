//! Test-only actual HIR observation of the frozen ordinary returned-owner graphs.
use super::*;
use ryupy_hir::{AssignTarget, ExprKind, FunctionKind, StmtKind};
use std::path::Path;

fn inspect_origin(module: &ryupy_hir::Module) {
    let make_id = *module.top_functions.iter().find(|id| {
        module.functions[**id].definition.as_ref().is_some_and(|d| d.lexical_qualname == "make")
    }).unwrap();
    let make = &module.functions[make_id];
    let (left, right) = make.body.root.iter().find_map(|id| {
        match &make.body.stmts[*id].kind {
            StmtKind::If { then_, else_, .. } => Some((then_, else_)),
            _ => None,
        }
    }).unwrap();
    let branch = |ids: &[ryupy_hir::StmtId]| {
        let (func, local) = ids.iter().find_map(|id| {
            match &make.body.stmts[*id].kind {
                StmtKind::NestedDef { func, target: AssignTarget::Local(local) } => Some((*func, *local)),
                _ => None,
            }
        }).unwrap();
        assert_eq!(module.functions[func].kind, FunctionKind::Nested);
        assert!(module.functions[func].definition.is_some());
        let result = ids.iter().find_map(|id| {
            match &make.body.stmts[*id].kind {
                StmtKind::Assign { target: AssignTarget::Local(target), value } if matches!(make.body.exprs[*value].kind, ExprKind::Local(actual) if actual == local) => Some(*target),
                _ => None,
            }
        }).unwrap();
        (func, local, result)
    };
    let lhs=branch(left);
    let rhs=branch(right);
    assert_ne!(lhs.0,rhs.0);
    assert_eq!(lhs.2,rhs.2);
    assert!(make.body.root.iter().any(|id| {
        matches!(&make.body.stmts[*id].kind, StmtKind::Return(Some(value))
            if matches!(make.body.exprs[*value].kind, ExprKind::Local(actual) if actual == lhs.2))
    }));
    println!("PRODUCER_REAL_NESTED_BRANCH_JOIN {:?} {:?} {:?} {:?}",module.file,make_id,lhs,rhs);
}

#[test]
fn factory_owner_hir_diagnostic() {
    let fixture=Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tools/factory-owner-flow24");
    for (entry_name, files) in [
        ("success.py", vec!["origin.py","relay.py","ledger.py","typed.py"]),
        ("retry.py", vec!["origin.py","relay.py","ledger.py","typed.py"]),
        ("opaque_case.py",vec!["origin.py","relay.py","ledger.py","opaque.py"]),
        ("ambiguous.py",vec!["origin.py","relay.py","ledger.py","typed.py","other.py"]),
    ] {
        let root=crate::test_temp::Root::new("returned-owner-hir");
        let entry=root.join("entry.py");
        std::fs::copy(fixture.join(entry_name),&entry).unwrap();
        for name in files {std::fs::copy(fixture.join(name),root.join(name)).unwrap();}
        let mut sess=Session::default();
        let (sources, entry_index)=crate::modules::load_program(&mut sess,&entry,&[]).unwrap();
        println!("ACTUAL_GRAPH {entry_name} entry={entry_index} sources={:?}",sources.iter().map(|s| (&s.name,s.parsed.file,s.hard,s.candidate)).collect::<Vec<_>>());
        for src in &sources {
            let info=ryupy_hir::ModuleInfo {
                name: src.name.clone(),
                package: src.package.clone(),
                file: src.file.clone(),
                resolve_file_at_runtime: true,
                ..Default::default()
            };
            let (module,errors)=ryupy_hir::lower_module(&src.parsed,&info,&src.text);
            assert!(errors.is_empty(),"{entry_name} {}: {errors:?}",src.name);
            println!("ACTUAL_SOURCE {entry_name} {} {:?} main={:?} top={:?}",src.name,module.file,module.main,module.top_functions);
            for (vid,v) in module.vars.iter(){println!("SLOT {:?} {} global={} del={}",vid,v.name,v.is_global,v.may_delete);}
            for (fid,f) in module.functions.iter() {
                println!("DEF {:?} {:?} {:?} closure={:?} params={:?} root={:?}",fid,f.kind,f.definition,f.closure,f.params,f.body.root);
                for (lid,l) in f.body.locals.iter(){println!("LOCAL {fid:?} {lid:?} {} param={}",l.name,l.is_param);}
                for (sid,stmt) in f.body.stmts.iter(){println!("STMT {fid:?} {sid:?} {:?} {:?}",stmt.kind,stmt.range);}
                for (eid,expr) in f.body.exprs.iter(){println!("EXPR {fid:?} {eid:?} {:?} {:?}",expr.kind,expr.range);}
            }
            if src.name=="origin" {inspect_origin(&module);}
        }
    }
}
