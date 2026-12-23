//! 仅透明、已在本次资源计划核准真实位置的普通包能中转类。包本身绝不签发定义。
//! 按具名父边选取唯一直属导入位置；不把整份包、其他导入点或多成员 fromlist 一并开启。
use ryupy_base::TextRange;
use std::collections::BTreeMap;
#[cfg(not(any(feature = "native-linked-diamond", feature = "native-declared-slots")))]
#[path = "linked_package_inputs.rs"]
pub(crate) mod inputs;
pub(crate) type Sites = std::collections::HashMap<TextRange, (String, String, String)>;
pub(crate) type Captures = BTreeMap<String, Sites>;
pub(crate) fn mark(hir: &mut ryupy_hir::Module, sites: &Sites) -> anyhow::Result<()> {
    let body = &hir.functions[hir.main].body;
    for (&range, (source, member, local)) in sites {
        let mut matching=body.root.iter().map(|&i|&body.stmts[i]).filter(|stmt| {
            stmt.range==range && matches!(&stmt.kind,ryupy_hir::StmtKind::ImportFrom{star_explicit:None,module,relative:None,names}
                if module==source && matches!(names.as_slice(),[(n,ryupy_hir::Binding::ModuleVar(v))] if n==member && hir.vars[*v].name.as_str()==local))
        });
        anyhow::ensure!(
            !hir.info.instance_globals
                && !hir.info.foreign_class_construction
                && matching.next().is_some()
                && matching.next().is_none()
                && !hir
                    .native_fromlist_targets
                    .as_ref()
                    .is_some_and(|t| t.contains_key(source)),
            "普通包类父边缺少唯一真实的单成员导入点"
        );
        anyhow::ensure!(
            hir.linked_class_sites
                .package_members
                .insert(range, (source.clone(), member.clone()))
                .is_none(),
            "重复的普通包中转位置"
        );
    }
    Ok(())
}

/// 对真正模块入口内发射的每个胶合调用逐一核销；未选中的晚绑定不接受覆盖。
pub(crate) fn finish(sites: &Sites, program: &ryupy_mir::Program) -> anyhow::Result<()> {
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    let mut need: Vec<_> = sites
        .values()
        .map(|(s, n, _)| (s.as_str(), n.as_str()))
        .collect();
    let mut found = vec![];
    for (id, f) in program.functions.iter() {
        for (_, b) in f.body.blocks.iter() {
            for st in &b.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ReadLinkedPackageMember),
                            args,
                        },
                    ..
                } = st
                {
                    let [
                        Operand::Const(Constant::Str(m)),
                        Operand::Const(Constant::Str(n)),
                    ] = args.as_slice()
                    else {
                        anyhow::bail!("包公开槽的冷读取丢失目标")
                    };
                    anyhow::ensure!(id == program.entry, "包转发出现在非模块执行位置");
                    found.push((m.as_str(), n.as_str()));
                }
            }
        }
    }
    need.sort_unstable();
    found.sort_unstable();
    anyhow::ensure!(need == found, "包公开槽的冷读取没有逐点核销");
    Ok(())
}
