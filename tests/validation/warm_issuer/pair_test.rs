#[test]
fn pair_flow_real_link_and_mutants() {
    use ryupy_mir::{Callee, Constant as K, Operand as O, RuntimeFn as F, Rvalue as R, Statement as S};
    let t = Tree::new();
    std::fs::create_dir(t.0.join("store")).unwrap();
    t.write("main.py","import store\nprint(store._u)\n");
    t.write("store/__init__.py","from .pubs import _u, _v\nfrom .prior import *\nfrom .pubs import *\n");
    t.write("store/pubs.py", "from .prior import mark, _token\n_u=[]\n_v=[]\n");
    t.write("store/prior.py", "mark=[]\n_token=[]\n");
    let mut session=Session {
        instance_modules: vec!["store".into()],
        experimental_package_globals: true,
        experimental_instance_star_plan: Some(vec!["store.prior".into(),"store.pubs".into()]),
        ..Default::default()
    };
    let (mut p,_,_) = compile_linked(&mut session, &t.0.join("main.py"), &[], false, None).unwrap();
    assert!(p.ordered_parent_read.is_none());
    for (target, src, names, stars) in [
        ("store","store.pubs",["_u","_v"],vec!["store.prior","store.pubs"]),
        ("store.pubs","store.prior",["mark","_token"],vec![]),
    ] {
        let init = p.modules.iter().find(|(_,m)|m.name==target).unwrap().1.init;
        let f = &mut p.functions[init];
        let check = |f:&ryupy_mir::Function| crate::legacy_star::pair_path(f,target,src,&names.map(str::to_owned),&stars);
        assert!(check(f));
        let entry=f.body.entry;
        let original=f.body.blocks[entry].clone();
        let i=original.stmts.iter().position(|s|matches!(s,S::Assign { value:R::Call {
            callee:Callee::Runtime(F::InstanceRelativeImport), .. }, .. })).unwrap();
        for n in 0..8 {
            let b=&mut f.body.blocks[entry].stmts;
            match n {
                0 => b.swap(i+1,i+2),
                1 => {b.remove(i+4);}
                2 => b.insert(i+2,original.stmts[i+2].clone()),
                3 => b.swap(i+1,i+3),
                4 => if let S::Assign {value:R::Call {args,..},..}=&mut b[i+3] {
                    args[1]=O::Local(f.module_state.unwrap());
                },
                5 => if let S::Eval(R::Call {args,..})=&mut b[i+4] {
                    args[2]=O::Local(f.module_state.unwrap());
                },
                6 => if let S::Assign {value:R::Call {args,..},..}=&mut b[i] {
                    args[1]=O::Const(K::Str("other".into()));
                },
                _ => if let S::Assign {value:R::Call {args,..},..}=&mut b[i] {
                    let O::Array(keys)=&mut args[3] else {panic!()};
                    keys.reverse();
                },
            }
            assert!(!check(f),"{target} mutation {n}");
            f.body.blocks[entry]=original.clone();
        }
    }
    println!("pair: two linked imports; 16 flow mutations refused");
}
