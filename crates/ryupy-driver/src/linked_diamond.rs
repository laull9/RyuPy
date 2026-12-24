//! 默认原生普通类由有限源码图签发；显式旧开关保留独立的四单元菱形合同。
use std::collections::BTreeMap;
#[path = "linked_combined_receipts.rs"]
pub(crate) mod combined_receipts;
#[path = "linked_descriptors.rs"]
mod linked_descriptors;
#[path = "linked_property_receipts.rs"]
pub(crate) mod property_receipts;
#[path = "linked_qualified.rs"]
pub(crate) mod qualified;
#[path = "linked_setter_receipts.rs"]
pub(crate) mod setter_receipts;
#[path = "linked_package_transits.rs"]
pub(crate) mod transits;
pub(crate) use linked_descriptors::mark_descriptors;
#[path = "linked_function_sites.rs"]
pub(crate) mod functions;
type Key = (String, String);
#[cfg(not(any(feature = "native-linked-diamond", feature = "native-declared-slots")))]
#[path = "linked_dag.rs"]
mod dag;
type Plans = BTreeMap<String, BTreeMap<String, String>>;

/// 只保留既有选择器已证明的普通根实际字典需求。根必须先冻结无槽字典布局，之后 C3 由运行时验证真实继承。
/// 暂不为直接 MI、自身有基类的派生类或未知布局扩大新的字典签发位置。
/// 仍按本次真实源码声明核销；JIT、其它类和现有未证明的布局守卫均不改变。
pub(crate) fn preserve_linked_dictionary_layout(
    source: &crate::modules::SourceModule,
    hir: &mut ryupy_hir::Module,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<()> {
    use ryupy_base::Ranged;
    use ryupy_syntax::ast;
    if !hir
        .classes
        .iter()
        .any(|(_, class)| class.materialize_instance_dictionary)
    {
        return Ok(());
    }
    let mut checked = std::collections::BTreeSet::new();
    for stmt in &source.parsed.module.body {
        let ast::Stmt::ClassDef(class) = stmt else {
            continue;
        };
        if !family
            .get(class.name.as_str())
            .is_some_and(|plan| plan.starts_with("@linked:@live:"))
        {
            continue;
        }
        anyhow::ensure!(
            checked.insert(class.name.as_str()),
            "普通类图字典布局存在重复源码声明"
        );
        let mut ids = hir.top_classes.iter().copied().filter(|&id| {
            let value = &hir.classes[id];
            value.lexical.is_none()
                && value.range == class.range()
                && value.name.as_str() == class.name.as_str()
        });
        let id = ids
            .next()
            .ok_or_else(|| anyhow::anyhow!("普通类图的字典布局未匹配真实定义"))?;
        anyhow::ensure!(ids.next().is_none(), "普通类图的字典布局匹配不唯一");
        let actual = &mut hir.classes[id];
        if actual.base.is_some() || actual.ordinary_mi_bases.is_some() {
            actual.materialize_instance_dictionary = false;
        }
    }
    anyhow::ensure!(
        checked.len()
            == family
                .values()
                .filter(|p| p.starts_with("@linked:@live:"))
                .count(),
        "普通类图字典布局未核销全部已选声明"
    );
    Ok(())
}

/// 整份模块图核销，涵盖默认 AOT 与显式实验；单模块内部 select 另核对全部类声明。
pub(crate) fn finish_plan(left: &Plans) -> anyhow::Result<()> {
    anyhow::ensure!(left.is_empty(), "普通类图中存在未发射的源码");
    Ok(())
}

pub(crate) fn plan<'a>(
    _aot: bool,
    sources: impl Iterator<Item = &'a crate::modules::SourceModule>,
    #[cfg(not(any(feature = "native-linked-diamond", feature = "native-declared-slots")))]
    _packages: &transits::inputs::Inputs<'a>,
    _captures: &mut transits::Captures,
) -> Plans {
    let mut selected = Plans::new();
    #[cfg(feature = "native-linked-diamond")]
    let mut nodes: BTreeMap<Key, Vec<Key>> = BTreeMap::new();
    let inputs: Vec<_> = sources.collect();
    #[cfg(not(any(feature = "native-linked-diamond", feature = "native-declared-slots")))]
    if _aot {
        return dag::plan(&inputs, _packages, _captures);
    }
    #[cfg(not(feature = "native-linked-diamond"))]
    let nodes: BTreeMap<Key, Vec<Key>> = BTreeMap::new();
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
    // 默认 AOT 已由上面的普通 DAG 返回。旧显式实验仍要求四个模块、四个不同类名。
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
                    RuntimeFn::PrepareOrdinaryMiClass => {
                        tail.is_empty()
                            && (arity == 2
                                || proof.starts_with("@linked:@live:")
                                    && (1..=ryupy_hir::ORDINARY_GRAPH_BASE_LIMIT).contains(&arity))
                    }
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

#[cfg(all(
    test,
    not(any(feature = "native-linked-diamond", feature = "native-declared-slots"))
))]
#[path = "linked_dag_tests.rs"]
mod dag_tests;

#[cfg(all(
    test,
    target_os = "linux",
    not(any(feature = "native-linked-diamond", feature = "native-declared-slots"))
))]
#[path = "linked_package_tests.rs"]
mod package_tests;
