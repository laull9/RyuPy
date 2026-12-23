//! Test-only: all negative results are requirements, not pre-existing pass claims.
//! Never run mutated code. No FQN/qualname matching and no production permission changes.
#![cfg(feature = "native-coroutines")]

use ryupy_mir::*;

fn module_info() -> ryupy_hir::ModuleInfo {
    ryupy_hir::ModuleInfo {
        instance_globals: true,
        instance_capabilities: ryupy_base::InstanceCapabilities {
            relative_from_import: true,
            ordinary_name_handlers: true,
            ..Default::default()
        },
        name: "pair".into(),
        file: "pair.py".into(),
        ..Default::default()
    }
}

#[test]
fn baseline_rejects_unowned_or_shadowed_factories() {
    for source in [
        "async def f(x):\n    return await x\n",
        "if True:\n    async def f(x):\n        return await x\n",
        "def outer():\n    async def f(x):\n        return await x\n    return f\n",
        "async def f():\n    yield 1\n",
        "async def f():\n    pass\nf = 3\n",
        "async def f():\n    pass\ndef f():\n    pass\n",
        "async def f():\n    pass\nfrom other import f\n",
        "async def f():\n    pass\ndel f\n",
        "@decorate\nasync def f():\n    pass\n",
        "class C:\n    async def method(self):\n        return super()\nasync def sibling():\n    pass\n",
    ] {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("pair.py", source);
        let (parsed, errors) = ryupy_syntax::parse(file, source);
        assert!(errors.is_empty(), "{source}: {errors:?}");
        let (_, errors) = ryupy_hir::lower_module(&parsed, &module_info(), source);
        for diagnostics in [errors, ryupy_hir::validate_instance_aot(&parsed)] {
            assert!(
                diagnostics.iter().any(|d| d.code == Some("E0100")
                    && d.message.contains("异步函数")),
                "{source}: {diagnostics:?}"
            );
        }
    }
}

