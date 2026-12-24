//! 在实际普通模块 MIR 中核销 helper 发布、真实导出槽和构造位置。未证不发射。
use super::combined_receipts::VerifiedNamespaceEvent;
use crate::modules::SourceModule;
use ryupy_base::{Ranged, TextRange};
use ryupy_hir::LinkedSetterSite;
use ryupy_mir::{
    Body, Callee, Constant, FnId, Function, ModuleExport, Operand, Program, RuntimeFn, Rvalue,
    Statement,
};
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

pub(crate) fn validate(
    source: &SourceModule,
    program: &Program,
    exports: &[ModuleExport],
    family: &BTreeMap<String, String>,
) -> anyhow::Result<Vec<VerifiedNamespaceEvent>> {
    let sites = ryupy_hir::linked_setter_sites(&source.package, &source.parsed.module.body, family);
    let aliases = aliases(&source.parsed.module.body, &sites);
    validate_receipts(
        &sites,
        &aliases,
        program.entry,
        &program.functions[program.entry].body,
        program.functions.iter(),
        exports,
        family,
    )
}

#[derive(Debug)]
pub(super) struct Alias {
    class: String,
    class_range: TextRange,
    key: String,
    target: String,
    range: TextRange,
}

pub(super) fn aliases(body: &[ast::Stmt], sites: &[LinkedSetterSite]) -> Vec<Alias> {
    let mut result = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        let mut written = BTreeSet::new();
        for item in &c.body {
            let ast::Stmt::Assign(a) = item else { continue };
            let [ast::Expr::Name(target)] = a.targets.as_slice() else {
                continue;
            };
            if sites
                .iter()
                .any(|site| site.class_range == c.range() && site.store == a.range())
            {
                written.insert(target.id.as_str());
            } else if let ast::Expr::Name(key) = a.value.as_ref()
                && written.contains(key.id.as_str())
            {
                result.push(Alias {
                    class: c.name.to_string(),
                    class_range: c.range(),
                    key: key.id.to_string(),
                    target: target.id.to_string(),
                    range: a.range(),
                });
                written.insert(target.id.as_str());
            }
        }
    }
    result
}

