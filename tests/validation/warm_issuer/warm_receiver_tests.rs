// 真实四文件 HIR 与链接后 MIR；不装载突变后的产物。

#[test]
fn warm_receiver_real_link_and_mutants() {
    use ryupy_base::PublicationSite;
    use ryupy_mir::validate::validate_linked_exports;
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    let t = Tree::new();
    std::fs::create_dir(t.0.join("cratebox")).unwrap();
    let body = "from . import _token\nfrom .seed import *\nout = _token\n";
    let owner_src = "from .seed import _token\nfrom .seed import *\nfrom .viewer import *\n";
    t.write("main.py", "import cratebox\nprint(cratebox.out)\n");
    t.write("cratebox/__init__.py", owner_src);
    t.write("cratebox/seed.py", "bucket=[]\n_token=bucket\n");
    t.write("cratebox/viewer.py", body);
    let mut session = Session {
        instance_modules: vec!["cratebox".into()],
        experimental_package_globals: true,
        experimental_instance_star_plan: Some(vec![
            "cratebox.seed".into(),
            "cratebox.viewer:_token".into(),
        ]),
        ..Default::default()
    };
    let (mut p, _, _) =
        compile_linked(&mut session, &t.0.join("main.py"), &[], false, None).unwrap();
    validate_linked_exports(&p).unwrap();
    let edge = p.ordered_parent_read.as_ref().unwrap();
    let PublicationSite::WarmIssuer(span) = edge.site else { panic!("wrong publication site") };
    let src = session.sources.get(span.file);
    assert_eq!(src.text, body);
    assert_eq!(&src.text[span.range.start().to_usize()..span.range.end().to_usize()], "from .seed import *");
    let foreign = session.sources.iter().find(|(_, s)| s.text == owner_src).unwrap().0;
    let reader = p.modules[edge.reader].init;
    let owner = p.modules[edge.owner].init;
    let issuer = p.modules[edge.issuer].init;
    let bb = p.functions[reader].body.entry;
    let original = p.functions[reader].body.blocks[bb].clone();
    let find = |op: RuntimeFn| original.stmts.iter().position(|s| matches!(s,
        Statement::Eval(Rvalue::Call { callee: Callee::Runtime(x), .. }) if *x == op)).unwrap();
    let r = find(RuntimeFn::InstanceReadOrderedParent);
    let i = find(RuntimeFn::InstanceImportWarmIssuer(span));
    assert!(r < i);
    let state = p.functions[reader].module_state.unwrap();
    for n in 0..10 {
        let b = &mut p.functions[reader].body.blocks[bb];
        let Statement::Eval(Rvalue::Call { callee, args }) = &mut b.stmts[i] else { panic!() };
        match n {
            0 => args[0] = Operand::Const(Constant::Null),
            1 => args[1] = Operand::Const(Constant::Str("cratebox".into())),
            2 => args[2] = Operand::Const(Constant::Str("cratebox.viewer".into())),
            3 => *callee = Callee::Runtime(RuntimeFn::InstanceImportWarmIssuer(
                ryupy_base::Span::new(foreign, span.range))),
            4 => *callee = Callee::Runtime(RuntimeFn::InstanceImportWarmIssuer(
                ryupy_base::Span::new(span.file, ryupy_base::TextRange::default()))),
            5 => b.stmts.swap(r, i),
            6 => b.stmts.insert(i, original.stmts[i].clone()),
            7 => { b.stmts.remove(i); }
            8 => b.stmts.insert(i, Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceStoreName),
                args: vec![Operand::Local(state), Operand::Const(Constant::Str("other".into())),
                    Operand::Const(Constant::I64(1))],
            })),
            _ => *callee = Callee::Runtime(RuntimeFn::InstanceImportOrderedStar),
        }
        assert!(validate_linked_exports(&p).is_err(), "accepted mutated warm import {n}");
        p.functions[reader].body.blocks[bb] = original.clone();
    }
    for id in [owner, issuer] {
        let mut stolen = original.stmts[i].clone();
        let Statement::Eval(Rvalue::Call { args, .. }) = &mut stolen else { panic!() };
        args[0] = Operand::Local(p.functions[id].module_state.unwrap());
        let target = p.functions[id].body.entry;
        p.functions[reader].body.blocks[bb].stmts.remove(i);
        p.functions[id].body.blocks[target].stmts.push(stolen);
        assert!(validate_linked_exports(&p).is_err(), "accepted cross-receiver issuer");
        p.functions[id].body.blocks[target].stmts.pop().unwrap();
        p.functions[reader].body.blocks[bb] = original.clone();
    }
    p.ordered_parent_read.as_mut().unwrap().site = PublicationSite::BeforeIssuerStar;
    assert!(validate_linked_exports(&p).is_err());
    p.ordered_parent_read.as_mut().unwrap().site = PublicationSite::WarmIssuer(span);
    validate_linked_exports(&p).unwrap();
    println!("warm receiver: genuine post-link 10 corruptions + 2 cross-receiver + 1 wrong grant refused");
}