// Use existing no-class-cell methods, not a fake permission for a top-level async def.
// Both methods have exactly the same frame shape and different bodies/return values.
fn pair(name: &str) -> (Program, UnitMeta, [(FnId, FnId); 2]) {
    let source = "class Pair:
    async def left(self, ticket):
        await ticket
        return 11

    async def right(self, ticket):
        await ticket
        return 22
";
    let mut db = ryupy_base::SourceDb::default();
    let mut info = module_info();
    info.name = name.into();
    info.file = format!("{name}.py");
    let file = db.add(info.file.as_str(), source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    let (hir, errors) = ryupy_hir::lower_module(&parsed, &info, source);
    assert!(errors.is_empty(), "{errors:?}");
    let (types, errors) = ryupy_ty::check_module(&hir);
    assert!(errors.is_empty(), "{errors:?}");
    let (mut program, exports, errors, origins) = trace_lowering::build_for_audit(&hir, &types);
    assert!(errors.is_empty(), "{errors:?}");
    source_provenance::require_program(&program).unwrap();
    let [a, b] = origins.generator_layouts.as_slice() else {
        panic!("expected exactly two lowering records")
    };
    let ids = [(a.factory, a.resume), (b.factory, b.resume)];
    assert_ne!(a.factory, b.factory);
    assert_ne!(a.resume, b.resume);
    assert_eq!(a.saved_locals.len(), b.saved_locals.len());
    passes::run_pipeline(&mut program, &passes::default_pipeline()).unwrap();
    source_provenance::require_program(&program).unwrap();
    for (factory, resume) in ids {
        let f = &program.functions[factory];
        assert_eq!(f.module_state_source, Some(InstanceStateSource::FunctionParameter));
        assert!(f.env.is_none() && f.dynamic_origin.is_some());
        assert!(source_provenance::for_function(&program.globals, factory).is_some());
        assert!(matches!(program.functions[resume].module_state_source,
            Some(InstanceStateSource::GeneratorFrame { .. })));
        let Rvalue::MakeGenerator { resume: actual, .. } = creation(&mut program, factory)
        else { unreachable!() };
        assert_eq!(*actual, resume);
    }
    assert_eq!(program.functions[a.factory].param_meta, program.functions[b.factory].param_meta);
    assert_eq!(program.functions[a.resume].module_state_source,
               program.functions[b.resume].module_state_source);
    assert!(exports.is_empty());
    let meta = UnitMeta {
        instance_capabilities: info.instance_capabilities,
        execution: ModuleExecutionKind::InstanceGlobals,
        environment_reason: "test-only remap".into(),
        location: Default::default(),
        file_backed_by_global: true,
        is_package: false,
        protected_exports: Vec::new(),
        name: name.into(),
        package: String::new(),
        file: info.file,
        exports,
    };
    (program, meta, ids)
}

fn creation(program: &mut Program, factory: FnId) -> &mut Rvalue {
    creation_in(&mut program.functions[factory])
}

fn creation_in(f: &mut Function) -> &mut Rvalue {
    let mut values = f.body.blocks.iter_mut().flat_map(|(_, b)| &mut b.stmts)
        .filter_map(|s| match s {
            Statement::Assign { value, .. } if matches!(value, Rvalue::MakeGenerator { .. }) => Some(value),
            _ => None,
        });
    let v = values.next().expect("no factory");
    assert!(values.next().is_none());
    v
}

#[test]
fn factory_anchors_control() {
    let _ = pair("pair");
}

#[test]
fn reject_factory_mutations_before_emission() {
    let mut missed = Vec::new();
    for mutation in ["source", "owner", "definition-context", "state", "resume",
                     "resume-swap", "argument", "wrapper"] {
        let (mut p, _, [(left, lr), (right, rr)]) = pair("pair");
        let f = &p.functions[left];
        let state = f.module_state.unwrap();
        let owner = f.dynamic_origin.unwrap().owner;
        assert_ne!(state, owner);
        let first = f.params[0];
        let second = f.params[1];
        let mut changed = 0;
        match mutation {
            "source" => {
                let source = source_provenance::for_function(&p.globals, left).unwrap();
                let GlobalStorage::CodeSource { functions, .. } = &mut p.globals[source].storage
                else { unreachable!() };
                for id in functions {
                    if *id == left {
                        *id = lr;
                        changed += 1;
                    }
                }
            }
            "definition-context" => {
                let entry = &mut p.functions[p.entry];
                let raw = Operand::Local(entry.module_state.unwrap());
                for (_, b) in entry.body.blocks.iter_mut() {
                    for s in &mut b.stmts {
                        if let Statement::Assign { value: Rvalue::MakeFunction {
                            func, instance_context: Some(context), ..
                        }, .. } = s && *func == left {
                            assert_ne!(*context, raw);
                            *context = raw.clone();
                            changed += 1;
                        }
                    }
                }
            }
            "owner" | "state" | "argument" => {
                let Rvalue::MakeGenerator { frame, origin, .. } = creation(&mut p, left)
                else { unreachable!() };
                if mutation == "owner" {
                    assert_eq!(*origin, Some(Operand::Local(owner)));
                    *origin = Some(Operand::Local(state));
                } else {
                    let (slot, wrong) = if mutation == "state" {
                        (state, owner)
                    } else {
                        (second, first)
                    };
                    let dest = &mut frame[slot.into_raw().into_u32() as usize + 4];
                    assert_eq!(*dest, Operand::Local(slot));
                    *dest = Operand::Local(wrong);
                }
                changed += 1;
            }
            "resume" | "resume-swap" => {
                for (factory, target) in [(left, rr), (right, lr)] {
                    let Rvalue::MakeGenerator { resume, .. } = creation(&mut p, factory)
                    else { unreachable!() };
                    assert_ne!(*resume, target);
                    *resume = target;
                    changed += 1;
                    if mutation == "resume" {
                        break;
                    }
                }
            }
            "wrapper" => {
                let body = &mut p.functions[left].body;
                for (_, b) in body.blocks.iter_mut() {
                    for s in &mut b.stmts {
                        if let Statement::Assign { value, .. } = s
                            && let Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::CoroutineCreate), args
                            } = value
                        {
                            assert_eq!(args.len(), 1);
                            *value = Rvalue::Use(args[0].clone());
                            changed += 1;
                        }
                    }
                }
            }
            _ => unreachable!(),
        }
        assert_eq!(changed, if mutation == "resume-swap" { 2 } else { 1 });
        match source_provenance::require_program(&p) {
            Ok(()) => missed.push(mutation),
            Err(errors) => eprintln!("{mutation} rejected: {errors:?}"),
        }
    }
    assert!(missed.is_empty(), "admission blocked: accepted mutations {missed:?}");
}


