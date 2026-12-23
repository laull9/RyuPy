#[test]
fn pair_flow_real_link_and_mutants() {
    use ryupy_mir::{Callee, Constant as K, Operand as O, RuntimeFn as F, Rvalue as R, Statement as S, Terminator as T, MirType as Ty};
    let t = Tree::new();
    std::fs::create_dir(t.0.join("store")).unwrap();
    t.write("main.py","import store\nprint(store._u)\n");
    t.write("store/__init__.py","from .pubs import _u, _v\nfrom .prior import *\nfrom .pubs import *\n");
    t.write("store/pubs.py", "from .prior import mark, _token\n_u=[]\n_v=[]\nfooter=9223372036854775807\n");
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
        let code = ryupy_mir::source_provenance::for_function(&p.globals, init).unwrap();
        let foreign = ryupy_mir::source_provenance::for_function(&p.globals, p.modules[p.entry].init).unwrap();
        assert_ne!(foreign, code);
        let suffix: &[(&str, Option<i64>)] = if stars.is_empty() {
            &[("_u", None), ("_v", None), ("footer", Some(i64::MAX))]
        } else { &[] };
        let f = &mut p.functions[init];
        let check = |f:&ryupy_mir::Function| crate::legacy_star::pair_path(f,code,target,src,&names.map(str::to_owned),&stars,suffix).is_ok();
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
        let T::Goto(exit) = original.terminator.clone() else { panic!("entry edge") };
        let end = f.body.blocks[exit].clone();
        let state = f.module_state.unwrap();
        let S::Assign { dest: depth, .. } = &original.stmts[1] else { panic!("depth") };
        for n in 0..16 {
            match n {
                0 => f.body.entry = exit,
                1 => f.body.blocks[entry].terminator = T::Goto(entry),
                2 => f.body.blocks[entry].terminator = T::Branch {
                    cond: O::Const(K::Bool(true)), then_: exit, else_: exit,
                },
                3 => f.body.blocks[exit].terminator = T::Return(Some(O::Const(K::None))),
                4 => f.body.blocks[exit].terminator = T::Goto(entry),
                5 => f.body.blocks[exit].stmts.clear(),
                6 => f.body.blocks[exit].stmts.push(end.stmts[0].clone()),
                7 => {
                    let S::Eval(R::Call { args, .. }) = &mut f.body.blocks[exit].stmts[0] else { panic!() };
                    args[0] = O::Local(state);
                }
                8 => f.body.locals[*depth].ty = Ty::Dynamic,
                9 => {
                    let moved = f.body.blocks[entry].stmts.remove(i+4);
                    f.body.blocks[exit].stmts.insert(0,moved);
                }
                10 => {
                    let S::Assign { value: R::Call { args, .. }, .. } = &mut f.body.blocks[entry].stmts[0]
                        else { panic!() };
                    args[0] = O::Global(foreign);
                }
                11 => {
                    let S::Assign { value: R::Call { args, .. }, .. } = &mut f.body.blocks[entry].stmts[1]
                        else { panic!() };
                    args[2] = O::Local(state);
                }
                12 | 13 => f.body.blocks[entry].stmts.insert(2,original.stmts[n-12].clone()),
                14 => f.body.blocks[entry].stmts.push(S::Assign {
                    dest: *depth, value: R::Use(O::Const(K::I64(0))),
                }),
                _ => f.body.blocks[entry].stmts.push(end.stmts[0].clone()),
            }
            assert!(!check(f), "control mutation {n}");
            f.body.entry = entry;
            f.body.blocks[entry] = original.clone();
            f.body.blocks[exit] = end.clone();
            f.body.locals[*depth].ty = Ty::I64;
            assert!(check(f));
        }
        if !suffix.is_empty() {
            let first = i + 6;
            let last = original.stmts.len() - 2;
            for n in 0..5 {
                let b = &mut f.body.blocks[entry].stmts;
                match n {
                    0 | 1 => {
                        let S::Assign { value: R::CallWithArgs { callee: F::MakeList, prefix, args }, .. } =
                            &mut b[first] else { panic!("expected empty list") };
                        if n == 0 { prefix.push(O::Local(state)); } else { args.push(O::Local(state)); }
                    }
                    2 => {
                        let S::Assign { value: R::Box { from: Ty::I64, value: O::Const(K::I64(v)) }, .. } =
                            &mut b[last] else { panic!("expected boxed int") };
                        assert_eq!(*v, i64::MAX);
                        *v -= 1;
                    }
                    3 => b.swap(first+1,first+4),
                    _ => {
                        let S::Eval(R::Call { args, .. }) = &mut b[first+1] else { panic!() };
                        args[1] = O::Const(K::Str(names[0].into()));
                    }
                }
                assert!(!check(f), "literal mutation {n}");
                f.body.blocks[entry] = original.clone();
                assert!(check(f));
            }
        }
    }
    // 以解析器的精确整数边界为准，不允许截断、溢出或有计算效果的后缀。
    let values = "v=0\nv=9223372036854775807\nv=9223372036854775808\nv=[0]\nv=1+1\n";
    let file = ryupy_base::SourceDb::default().add("bounds.py", values);
    let (ast, errors) = ryupy_syntax::parse(file, values);
    assert!(errors.is_empty());
    let rows: Vec<_> = ast.module.body.iter().map(crate::legacy_star::pair_literal).collect();
    assert_eq!(rows, vec![Some(("v", Some(0))), Some(("v", Some(i64::MAX))), None, None, None]);
    println!("pair: exact two-block control; 32 CFG/frame + 5 literal mutations refused; empty MakeList and boxed i64 verified");
    println!("pair: two linked imports; 16 flow mutations refused");
}
