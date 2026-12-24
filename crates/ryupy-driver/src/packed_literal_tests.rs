//! Actual source-derived linked plans, including conservative invalidation of precise uses.
use super::*;
use ryupy_mir::{Constant, MirType, Operand, Rvalue, Statement};

fn compile(text: &str) -> ryupy_mir::LinkedProgram {
    let root = crate::test_temp::Root::new("packed-literal-source");
    let entry = root.join("main.py");
    std::fs::write(&entry, text).unwrap();
    let mut session = Session::default();
    let (linked, _, _) = crate::compile_linked(&mut session, &entry, &[], true, None).unwrap();
    linked
}

fn emit(p: &ryupy_mir::LinkedProgram) -> (String, usize) {
    let options = ryupy_codegen_cil::EmitOptions {
        assembly_name: "packed_test".into(),
        entry_source_path: None,
    };
    let (_, receipt, count) =
        ryupy_codegen_cil::emit_source_assembly_with_packed_report(p, &options).unwrap();
    (receipt, count)
}

fn ints(n: usize) -> String {
    (1000..1000 + n)
        .map(|v| v.to_string())
        .collect::<Vec<_>>()
        .join(",")
}

#[test]
fn packed_literal_source_root_keeps_shared_literal_key_and_packs_only_private_values() {
    let p = compile(&format!("TABLE = ({})\nprint(TABLE[0], 1000)\n", ints(64)));
    let (receipt, n) = emit(&p);
    assert_eq!(n, 1, "{receipt}");
    assert!(
        receipt
            .lines()
            .any(|l| l.starts_with("KEY ") && l.ends_with(" 1000 shared")),
        "{receipt}"
    );
    assert!(
        receipt
            .lines()
            .any(|l| l.starts_with("KEY ") && l.ends_with(" 1001 packed-only")),
        "{receipt}"
    );
}

#[test]
fn packed_literal_source_refuses_dynamic_shared_protected_and_inspect() {
    for src in [
        format!(
            "def touch():\n    return 9999\nTABLE=({},touch())\nprint(len(TABLE))\n",
            ints(64)
        ),
        format!(
            "INNER=(1000,1001)\nTABLE=({})\nprint(TABLE[0] is TABLE[1])\n",
            vec!["INNER"; 64].join(",")
        ),
        format!(
            "try:\n    TABLE=({})\nexcept ValueError:\n    TABLE=()\nprint(len(TABLE))\n",
            ints(64)
        ),
        format!("import inspect\nTABLE=({})\nprint(len(TABLE))\n", ints(64)),
        format!("TABLE=({})\nprint(len(TABLE))\n", ints(8193)),
    ] {
        let p = compile(&src);
        let (receipt, n) = emit(&p);
        assert_eq!(n, 0, "{receipt}");
        assert!(receipt.contains("status=ordinary"));
    }
}

#[test]
fn packed_literal_actual_site_mutation_refuses_extra_use_duplicate_def_and_line() {
    let src = format!("TABLE=({})\nprint(len(TABLE))\n", ints(64));
    for mutation in ["escaped", "duplicate", "line"] {
        let mut p = compile(&src);
        assert_eq!(emit(&p).1, 1);
        let fid = p.modules[p.entry].init;
        let global = p.modules[p.entry]
            .exports
            .iter()
            .find(|x| x.name == "TABLE")
            .unwrap()
            .value;
        let f = &mut p.functions[fid];
        let block = f.body.entry;
        let stmts = &mut f.body.blocks[block].stmts;
        let (pos, dest) = stmts
            .iter()
            .enumerate()
            .find_map(|(i, st)| match st {
                Statement::Assign {
                    dest,
                    value:
                        Rvalue::Box {
                            value: Operand::Const(Constant::I64(1000)),
                            from: MirType::I64,
                        },
                } => Some((i, *dest)),
                _ => None,
            })
            .unwrap();
        let injected = match mutation {
            "line" => Statement::Line(99),
            "duplicate" => stmts[pos].clone(),
            "escaped" => Statement::SetGlobal {
                dest: global,
                value: Operand::Local(dest),
            },
            _ => unreachable!(),
        };
        stmts.insert(pos + 1, injected);
        assert_eq!(emit(&p).1, 0, "mutation={mutation}");
    }
}
