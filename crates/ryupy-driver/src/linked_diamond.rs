//! 编译期闭图：四个不同源码单元，两个稳定导入的普通单基共同指向同一根。
use std::collections::BTreeMap;
#[path = "linked_descriptors.rs"]
mod linked_descriptors;
pub(crate) use linked_descriptors::mark_descriptors;
#[path = "linked_function_sites.rs"]
pub(crate) mod functions;
type Key = (String, String);
type Plans = BTreeMap<String, BTreeMap<String, String>>;

/// 整份模块图核销，涵盖默认 AOT 与显式实验；单模块内部 select 另核对全部类声明。
pub(crate) fn finish_plan(left: &Plans) -> anyhow::Result<()> {
    anyhow::ensure!(left.is_empty(), "普通类图中存在未发射的源码");
    Ok(())
}

pub(crate) fn plan<'a>(
    _aot: bool,
    sources: impl Iterator<Item = &'a crate::modules::SourceModule>,
) -> Plans {
    let mut selected = Plans::new();
    #[cfg(feature = "native-linked-diamond")]
    let mut nodes: BTreeMap<Key, Vec<Key>> = BTreeMap::new();
    let inputs: Vec<_> = sources.collect();
    #[cfg(not(feature = "native-linked-diamond"))]
    let nodes = if _aot && !cfg!(feature = "native-declared-slots") {
        static_nodes(&inputs)
    } else {
        BTreeMap::new()
    };
    #[cfg(any(feature = "native-declared-slots", feature = "native-linked-diamond"))]
    for source in inputs {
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
    // 默认窄布局由完整模块键区分类；旧显式实验仍保留原来的不同拼写约束。
    let live = !cfg!(any(
        feature = "native-linked-diamond",
        feature = "native-declared-slots"
    ));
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
                .any(|other| k.0 == other.0 || (!live && k.1 == other.1))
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
            selected.entry(key.0.clone()).or_default().insert(
                key.1.clone(),
                format!("@linked:{}{proof}", if live { "@live:" } else { "" }),
            );
        }
    }
    selected
}

/// 先预筛真正的双基定义，再只为其两层祖先分析绑定。不会对整份导入图无条件做 HIR 证明。
#[cfg(not(feature = "native-linked-diamond"))]
fn static_nodes(sources: &[&crate::modules::SourceModule]) -> BTreeMap<Key, Vec<Key>> {
    use crate::modules::SourceModule;
    use ryupy_syntax::ast;
    let sources: BTreeMap<_, _> = sources
        .iter()
        .copied()
        .filter(|s| !s.candidate && s.parse_diagnostics.is_empty() && s.name != "__main__")
        .map(|s| (s.name.as_str(), s))
        .collect();
    let mut by_module = BTreeMap::<String, BTreeMap<String, Vec<Key>>>::new();
    let mut nodes = BTreeMap::new();
    let mut frontier = Vec::new();
    let lookup = |m: &SourceModule| -> BTreeMap<_, _> {
        ryupy_hir::static_linked_candidates(&m.package, &m.parsed.module.body)
            .into_iter()
            .collect()
    };
    for (&module, source) in &sources {
        if !source.parsed.module.body.iter().any(|s| {
            matches!(s,ast::Stmt::ClassDef(c)
            if c.arguments.as_ref().is_some_and(|a|a.args.len()==2 && a.keywords.is_empty()
                && a.args.iter().all(|arg|matches!(arg,ast::Expr::Name(_)))))
        }) {
            continue;
        }
        let members = lookup(source);
        for (name, parents) in &members {
            if parents.len() == 2 {
                nodes.insert((module.to_owned(), name.clone()), parents.clone());
                frontier.extend(parents.iter().cloned());
            }
        }
        by_module.insert(module.to_owned(), members);
    }
    // 深度固定为二；不递归跟随任意导入，也不借其他文件的同名类填补缺口。
    for _ in 0..2 {
        for key in std::mem::take(&mut frontier) {
            if nodes.contains_key(&key) {
                continue;
            }
            let Some(&source) = sources.get(key.0.as_str()) else {
                continue;
            };
            let members = by_module
                .entry(key.0.clone())
                .or_insert_with(|| lookup(source));
            if let Some(parents) = members.get(&key.1) {
                if parents.len() == 1 {
                    frontier.extend(parents.iter().cloned());
                }
                nodes.insert(key, parents.clone());
            }
        }
    }
    nodes
}

pub(crate) fn select(
    session: &mut crate::Session,
    source: &crate::modules::SourceModule,
    program: &mut ryupy_mir::Program,
    plan: &BTreeMap<String, String>,
) {
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    let mut found = std::collections::BTreeSet::new();
    let mut selected = Vec::new();
    let mut invalid = false;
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
            let Some(proof) = plan.get(name) else {
                continue;
            };
            let arity = proof.matches(',').count();
            if !found.insert(name.clone())
                || arity != bases.len()
                || !match *op {
                    RuntimeFn::MakeClass => {
                        arity <= 1 && matches!(tail, [Operand::Const(Constant::Null)])
                    }
                    RuntimeFn::PrepareRuntimeDerivedClass => arity == 1 && tail.is_empty(),
                    RuntimeFn::PrepareOrdinaryMiClass => arity == 2 && tail.is_empty(),
                    _ => false,
                }
            {
                invalid = true;
                continue;
            }
            selected.push((op, args, proof));
        }
    }
    // 先核完整构造清单，防止错签名或重复 lowered 调用被当成唯一发布地点。
    if invalid || found.len() != plan.len() {
        session.diagnostics.push(
            ryupy_base::Diagnostic::error(
                ryupy_base::Span::new(source.parsed.file, ryupy_base::TextRange::default()),
                "普通类能力图缺少已证明的直接类构造",
            )
            .with_code("E0100"),
        );
        return;
    }
    for (op, args, proof) in selected {
        *op = RuntimeFn::PrepareSiblingClass;
        args.truncate(2);
        args.push(Operand::Const(Constant::Str(proof.clone())));
    }
}

#[cfg(all(
    test,
    not(feature = "native-linked-diamond"),
    not(feature = "native-declared-slots")
))]
#[path = "static_linked_tests.rs"]
mod tests;