// MIR link-only fixture. The linker's entry index is just a remap input, not
// evidence that a driver's __main__ selection or an actual import is eligible.
fn remap() -> (LinkedProgram, [(FnId, FnId); 2]) {
    let (a, ma, [(fa, ra), _]) = pair("alpha");
    let (b, mb, [_, (fb, rb)]) = pair("beta");
    let ga = source_provenance::for_function(&a.globals, fa).unwrap();
    let gb = source_provenance::for_function(&b.globals, fb).unwrap();
    let (mut p, maps) = trace_lowering::link_for_audit(vec![(a, ma), (b, mb)], 0);
    source_provenance::require_linked(&p).unwrap();
    let ids = [
        (maps[0].functions[&fa], maps[0].functions[&ra]),
        (maps[1].functions[&fb], maps[1].functions[&rb]),
    ];
    let sources = [maps[0].globals[&ga], maps[1].globals[&gb]];
    assert_ne!(sources[0], sources[1]);
    for ((factory, target), source) in ids.into_iter().zip(sources) {
        assert_eq!(source_provenance::for_function(&p.globals, factory), Some(source));
        let Rvalue::MakeGenerator { resume, .. } = creation_in(&mut p.functions[factory])
        else { unreachable!() };
        assert_eq!(*resume, target);
    }
    (p, ids)
}

#[test]
fn remap_control() {
    let _ = remap();
}

#[test]
fn reject_linked_cross_module_resume_swap() {
    let (mut p, [(fa, ra), (fb, rb)]) = remap();
    assert_ne!(ra, rb);
    for (factory, target) in [(fa, rb), (fb, ra)] {
        let Rvalue::MakeGenerator { resume, .. } = creation_in(&mut p.functions[factory])
        else { unreachable!() };
        *resume = target;
    }
    source_provenance::require_linked(&p).expect_err("foreign resume survived link");
}

// Use production delayed splitting, not only the separate trace_lowering audit route.
fn delayed(source: &str) -> (Program, FnId, FnId) {
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("pair.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    let (hir, errors) = ryupy_hir::lower_module(&parsed, &module_info(), source);
    assert!(errors.is_empty(), "{errors:?}");
    let (types, errors) = ryupy_ty::check_module(&hir);
    assert!(errors.is_empty(), "{errors:?}");
    let (mut p, _, errors) = build_program(&hir, &types);
    assert!(errors.is_empty(), "{errors:?}");
    source_provenance::require_program(&p).unwrap();
    passes::run_pipeline(&mut p, &passes::default_pipeline()).unwrap();
    source_provenance::require_program(&p).unwrap();
    let mut edges = vec![];
    for (id, f) in p.functions.iter() {
        for (_, block) in f.body.blocks.iter() {
            for s in &block.stmts {
                if let Statement::Assign { value: Rvalue::MakeGenerator { resume, .. }, .. } = s {
                    assert!(matches!(p.functions[*resume].core, FunctionCore::InstanceResume(_)));
                    edges.push((id, *resume));
                }
            }
        }
    }
    let [(factory, resume)] = edges[..] else { panic!("unexpected edges: {edges:?}") };
    (p, factory, resume)
}

const PLAIN: &str = "def g(x):\n    yield x\n";
const METHOD: &str = "class C:\n    async def f(receiver, other):\n        await other\n        receiver = other\n        return super()\n";

#[test]
fn delayed_generator_and_class_cell_control() {
    for (source, wrapped) in [(PLAIN, false), (METHOD, true)] {
        let (p, factory, _) = delayed(source);
        let f = &p.functions[factory];
        let found = f.body.blocks[f.body.entry].stmts.iter().any(|s| matches!(s,
            Statement::Assign { value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::CoroutineCreate), .. }, .. }));
        assert_eq!(found, wrapped);
        assert_eq!(pretty::dump(&p).contains("instance.zero_call"), wrapped);
    }
}

