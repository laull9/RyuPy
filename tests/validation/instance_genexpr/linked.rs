
// 真实单元内两条独立推导式，即使签名、模块都相同也不能替换恢复入口。
#[cfg(feature = "native-coroutines")]
#[test]
fn instance_record_genexpr_identity() {
    use ryupy_mir::ParamKind;
    let tree = crate::test_temp::Root::new("lazy");
    let pkg = tree.join("records");
    std::fs::create_dir(&pkg).unwrap();
    let entry = tree.join("main.py");
    std::fs::write(&entry, "import records\nprint(records.pair)\n").unwrap();
    std::fs::write(pkg.join("__init__.py"),
        "flag=2\ndef pair(x,y):\n a=(n*flag+y for n in x)\n b=(n+flag+y for n in x)\n return a,b\n").unwrap();
    let mut session=Session {
        instance_modules:vec!["records".into()],
        experimental_package_globals:true,
        ..Default::default()
    };
    let (mut p, _, _) = compile_linked(&mut session,&entry,&[],false,None)
        .unwrap_or_else(|e| panic!("{e:#}: {}", session.render_diagnostics(false)));
    validate_linked_exports(&p).unwrap();
    let items:Vec<_>=p.functions.iter().filter_map(|(id,f)|{
        if f.param_meta.first()?.name!=".0" {return None;}
        assert_eq!(f.param_meta.len(),1);
        assert_eq!(f.param_meta[0].kind,ParamKind::PositionalOnly);
        assert!(!f.param_meta[0].has_default);
        let block=&f.body.blocks[f.body.entry];
        let Statement::Assign{value:Rvalue::MakeGenerator{resume,frame,..},..}=block.stmts.last().unwrap()
        else {panic!("缺少真实生成器工厂")};
        assert_eq!(frame[4],Operand::Local(f.params[0]));
        Some((id,*resume))
    }).collect();
    assert_eq!(items.len(),2);
    let (a,b)=items[0];
    assert_ne!(b,items[1].1);
    let block=p.functions[a].body.entry;
    let arg=p.functions[a].params[0];
    let state=p.functions[a].module_state.unwrap();
    let env=p.functions[a].env.unwrap();
    let before=p.functions[a].body.blocks[block].stmts.clone();
    let meta=p.functions[a].param_meta.clone();
    for case in 0..7 {
        let mut changed=before.clone();
        let Statement::Assign{value:Rvalue::MakeGenerator{resume,frame,origin},..}=changed.last_mut().unwrap()
        else {panic!()};
        match case {
            0 => frame[4]=Operand::Local(state),
            1 => frame[4]=Operand::Local(env),
            2 => *resume=items[1].1,
            3 => *origin=Some(Operand::Local(state)),
            4 => p.functions[a].param_meta[0].name="x".into(),
            5 => p.functions[a].param_meta[0].has_default=true,
            _ => p.functions[a].param_meta[0].kind=ParamKind::PositionalOrKeyword,
        }
        p.functions[a].body.blocks[block].stmts=changed;
        assert!(validate_linked_exports(&p).is_err(),"篡改 {case} 未拒绝");
        p.functions[a].param_meta=meta.clone();
    }
    p.functions[a].body.blocks[block].stmts=before;
    validate_linked_exports(&p).unwrap();
    let start=p.functions[b].body.entry;
    let mut changed=p.functions[b].body.blocks[start].stmts.clone();
    let restore=changed.iter_mut().find(|s|matches!(s,Statement::Assign{dest,..} if *dest==arg)).unwrap();
    let Statement::Assign{value:Rvalue::Call{args,..},..}=restore else {panic!()};
    assert_eq!(args[1],Operand::Const(Constant::I64(4)));
    args[1]=Operand::Const(Constant::I64(5));
    p.functions[b].body.blocks[start].stmts=changed;
    assert!(validate_linked_exports(&p).is_err());
}
