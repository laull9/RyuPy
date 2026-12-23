//! 用真正的导入图和 MIR 验证默认原生类图的归属、顺序与边界，不把名字相同当成对象相同。
use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
use std::collections::BTreeSet;

fn proof_for(nodes: &str, tail: &str, aot: bool) -> anyhow::Result<BTreeSet<String>> {
    let temp = crate::test_temp::Root::new("linked-dag");
    std::fs::write(temp.join("base.py"), nodes)?;
    std::fs::write(temp.join("leaf.py"), tail)?;
    std::fs::write(temp.join("entry.py"), "import leaf\n")?;
    let mut session = crate::Session::default();
    let (linked, _, _) =
        crate::compile_linked_locations(&mut session, &temp.join("entry.py"), &[], aot, None, aot)?;
    let mut result = BTreeSet::new();
    for (_, m) in linked.modules.iter() {
        for (_, block) in linked.functions[m.init].body.blocks.iter() {
            for statement in &block.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                            args,
                        },
                    ..
                } = statement
                    && let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(bases),
                        Operand::Const(Constant::Str(plan)),
                    ] = args.as_slice()
                    && let Some(edges) = plan.strip_prefix("@linked:@live:")
                {
                    assert_eq!(
                        edges.split(',').next(),
                        Some(format!("{}#{name}", m.name).as_str())
                    );
                    assert_eq!(bases.len(), edges.matches(',').count());
                    assert!(result.insert(edges.to_owned()));
                }
            }
        }
    }
    Ok(result)
}

#[test]
fn three_local_roots_a_cross_module_single_child_and_unrelated_classes() {
    let nodes = "class A: pass\nclass B: pass\nclass C: pass\nclass Spare: pass\nclass Trio(C,A,B): pass\nclass Nested(Trio): pass\n";
    let tail = "from base import Trio as T\nclass Desc(T): pass\nclass Unrelated: pass\n";
    let refs = [
        "base#A",
        "base#B",
        "base#C",
        "base#Trio,base#C,base#A,base#B",
        "base#Nested,base#Trio",
        "leaf#Desc,base#Trio",
    ];
    assert_eq!(
        proof_for(nodes, tail, true).unwrap(),
        refs.map(str::to_owned).into_iter().collect()
    );
    assert!(proof_for(nodes, tail, false).unwrap().is_empty());
}

#[test]
fn unproved_decorated_keyword_and_special_roots_fail_closed() {
    for class in [
        "def wrap(c): return c\n@wrap\nclass A: pass\n",
        "class A(list): pass\n",
        "class A:\n    __slots__=('cell',)\n",
        "def make(): return object\nA=make()\n",
        "class A:\n    def __init_subclass__(cls): pass\n",
    ] {
        assert!(
            proof_for(
                &format!("{class}class B: pass\n"),
                "from base import A,B\nclass Mix(A,B): pass\n",
                true
            )
            .is_err(),
            "{class}"
        );
    }
}