pub(super) fn validate_receipts<'a>(
    sites: &[LinkedSetterSite],
    aliases: &[Alias],
    entry_id: FnId,
    entry: &Body,
    functions: impl Iterator<Item = (FnId, &'a Function)>,
    exports: &[ModuleExport],
    family: &BTreeMap<String, String>,
) -> anyhow::Result<Vec<VerifiedNamespaceEvent>> {
    let mut receipts = Vec::new();
    for (fid, f) in functions {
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
                        fid == entry_id && f.module_state.is_none(),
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
        return Ok(Vec::new());
    }
    let mut used = BTreeSet::new();
    let mut receivers = BTreeMap::new();
    let mut orders = Vec::new();
    let mut events = Vec::new();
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
        let finishes: Vec<_>=statements.iter().enumerate().filter(|(_,s)|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==std::slice::from_ref(&local))).map(|(i,_)|i).collect();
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
                && statements[index+1..r.1].iter().any(|s|matches!(s,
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
            if let Some(old) = receivers.insert(site.class.as_str(), receiver) {
                anyhow::ensure!(old == receiver, "inconsistent setter receiver identity");
            }
            orders.push((site.store.start(), receipt.1));
            let result = receipt
                .6
                .ok_or_else(|| anyhow::anyhow!("setter construction has no result"))?;
            events.push(VerifiedNamespaceEvent {
                class_range: site.class_range,
                receiver,
                range: site.store,
                begin: receipt.1,
                store: receipt.1 + 1,
                target: site.target.clone(),
                result,
            });
            anyhow::ensure!(
                entry
                    .blocks
                    .iter()
                    .flat_map(|(_, block)| &block.stmts)
                    .filter(|s| matches!(s, Statement::Assign{dest,..} if *dest==receiver))
                    .count()
                    == 1,
                "setter receiver reassigned"
            );
            anyhow::ensure!(!statements[..receipt.1].iter().any(|s|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==&[Operand::Local(receiver)])), "setter constructor after receiver finalization");
        }
    }
    anyhow::ensure!(used.len() == receipts.len(), "unclaimed setter receipt");
    let statements = &entry.blocks[entry.entry].stmts;
    for (name, receiver) in &receivers {
        let own = Operand::Local(*receiver);
        let mut public = exports.iter().filter(|e| e.name == *name);
        let global = public
            .next()
            .ok_or_else(|| anyhow::anyhow!("setter receiver has no actual public slot"))?
            .value;
        anyhow::ensure!(public.next().is_none(), "duplicate public receiver");
        let finished:Vec<_>=statements.iter().enumerate().filter_map(|(i,s)| matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==std::slice::from_ref(&own)).then_some(i)).collect();
        let [finished] = finished.as_slice() else {
            anyhow::bail!("missing unique mixed receiver finalize");
        };
        let written: Vec<_> = statements
            .iter()
            .enumerate()
            .filter_map(|(i, s)| {
                matches!(s,Statement::SetGlobal{dest,value} if *dest==global && *value==own)
                    .then_some(i)
            })
            .collect();
        let [written] = written.as_slice() else {
            anyhow::bail!("missing unique receiver publication");
        };
        anyhow::ensure!(
            finished < written
                && statements[..*written]
                    .iter()
                    .all(|s| !matches!(s,Statement::SetGlobal{dest,..} if *dest==global)),
            "receiver public slot written before actual finalize"
        );
        for alias in aliases.iter().filter(|a| a.class == *name) {
            let reads:Vec<_>=statements[..*finished].iter().enumerate().filter_map(|(i,s)| {
                let Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ClassNamespaceGet),args}}=s else {return None};
                (args==&[own.clone(),Operand::Const(Constant::Str(alias.key.clone()))]
                    && matches!(statements.get(i+1),Some(Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args})) if args==&[own.clone(),Operand::Const(Constant::Str(alias.target.clone())),Operand::Local(*dest)]))
                .then_some(i)
            }).collect();
            let [read] = reads.as_slice() else {
                anyhow::bail!("setter alias must use actual raw receiver namespace");
            };
            orders.push((alias.range.start(), *read));
            let Statement::Assign { dest, .. } = &statements[*read] else {
                unreachable!()
            };
            events.push(VerifiedNamespaceEvent {
                class_range: alias.class_range,
                receiver: *receiver,
                range: alias.range,
                begin: *read,
                store: *read + 1,
                target: alias.target.clone(),
                result: *dest,
            });
        }
    }
    orders.sort_unstable();
    anyhow::ensure!(
        orders.len() == sites.len() + aliases.len()
            && orders
                .windows(2)
                .all(|pair| pair[0].0 < pair[1].0 && pair[0].1 < pair[1].1),
        "setter namespace source order mismatch"
    );
    Ok(events)
}

#[cfg(test)]
mod tests {
    use super::*;

    const SOURCE: &str = "from functools import cached_property\nclass Helper:\n    def __set__(self, receiver, value): receiver.raw=value\nclass Root:\n    x=Helper()\n    alias=x\n    other=Helper()\n    @cached_property\n    def summary(self): return self.raw\nclass Peer: pass\nclass Join(Root,Peer): pass\n";

