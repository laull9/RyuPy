//! 定义来源不随链接符号或生成器恢复函数变名，签名/源行号的非法组合必须报错。
use crate::*;
use la_arena::Arena;

fn program() -> Program {
    let mut globals = Arena::default();
    let signature = globals.alloc(GlobalDecl {
        storage: crate::GlobalStorage::LegacyStatic,
        name: "signature".into(),
        ty: MirType::Dynamic,
    });
    let mut blocks = Arena::default();
    let entry = blocks.alloc(BasicBlock {
        stmts: vec![],
        terminator: Terminator::Return(Some(Operand::Const(Constant::None))),
    });
    let mut functions = Arena::default();
    let entry = functions.alloc(Function {
        core: Default::default(),
        is_comprehension: false,
        module_state: None,
        instance_capabilities: Default::default(),
        module_state_source: None,
        definition: Some(DefinitionInfo {
            forward_code: 0,
            lexical_qualname: "Owner.factory.<locals>.child".into(),
            firstlineno: 37,
            closure_names: None,
            owned_closure_names: None,
            introspection_kind: None,
        }),
        name: "child".into(),
        codegen_name: "internal_symbol".into(),
        source_file: "definition.py".into(),
        params: vec![],
        ret: MirType::Dynamic,
        body: Body {
            direct_globals_contracts: Vec::new(),
            source_handler_contracts: Vec::new(),
            locals: Arena::default(),
            blocks,
            entry,
            regions: vec![],
        },
        param_meta: vec![],
        function_global: None,
        specialization_identity_global: None,
        defaults_global: None,
        signature_global: Some(signature),
        env: None,
        dynamic_origin: None,
    });
    Program {
        functions,
        globals,
        classes: Arena::default(),
        entry,
        source_name: "definition.py".into(),
    }
}

#[test]
fn function_definition_link_preserves_python_source_without_prefix() {
    let program = program();
    let meta = UnitMeta {
        instance_capabilities: Default::default(),
        execution: crate::ModuleExecutionKind::LegacySingleton,
        environment_reason: "existing-contract".into(),
        location: Default::default(),
        file_backed_by_global: false,
        is_package: false,
        protected_exports: vec![],
        name: "module".into(),
        package: String::new(),
        file: "definition.py".into(),
        exports: vec![],
    };
    let linked = link(vec![(program, meta)], 0);
    let function = &linked.functions[linked.modules[linked.entry].init];
    assert_eq!(function.codegen_name, "m0_internal_symbol");
    assert_eq!(
        function.definition.as_ref().unwrap(),
        &DefinitionInfo {
            forward_code: 0,
            lexical_qualname: "Owner.factory.<locals>.child".into(),
            firstlineno: 37,
            closure_names: None,
            owned_closure_names: None,
            introspection_kind: None,
        }
    );
}

#[test]
fn function_definition_generator_keeps_source_on_factory_only() {
    let mut program = program();
    let id = program.entry;
    let function = &mut program.functions[id];
    let resume = function.body.blocks.alloc(BasicBlock {
        stmts: vec![],
        terminator: Terminator::Return(Some(Operand::Const(Constant::None))),
    });
    function.body.blocks[function.body.entry].terminator = Terminator::Suspend {
        value: Operand::Const(Constant::None),
        input: None,
        delegated: false,
        resume,
    };
    crate::generators::lower(&mut program, &[id], &Default::default());
    crate::validate::validate(&program).unwrap();
    assert_eq!(
        program.functions[id]
            .definition
            .as_ref()
            .unwrap()
            .firstlineno,
        37
    );
    assert_eq!(program.functions.len(), 2);
    for (other, function) in program.functions.iter() {
        if other != id {
            assert!(function.definition.is_none());
            assert!(function.signature_global.is_none());
        }
    }
}

#[test]
fn function_definition_rejects_missing_signature_and_zero_line() {
    for missing in [false, true] {
        let mut program = program();
        let function = &mut program.functions[program.entry];
        if missing {
            function.signature_global = None;
        } else {
            function.definition.as_mut().unwrap().firstlineno = 0;
        }
        assert!(
            crate::validate::validate(&program)
                .unwrap_err()
                .iter()
                .any(|e| e.contains("定义来源"))
        );
    }
}

#[test]
fn function_definition_rejects_signature_shared_by_distinct_definitions() {
    let other_program = program();
    let mut program = program();
    let other = other_program.functions.into_iter().next().unwrap().1;
    program.functions.alloc(other);
    assert!(
        crate::validate::validate(&program)
            .unwrap_err()
            .iter()
            .any(|e| e.contains("定义签名被重复使用"))
    );
}

#[test]
fn ordinary_closure_receipt_matches_real_env_order_and_refuses_permutation() {
    let src =
        "def factory():\n z='Z'\n a='A'\n def read(): return z,a\n return read\nf=factory()\n";
    let mut db = ryupy_base::SourceDb::default();
    let file = db.add("cell.py", src);
    let (parsed, errors) = ryupy_syntax::parse(file, src);
    with_no_errors(&errors);
    let info = ryupy_hir::ModuleInfo {
        name: "__main__".into(),
        ..Default::default()
    };
    let (hir, errors) = ryupy_hir::lower_module(&parsed, &info, src);
    with_no_errors(&errors);
    let (types, errors) = ryupy_ty::check_module(&hir);
    with_no_errors(&errors);
    let (mut program, _, errors) = build_program(&hir, &types);
    with_no_errors(&errors);
    let (id, read) = program
        .functions
        .iter()
        .find(|(_, f)| f.name == "read")
        .unwrap();
    let names = read
        .definition
        .as_ref()
        .unwrap()
        .closure_names
        .as_ref()
        .unwrap();
    assert_eq!(names, &["z", "a"]);
    assert!(validate::validate(&program).is_ok());
    program.functions[id]
        .definition
        .as_mut()
        .unwrap()
        .closure_names
        .as_mut()
        .unwrap()
        .swap(0, 1);
    let errors = validate::validate(&program).unwrap_err();
    assert!(
        errors.iter().any(|e| e.contains("原始自由变量访问")),
        "{errors:?}"
    );
}
fn with_no_errors(errors: &[ryupy_base::Diagnostic]) {
    assert!(errors.is_empty(), "{errors:?}");
}

#[test]
fn instance_cell_layout_cannot_be_borrowed_by_legacy_or_unsourced_definition() {
    let mut program = program();
    program.functions[program.entry]
        .definition
        .as_mut()
        .unwrap()
        .owned_closure_names = Some(Vec::new());
    assert!(
        crate::validate::validate(&program)
            .unwrap_err()
            .iter()
            .any(|e| e.contains("实例公开cell"))
    );
}
