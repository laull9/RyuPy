use ryupy_mir::{Callee,Constant,Operand,RuntimeFn,Rvalue,Statement};
use std::path::PathBuf;
#[test]
fn actual_product_grouped_authority_mutations(){
    let root=PathBuf::from(std::env::var_os("RYUPY_PACKAGE_EFFECTS_ROOT").expect("actual locked fixture"));
    let case=root.join("cases/wcwidth");let entry=case.join(std::fs::read_to_string(case.join("entry.txt")).unwrap().trim());
    let mut session=crate::Session{experimental_closed_native_package_registration:true,module_environment_policy:crate::ModuleEnvironmentPolicy::CatalogOnly,..Default::default()};
    let (mut linked,_,_)=crate::compile_linked_locations(&mut session,&entry,&[],true,None,true).unwrap();
    let plan=linked.native_modules.closed_registration.clone().expect("actual new profile plan");
    assert_eq!(plan.registrar_set().mask(),3233);
    assert!(plan.package().unwrap().absent().contains("backports"));
    plan.validate(&linked).unwrap();
    let main=linked.modules[linked.entry].init;
    let fn_body=&linked.functions[main].body;
    let (bid,pos)=fn_body.blocks.iter().find_map(|(bid,b)|b.stmts.iter().enumerate().find_map(|(i,s)|match s{
        Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::WriteObject),args})|Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::WriteObject),args},..} if !args.is_empty()=>Some((bid,i)),_=>None})).unwrap();
    let old=fn_body.blocks[bid].stmts[pos].clone();
    let (marker_pos,marker_local)=fn_body.blocks[fn_body.entry].stmts.iter().enumerate().find_map(|(i,s)|match s{
        Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),..}}=>Some((i,*dest)),_=>None}).unwrap();
    let sys_slot=linked.modules.iter().find_map(|(_,m)|m.exports.iter().find(|e|e.name=="sys").map(|e|e.value)).expect("actual sys publication");
    let loader_slot=linked.modules[linked.entry].exports.iter().find(|e|e.name=="__loader__").unwrap().value;
    let strval=|s:&str|Operand::Const(Constant::Str(s.into()));
    let call=|fn_id,args|Statement::Eval(Rvalue::Call{callee:Callee::Runtime(fn_id),args});
    let ordinary=|v|{let mut s=old.clone();match &mut s{Statement::Eval(Rvalue::Call{args,..})|Statement::Assign{value:Rvalue::Call{args,..},..}=>*args.last_mut().unwrap()=v,_=>unreachable!()}s};
    let controls=[
        ("actual-sys-modules",call(RuntimeFn::DynGetAttr,vec![Operand::Global(sys_slot),strval("modules")])),
        ("actual-module-container",Statement::Eval(Rvalue::CallWithArgs{callee:RuntimeFn::MakeTuple,prefix:vec![],args:vec![Operand::Global(sys_slot)]})),
        ("actual-dynamic-reflection",call(RuntimeFn::DynBuiltin,vec![strval("getattr"),Operand::Array(vec![Operand::Global(sys_slot),strval("modules")]),Operand::Array(vec![]),Operand::Array(vec![])])),
        ("actual-metadata-read-escape",ordinary(Operand::Global(loader_slot))),
        ("actual-metadata-rebind",Statement::SetGlobal{dest:loader_slot,value:strval("own-rebind")}),
        ("actual-trace-context-escape",ordinary(Operand::Local(marker_local))),
        ("actual-added-static-import",call(RuntimeFn::ImportModule,vec![strval("os")])),
    ];
    for (name,mutation) in controls{
        linked.functions[main].body.blocks[bid].stmts[pos]=mutation;
        let error=plan.validate(&linked).expect_err("actual mutated authority unexpectedly admitted");
        println!("ACTUAL_PRODUCT_AUTHORITY_MUTATION {name} {error}");
        linked.functions[main].body.blocks[bid].stmts[pos]=old.clone();
        plan.validate(&linked).unwrap();
    }
    let entry_block=linked.functions[main].body.entry;
    let saved=linked.functions[main].body.blocks[entry_block].stmts[marker_pos].clone();
    let other=linked.globals.iter().find_map(|(id,g)|match &g.storage{ryupy_mir::GlobalStorage::CodeSource{entry,..} if *entry!=main=>Some(id),_=>None}).unwrap();
    if let Statement::Assign{value:Rvalue::Call{args,..},..}=&mut linked.functions[main].body.blocks[entry_block].stmts[marker_pos]{args[0]=Operand::Global(other);}
    assert!(plan.validate(&linked).is_err());
    linked.functions[main].body.blocks[entry_block].stmts[marker_pos]=saved;
    plan.validate(&linked).unwrap();
    println!("ACTUAL_PACKAGE_PLAN_MUTATIONS_COMPLETE");
}