fn rejected_role(errors: Result<(), Vec<String>>) {
    let errors = errors.expect_err("forged role or publication was accepted");
    assert!(errors.iter().any(|e| e.contains("实例恢复") || e.contains("实例工厂")), "{errors:?}");
}

#[test]
fn reject_lost_stolen_and_swapped_roles() {
    for mode in ["erase", "copy", "concerted"] {
        let (mut p, _, [(a, ra), (b, rb)]) = pair("pair");
        let first = p.functions[ra].core;
        let second = p.functions[rb].core;
        assert_ne!(first, second);
        p.functions[ra].core = if mode == "erase" { FunctionCore::Ordinary } else { second };
        if mode == "concerted" {
            p.functions[rb].core = first;
            for (factory, target) in [(a, rb), (b, ra)] {
                let Rvalue::MakeGenerator { resume, .. } = creation(&mut p, factory)
                else { unreachable!() };
                *resume = target;
            }
        }
        rejected_role(source_provenance::require_program(&p));
    }
    let (mut linked, [(a, _), (b, _)]) = remap();
    let sa = linked.functions[a].signature_global;
    let sb = linked.functions[b].signature_global;
    assert_ne!(sa, sb);
    linked.functions[a].signature_global = sb;
    linked.functions[b].signature_global = sa;
    rejected_role(source_provenance::require_linked(&linked));
}

#[test]
fn reject_wrong_or_unused_wrapper_and_generator_upgrade() {
    for mode in ["wrong", "decoy", "upgrade"] {
        let (mut p, factory, _) = delayed(if mode == "upgrade" { PLAIN } else { METHOD });
        let body = &mut p.functions[factory].body;
        let block = &mut body.blocks[body.entry];
        if mode == "upgrade" {
            let Terminator::Return(Some(raw)) = &block.terminator else { unreachable!() };
            let dest = body.locals.alloc(LocalDecl { ty: MirType::Dynamic, name: None, is_cell: false });
            block.stmts.push(Statement::Assign {
                dest,
                value: Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::CoroutineCreate),
                    args: vec![raw.clone()],
                },
            });
            block.terminator = Terminator::Return(Some(Operand::Local(dest)));
        } else {
            let Some(Statement::Assign {
                value: Rvalue::Call { callee: Callee::Runtime(op), args }, ..
            }) = block.stmts.last_mut() else { unreachable!() };
            assert_eq!(*op, RuntimeFn::CoroutineCreate);
            if mode == "wrong" {
                *op = RuntimeFn::AsyncGeneratorCreate;
            } else {
                block.terminator = Terminator::Return(Some(args[0].clone()));
            }
        }
        rejected_role(source_provenance::require_program(&p));
    }
}

#[test]
fn instance_async_generators_remain_rejected() {
    let source = "class C:\n    async def stream(self):\n        yield self\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("pair.py", source);
    let (parsed, errors) = ryupy_syntax::parse(file, source);
    assert!(errors.is_empty(), "{errors:?}");
    let (_, errors) = ryupy_hir::lower_module(&parsed, &module_info(), source);
    assert!(errors.iter().any(|e| e.code == Some("E0100")
        && e.message == "异步生成器尚未接入原生协程候选"), "{errors:?}");
}