    #[test]
    fn actual_compiled_setter_receipts_reject_mutations() {
        for mutation in 0..8 {
            let temp = crate::test_temp::Root::new("setter-receipt-mutations");
            std::fs::write(temp.join("entry.py"), SOURCE).unwrap();
            let mut session = crate::Session::default();
            let (mut program, _, _) = crate::compile_linked_locations(
                &mut session,
                &temp.join("entry.py"),
                &[],
                true,
                None,
                true,
            )
            .unwrap_or_else(|e| panic!("{e}: {:?}", session.diagnostics));
            let module = program
                .modules
                .iter()
                .find(|(_, m)| m.name == "__main__")
                .unwrap()
                .1;
            let init = module.init;
            let mut exports = module.exports.clone();
            let bid = program.functions[init].body.entry;
            let statements = &program.functions[init].body.blocks[bid].stmts;
            let family: BTreeMap<_, _> = statements
                .iter()
                .filter_map(|stmt| {
                    let Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                                args,
                            },
                        ..
                    } = stmt
                    else {
                        return None;
                    };
                    let [
                        Operand::Const(Constant::Str(name)),
                        Operand::Array(_),
                        Operand::Const(Constant::Str(plan)),
                    ] = args.as_slice()
                    else {
                        return None;
                    };
                    Some((name.clone(), plan.clone()))
                })
                .collect();
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("entry.py", SOURCE);
            let (parsed, diags) = ryupy_syntax::parse(file, SOURCE);
            assert!(diags.is_empty());
            let sites = ryupy_hir::linked_setter_sites("", &parsed.module.body, &family);
            let aliases = aliases(&parsed.module.body, &sites);
            assert_eq!(sites.len(), 2);
            assert_eq!(aliases.len(), 1);
            let proof = |program: &ryupy_mir::LinkedProgram, exports: &[ModuleExport]| {
                validate_receipts(
                    &sites,
                    &aliases,
                    init,
                    &program.functions[init].body,
                    program.functions.iter(),
                    exports,
                    &family,
                )
            };
            assert!(proof(&program, &exports).is_ok());
            let statements = &mut program.functions[init].body.blocks[bid].stmts;
            let publish = statements
                .iter()
                .position(|s| {
                    matches!(
                        s,
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::PublishLinkedSetterHelper),
                            ..
                        })
                    )
                })
                .unwrap();
            let ctor = statements
                .iter()
                .position(|s| {
                    matches!(
                        s,
                        Statement::Assign {
                            value: Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::ConstructLinkedSetterValue),
                                ..
                            },
                            ..
                        }
                    )
                })
                .unwrap();
            let helper_local = match &statements[publish] {
                Statement::Eval(Rvalue::Call { args, .. }) => args[0].clone(),
                _ => panic!(),
            };
            match mutation {
                0 => {
                    let wrong = exports.iter().find(|e| e.name == "Root").unwrap().value;
                    exports
                        .iter_mut()
                        .find(|e| e.name == "Helper")
                        .unwrap()
                        .value = wrong;
                }
                1 => {
                    let Statement::Eval(Rvalue::Call { args, .. }) = &mut statements[publish]
                    else {
                        panic!()
                    };
                    args[2] = Operand::Const(Constant::Str("1:2".to_owned()));
                }
                2 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut statements[ctor]
                    else {
                        panic!()
                    };
                    args[0] = helper_local;
                }
                3 => {
                    let statement = statements.remove(publish);
                    statements.insert(publish - 2, statement);
                }
                4 => statements.push(statements[publish].clone()),
                5 => {
                    let later = statements
                        .iter()
                        .rposition(|s| {
                            matches!(
                                s,
                                Statement::Assign {
                                    value: Rvalue::Call {
                                        callee: Callee::Runtime(
                                            RuntimeFn::ConstructLinkedSetterValue
                                        ),
                                        ..
                                    },
                                    ..
                                }
                            )
                        })
                        .unwrap();
                    statements.swap(ctor, later);
                    statements.swap(ctor + 1, later + 1);
                }
                6 => {
                    let statement = statements
                        .iter_mut()
                        .find(|s| {
                            matches!(
                                s,
                                Statement::Assign {
                                    value: Rvalue::Call {
                                        callee: Callee::Runtime(RuntimeFn::ClassNamespaceGet),
                                        ..
                                    },
                                    ..
                                }
                            )
                        })
                        .unwrap();
                    let Statement::Assign {
                        value: Rvalue::Call { callee, .. },
                        ..
                    } = statement
                    else {
                        panic!()
                    };
                    *callee = Callee::Runtime(RuntimeFn::DynGetAttr);
                }
                7 => {
                    let root = exports.iter().find(|e| e.name == "Root").unwrap().value;
                    let publication = statements
                        .iter()
                        .position(|s| matches!(s,Statement::SetGlobal{dest,..} if *dest==root))
                        .unwrap();
                    let statement = statements.remove(publication);
                    statements.insert(ctor, statement);
                }
                _ => unreachable!(),
            }
            assert!(
                proof(&program, &exports).is_err(),
                "unrejected actual mutant {mutation}"
            );
        }
    }
}
