//! 在实际普通模块 MIR 中核销 helper 发布、真实导出槽和构造位置。未证不发射。
use crate::modules::SourceModule;
use ryupy_mir::{Callee, Constant, ModuleExport, Operand, Program, RuntimeFn, Rvalue, Statement};
use std::collections::{BTreeMap, BTreeSet};

pub(crate) fn validate(
    source: &SourceModule,
    program: &Program,
    exports: &[ModuleExport],
    family: &BTreeMap<String, String>,
) -> anyhow::Result<()> {
    let sites = ryupy_hir::linked_setter_sites(&source.package, &source.parsed.module.body, family);
    let mut receipts = Vec::new();
    for (fid, f) in program.functions.iter() {
        for (bid, block) in f.body.blocks.iter() {
            for (index, stmt) in block.stmts.iter().enumerate() {
                let call = match stmt {
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(op),
                        args,
                    }) => Some((*op, args, None)),
                    Statement::Assign {
                        dest,
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(op),
                                args,
                            },
                    } => Some((*op, args, Some(*dest))),
                    _ => None,
                };
                if let Some((op, args, dest)) = call
                    && matches!(
                        op,
                        RuntimeFn::PublishLinkedSetterHelper
                            | RuntimeFn::ConstructLinkedSetterValue
                    )
                {
                    anyhow::ensure!(
                        fid == program.entry && f.module_state.is_none(),
                        "setter receipt outside ordinary module entry"
                    );
                    let [
                        Operand::Local(object),
                        Operand::Const(Constant::Str(binding)),
                        Operand::Const(Constant::Str(token)),
                    ] = args.as_slice()
                    else {
                        anyhow::bail!("bad setter receipt operands")
                    };
                    anyhow::ensure!(
                        (op == RuntimeFn::PublishLinkedSetterHelper) == dest.is_none(),
                        "bad setter receipt result"
                    );
                    receipts.push((
                        bid,
                        index,
                        op,
                        *object,
                        binding.as_str(),
                        token.as_str(),
                        dest,
                    ));
                }
            }
        }
    }
    let helpers: BTreeMap<_, _> = sites
        .iter()
        .map(|s| (s.token(), s.helper.as_str()))
        .collect();
    anyhow::ensure!(
        receipts.len() == sites.len() + helpers.len(),
        "setter receipt count mismatch"
    );
    if sites.is_empty() {
        return Ok(());
    }
    let entry = &program.functions[program.entry].body;
    let mut used = BTreeSet::new();
    // 本切只认发布/读取在同一实际无条件直线块；不猜其他块的支配。
    for (token, binding) in &helpers {
        let matches: Vec<_> = receipts
            .iter()
            .filter(|r| {
                r.2 == RuntimeFn::PublishLinkedSetterHelper
                    && r.4 == *binding
                    && r.5 == token.as_str()
            })
            .collect();
        let [publication] = matches.as_slice() else {
            anyhow::bail!("missing unique helper publication")
        };
        let (bid, index, _, object, _, _, _) = **publication;
        anyhow::ensure!(
            bid == entry.entry && index >= 2 && used.insert((bid, index)),
            "helper publication is not unconditional"
        );
        let mut slots = exports.iter().filter(|e| e.name == *binding);
        let global = slots
            .next()
            .ok_or_else(|| anyhow::anyhow!("helper has no actual public slot"))?
            .value;
        anyhow::ensure!(slots.next().is_none(), "helper has duplicate public slots");
        let statements = &entry.blocks[bid].stmts;
        let local = Operand::Local(object);
        let created: Vec<_>=statements.iter().enumerate().filter(|(_,stmt)|matches!(stmt,
            Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::MakeClass),args}}
                if *dest==object && matches!(args.as_slice(),[Operand::Const(Constant::Str(name)),Operand::Array(bases),Operand::Const(Constant::Null)] if name==binding && bases.is_empty())
        )).map(|(i,_)|i).collect();
        let [created] = created.as_slice() else {
            anyhow::bail!("wrong actual helper construction")
        };
        let finishes: Vec<_>=statements.iter().enumerate().filter(|(_,s)|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==&[local.clone()])).map(|(i,_)|i).collect();
        let [finished] = finishes.as_slice() else {
            anyhow::bail!("wrong helper finalization")
        };
        anyhow::ensure!(
            *created < *finished
                && finished + 1 == index - 1
                && matches!(statements.get(index-1),Some(Statement::SetGlobal{dest,value}) if *dest==global && *value==local),
            "helper finalize/public slot/publication order mismatch"
        );
        anyhow::ensure!(
            statements[..index - 1]
                .iter()
                .all(|s| !matches!(s,Statement::SetGlobal{dest,..} if *dest==global)),
            "helper public slot written early"
        );
        anyhow::ensure!(
            statements
                .iter()
                .filter(|s| matches!(s,Statement::Assign{dest,..} if *dest==object))
                .count()
                == 1,
            "helper local reassignment"
        );
        for site in sites.iter().filter(|s| s.token() == *token) {
            let proof = family
                .get(&site.class)
                .ok_or_else(|| anyhow::anyhow!("setter receiver has no actual graph proof"))?;
            let candidates:Vec<_>=receipts.iter().filter(|r| r.2==RuntimeFn::ConstructLinkedSetterValue
                && r.4==*binding && r.5==token && r.0==bid && r.1>index
                && matches!(statements.get(r.1+1),Some(Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args}))
                    if matches!(args.as_slice(),[Operand::Local(target),Operand::Const(Constant::Str(key)),Operand::Local(value)]
                        if *target==r.3 && key==&site.target && Some(*value)==r.6))
                && statements[..r.1].iter().any(|s|matches!(s,
                    Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::PrepareSiblingClass),args}}
                        if *dest==r.3 && matches!(args.as_slice(),[Operand::Const(Constant::Str(name)),Operand::Array(_),Operand::Const(Constant::Str(plan))] if name==&site.class && plan==proof)))
            ).collect();
            let [receipt] = candidates.as_slice() else {
                anyhow::bail!("setter constructor/receiver/store mismatch")
            };
            anyhow::ensure!(
                used.insert((receipt.0, receipt.1)),
                "duplicate constructor site"
            );
            let receiver = receipt.3;
            anyhow::ensure!(
                statements
                    .iter()
                    .filter(|s| matches!(s, Statement::Assign{dest,..} if *dest==receiver))
                    .count()
                    == 1,
                "setter receiver reassigned"
            );
            anyhow::ensure!(!statements[..receipt.1].iter().any(|s|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==&[Operand::Local(receiver)])), "setter constructor after receiver finalization");
        }
    }
    anyhow::ensure!(used.len() == receipts.len(), "unclaimed setter receipt");
    Ok(())
}
