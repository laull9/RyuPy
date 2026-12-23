//! 编译期闭图：四个不同源码单元，两个稳定导入的普通单基共同指向同一根。
use std::collections::BTreeMap;
#[cfg(feature = "native-linked-diamond")]
type Key = (String, String);
type Plans = BTreeMap<String, BTreeMap<String, String>>;

pub(crate) fn plan<'a>(sources: impl Iterator<Item = &'a crate::modules::SourceModule>) -> Plans {
    let mut selected = Plans::new();
    #[cfg(feature = "native-linked-diamond")]
    let mut nodes: BTreeMap<Key, Vec<Key>> = BTreeMap::new();
    for source in sources {
        if source.candidate || !source.parse_diagnostics.is_empty() {
            continue;
        }
        #[cfg(feature = "native-declared-slots")]
        for (name, base) in
            ryupy_hir::declared_slot_candidates(&source.package, &source.parsed.module.body)
        {
            let mut proof = format!("@slots:{name}");
            if let Some(base) = base {
                proof.push(',');
                proof.push_str(&base);
            }
            selected
                .entry(source.name.clone())
                .or_default()
                .insert(name, proof);
        }
        #[cfg(feature = "native-linked-diamond")]
        if source.name == "__main__" {
            continue;
        }
        #[cfg(feature = "native-linked-diamond")]
        for (name, parents) in
            ryupy_hir::linked_ordinary_candidates(&source.package, &source.parsed.module.body)
        {
            if nodes.insert((source.name.clone(), name), parents).is_some() {
                return Plans::new();
            }
        }
    }
    #[cfg(feature = "native-linked-diamond")]
    for (child, names) in &nodes {
        let [left, right] = names.as_slice() else {
            continue;
        };
        let Some([root]) = nodes.get(left).map(Vec::as_slice) else {
            continue;
        };
        if nodes.get(right).map(Vec::as_slice) != Some(std::slice::from_ref(root))
            || !nodes.get(root).is_some_and(Vec::is_empty)
        {
            continue;
        }
        let members = [root, left, right, child];
        if members.iter().enumerate().any(|(i, k)| {
            members[..i]
                .iter()
                .any(|other| k.0 == other.0 || k.1 == other.1)
        }) {
            continue;
        }
        for key in members {
            let proof = std::iter::once(key)
                .chain(nodes[key].iter())
                .map(|(module, name)| format!("{module}#{name}"))
                .collect::<Vec<_>>()
                .join(",");
            if selected
                .get(&key.0)
                .is_some_and(|s| s.contains_key(&key.1) && !s[&key.1].starts_with("@linked:"))
            {
                return Plans::new();
            }
            selected
                .entry(key.0.clone())
                .or_default()
                .insert(key.1.clone(), format!("@linked:{proof}"));
        }
    }
    selected
}

pub(crate) fn select(
    session: &mut crate::Session,
    source: &crate::modules::SourceModule,
    program: &mut ryupy_mir::Program,
    plan: &BTreeMap<String, String>,
) {
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    let mut pending = plan.clone();
    for (_, block) in program.functions[program.entry].body.blocks.iter_mut() {
        for stmt in &mut block.stmts {
            let Statement::Assign {
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(op),
                        args,
                    },
                ..
            } = stmt
            else {
                continue;
            };
            if !matches!(
                *op,
                RuntimeFn::MakeClass
                    | RuntimeFn::PrepareRuntimeDerivedClass
                    | RuntimeFn::PrepareOrdinaryMiClass
            ) {
                continue;
            }
            let [
                Operand::Const(Constant::Str(name)),
                Operand::Array(bases),
                tail @ ..,
            ] = args.as_slice()
            else {
                continue;
            };
            let Some(proof) = pending.get(name) else {
                continue;
            };
            let arity = proof.matches(',').count();
            if arity != bases.len()
                || !match *op {
                    RuntimeFn::MakeClass => {
                        arity <= 1 && matches!(tail, [Operand::Const(Constant::Null)])
                    }
                    RuntimeFn::PrepareRuntimeDerivedClass => arity == 1 && tail.is_empty(),
                    RuntimeFn::PrepareOrdinaryMiClass => arity == 2 && tail.is_empty(),
                    _ => false,
                }
            {
                continue;
            }
            let proof = pending.remove(name).unwrap();
            *op = RuntimeFn::PrepareSiblingClass;
            args.truncate(2);
            args.push(Operand::Const(Constant::Str(proof)));
        }
    }
    if !pending.is_empty() {
        session.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(source.parsed.file, ryupy_base::TextRange::default()),
                "普通类能力图缺少已证明的直接类构造",
            )
            .with_code("E0100"),
        );
    }
}