#[test]
fn reject_linked_alternate_callers_and_double_erasure() {
    for mode in ["erase-both", "erase-all", "ordinary-call", "make-function"] {
        let (mut p, [(factory, resume), _]) = remap();
        if mode.starts_with("erase") {
            let f = &mut p.functions[resume];
            f.core = FunctionCore::Ordinary;
            f.module_state_source = None;
            f.module_state = None;
            if mode == "erase-all" {
                p.functions[factory].module_state = None;
                p.functions[factory].module_state_source = None;
            }
        } else {
            let init = p.modules[p.entry].init;
            let body = &mut p.functions[init].body;
            let dest = body.locals.alloc(LocalDecl { name: None, ty: MirType::Dynamic, is_cell: false });
            let value = if mode == "ordinary-call" {
                Rvalue::Call {
                    callee: Callee::Fn(resume),
                    args: vec![Operand::Const(Constant::None)],
                }
            } else {
                Rvalue::MakeFunction {
                    func: resume,
                    env: vec![],
                    instance_context: None,
                    defaults: vec![],
                }
            };
            body.blocks[body.entry].stmts.push(Statement::Assign { dest, value });
        }
        assert_ne!(factory, resume);
        rejected_role(source_provenance::require_linked(&p));
    }
}

#[test]
fn reject_linked_slot_rewrites_and_header_drift() {
    for mode in ["position", "joint", "owner-type", "state-type", "slot", "restore", "pc", "pc-type", "input", "throws", "pending"] {
        let (mut p, [(id, resume), _]) = remap();
        let f = &mut p.functions[id];
        let owner = f.dynamic_origin.unwrap().owner;
        let state = f.module_state.unwrap();
        match mode {
            "position" => f.params.swap(0, 1),
            "joint" => {
                let n = f.params.len();
                f.params.swap(n - 2, n - 1);
                f.module_state = Some(owner);
                f.dynamic_origin.as_mut().unwrap().owner = state;
                let Rvalue::MakeGenerator { origin, .. } = creation_in(f) else { unreachable!() };
                *origin = Some(Operand::Local(state));
                let r = &mut p.functions[resume];
                r.module_state = Some(owner);
                let Some(InstanceStateSource::GeneratorFrame { slot, .. }) = &mut r.module_state_source
                else { unreachable!() };
                *slot = owner.into_raw().into_u32() as usize + 4;
            }
            "owner-type" => f.body.locals[owner].ty = MirType::I64,
            "state-type" => p.functions[resume].body.locals[state].ty = MirType::I64,
            "slot" => {
                let Some(InstanceStateSource::GeneratorFrame { slot, .. }) =
                    &mut p.functions[resume].module_state_source else { unreachable!() };
                *slot += 1;
            }
            "restore" => {
                let body = &mut p.functions[resume].body;
                let mut changed = 0;
                for s in &mut body.blocks[body.entry].stmts {
                    if let Statement::Assign {
                        dest, value: Rvalue::Call { callee: Callee::Runtime(RuntimeFn::ArrayGet), args }
                    } = s && *dest == owner {
                        args[1] = Operand::Const(Constant::I64(0));
                        changed += 1;
                    }
                }
                assert_eq!(changed, 1);
            }
            "pc" | "pc-type" => {
                let Rvalue::MakeGenerator { frame, .. } = creation_in(f) else { unreachable!() };
                let Operand::Local(pc) = frame[0].clone() else { unreachable!() };
                if mode == "pc-type" {
                    f.body.locals[pc].ty = MirType::I64;
                    rejected_role(source_provenance::require_linked(&p));
                    continue;
                }
                let mut changed = 0;
                for s in &mut f.body.blocks[f.body.entry].stmts {
                    if let Statement::Assign { dest, value: Rvalue::Box { value, .. } } = s
                        && *dest == pc
                    {
                        *value = Operand::Const(Constant::I64(-1));
                        changed += 1;
                    }
                }
                assert_eq!(changed, 1);
            }
            _ => {
                let Rvalue::MakeGenerator { frame, .. } = creation_in(f) else { unreachable!() };
                let slot = match mode { "input" => 1, "throws" => 2, "pending" => 3, _ => unreachable!() };
                frame[slot] = Operand::Local(owner);
            }
        }
        rejected_role(source_provenance::require_linked(&p));
    }
    let (mut p, id, _) = delayed(METHOD);
    let f = &mut p.functions[id];
    assert!(f.env.is_some());
    let arg = f.params[0];
    f.env = Some(arg);
    f.params[f.param_meta.len()] = arg;
    rejected_role(source_provenance::require_program(&p));
}
