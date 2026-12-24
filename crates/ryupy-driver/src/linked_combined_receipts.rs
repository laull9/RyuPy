//! 同一已批准普通类体的多个协议必须共同保持原有序命名空间。
//! 不签发新Runtime权限；两个既有核销器成功后才消费其真实区间。
use super::property_receipts::{actual_function, single_assignment};
use crate::modules::SourceModule;
use ryupy_base::{Ranged, TextRange};
use ryupy_hir::{LinkedCachedSite, LinkedCombinedPlan};
use ryupy_mir::{
    Callee, Constant, FnId, Function, LocalId, ModuleExport, Operand, Program, RuntimeFn, Rvalue,
    Statement,
};
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Debug, Clone)]
pub(crate) struct VerifiedNamespaceEvent {
    pub(super) class_range: TextRange,
    pub(super) receiver: LocalId,
    pub(super) range: TextRange,
    pub(super) begin: usize,
    pub(super) store: usize,
    pub(super) target: String,
    pub(super) result: LocalId,
}

pub(crate) fn validate(
    source: &SourceModule,
    program: &Program,
    exports: &[ModuleExport],
    family: &BTreeMap<String, String>,
    setters: Vec<VerifiedNamespaceEvent>,
    properties: Vec<VerifiedNamespaceEvent>,
) -> anyhow::Result<()> {
    let plans = ryupy_hir::linked_combined_protocol_sites(
        &source.package,
        &source.parsed.module.body,
        family,
    );
    validate_receipts(
        &source.text,
        &source.parsed.module.body,
        &plans,
        &program.functions[program.entry],
        program.functions.iter(),
        exports,
        family,
        &setters,
        &properties,
    )
}

fn cached_capture(stmt: &Statement, receiver: LocalId) -> bool {
    matches!(stmt,
        Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CaptureLinkedDescriptor),args},..}
        | Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CaptureLinkedDescriptor),args})
        if matches!(args.as_slice(),[Operand::Local(owner),_,Operand::Const(Constant::Bool(true))] if *owner==receiver))
}

fn stores_key(stmt: &Statement, receiver: LocalId, key: &str) -> bool {
    matches!(stmt, Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args})
        | Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args},..}
        if matches!(args.as_slice(),[Operand::Local(owner),Operand::Const(Constant::Str(name)),_] if *owner==receiver && name==key))
}

#[allow(clippy::too_many_arguments)]
fn cache_event(
    source: &str,
    class: &ast::StmtClassDef,
    site: &LinkedCachedSite,
    functions: &[(FnId, &Function)],
    entry: &Function,
    receiver: LocalId,
    created: usize,
    end: usize,
) -> anyhow::Result<VerifiedNamespaceEvent> {
    let statements = &entry.body.blocks[entry.body.entry].stmts;
    let own = Operand::Local(receiver);
    let (method, alias) =
        actual_function(source, class, site.range, functions, &entry.source_file)?;
    anyhow::ensure!(site.alias == alias, "combined cached source alias mismatch");
    let stores: Vec<_> = statements[created + 1..end]
        .iter()
        .enumerate()
        .filter(|(_, s)| stores_key(s, receiver, &site.key))
        .map(|(i, s)| (created + 1 + i, s))
        .collect();
    let [(store, Statement::Eval(Rvalue::Call { args, .. }))] = stores.as_slice() else {
        anyhow::bail!("missing unique actual cached store")
    };
    let store = *store;
    anyhow::ensure!(store > created + 2, "cached store precedes its definition");
    let [_, _, Operand::Local(result)] = args.as_slice() else {
        anyhow::bail!("cached store result mismatch")
    };
    let Statement::Assign {
        dest,
        value:
            Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::CallValue),
                args,
            },
    } = &statements[store - 1]
    else {
        anyhow::bail!("missing actual cached call")
    };
    let [
        Operand::Local(callable),
        Operand::Array(argv),
        Operand::Array(names),
        Operand::Array(values),
    ] = args.as_slice()
    else {
        anyhow::bail!("cached call shape mismatch")
    };
    let [Operand::Local(raw_function)] = argv.as_slice() else {
        anyhow::bail!("cached call must use actual function")
    };
    anyhow::ensure!(
        dest == result
            && names.is_empty()
            && values.is_empty()
            && single_assignment(&entry.body, *result)
            && single_assignment(&entry.body, *callable)
            && single_assignment(&entry.body, *raw_function),
        "cached call identity mismatch"
    );
    let creates:Vec<_>=statements[created+1..store-1].iter().enumerate().filter_map(|(i,s)|matches!(s,Statement::Assign{dest,value:Rvalue::MakeFunction{func,..}} if dest==raw_function && *func==method).then_some(created+1+i)).collect();
    let [made] = creates.as_slice() else {
        anyhow::bail!("missing unique cached function definition")
    };
    let captures:Vec<_>=statements[created+1..*made].iter().enumerate().filter_map(|(i,s)|matches!(s,Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CaptureLinkedDescriptor),args}}
        if dest==callable && args==&[own.clone(),Operand::Const(Constant::Str(alias.clone())),Operand::Const(Constant::Bool(true))]).then_some(created+1+i)).collect();
    let [begin] = captures.as_slice() else {
        anyhow::bail!("missing exact cached capture")
    };
    Ok(VerifiedNamespaceEvent {
        class_range: class.range(),
        receiver,
        range: site.range,
        begin: *begin,
        store,
        target: site.key.clone(),
        result: *result,
    })
}

#[allow(clippy::too_many_arguments)]
fn validate_receipts<'a>(
    source: &str,
    body: &[ast::Stmt],
    plans: &[LinkedCombinedPlan],
    entry: &Function,
    functions: impl Iterator<Item = (FnId, &'a Function)>,
    exports: &[ModuleExport],
    family: &BTreeMap<String, String>,
    setters: &[VerifiedNamespaceEvent],
    properties: &[VerifiedNamespaceEvent],
) -> anyhow::Result<()> {
    let statements = &entry.body.blocks[entry.body.entry].stmts;
    // 新组合不得因重复分析遗漏而绕过联合核销。旧纯property路径不变。
    for property in properties {
        if statements
            .iter()
            .any(|s| cached_capture(s, property.receiver))
        {
            anyhow::ensure!(
                plans.iter().any(|p| p.class_range == property.class_range),
                "unclaimed combined cache candidate"
            );
        }
    }
    if plans.is_empty() {
        return Ok(());
    }
    let functions: Vec<_> = functions.collect();
    for plan in plans {
        let classes: Vec<_> = body
            .iter()
            .filter_map(|s| match s {
                ast::Stmt::ClassDef(c)
                    if c.range() == plan.class_range && c.name.as_str() == plan.class =>
                {
                    Some(c)
                }
                _ => None,
            })
            .collect();
        let [class] = classes.as_slice() else {
            anyhow::bail!("missing exact combined class source")
        };
        let proof = family
            .get(&plan.class)
            .ok_or_else(|| anyhow::anyhow!("combined receiver has no graph proof"))?;
        let creates:Vec<_>=statements.iter().enumerate().filter_map(|(i,s)|match s{
            Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::PrepareSiblingClass),args}}
                if matches!(args.as_slice(),[Operand::Const(Constant::Str(name)),Operand::Array(_),Operand::Const(Constant::Str(key))] if name==&plan.class && key==proof && key.starts_with("@linked:@live:"))=>Some((i,*dest)),
            _=>None,
        }).collect();
        let [(created, receiver)] = creates.as_slice() else {
            anyhow::bail!("missing unique combined receiver")
        };
        let (created, receiver) = (*created, *receiver);
        let own = Operand::Local(receiver);
        anyhow::ensure!(
            entry.module_state.is_none() && single_assignment(&entry.body, receiver),
            "ambiguous combined receiver"
        );
        let ends:Vec<_>=statements.iter().enumerate().filter_map(|(i,s)|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==std::slice::from_ref(&own)).then_some(i)).collect();
        let [end] = ends.as_slice() else {
            anyhow::bail!("missing combined finalization")
        };
        let end = *end;
        let slots: Vec<_> = exports.iter().filter(|s| s.name == plan.class).collect();
        let [slot] = slots.as_slice() else {
            anyhow::bail!("missing combined public export")
        };
        let writes: Vec<_> = statements
            .iter()
            .enumerate()
            .filter(|(_, s)| matches!(s,Statement::SetGlobal{dest,..} if *dest==slot.value))
            .collect();
        let [(published, Statement::SetGlobal { value, .. })] = writes.as_slice() else {
            anyhow::bail!("combined public slot not unique")
        };
        anyhow::ensure!(
            created < end
                && end < *published
                && *value == own
                && entry
                    .body
                    .blocks
                    .iter()
                    .flat_map(|(_, b)| &b.stmts)
                    .filter(|s| matches!(s,Statement::SetGlobal{dest,..} if *dest==slot.value))
                    .count()
                    == 1,
            "combined receiver publication mismatch"
        );
        let mut events: Vec<_> = properties
            .iter()
            .filter(|e| e.class_range == plan.class_range)
            .cloned()
            .collect();
        anyhow::ensure!(
            !events.is_empty() && !plan.cached.is_empty(),
            "missing combined property/cache evidence"
        );
        let previous_events = events.len();
        events.extend(
            setters
                .iter()
                .filter(|e| e.class_range == plan.class_range)
                .cloned(),
        );
        anyhow::ensure!(
            events.len() > previous_events,
            "missing actual same-class helper evidence"
        );
        let mut cached_indices = BTreeSet::new();
        for site in &plan.cached {
            let e = cache_event(
                source, class, site, &functions, entry, receiver, created, end,
            )?;
            anyhow::ensure!(
                cached_indices.insert(e.begin),
                "duplicate actual cached capture"
            );
            events.push(e);
        }
        let actual_cached: BTreeSet<_> = statements
            .iter()
            .enumerate()
            .filter_map(|(i, s)| cached_capture(s, receiver).then_some(i))
            .collect();
        anyhow::ensure!(
            actual_cached == cached_indices
                && entry
                    .body
                    .blocks
                    .iter()
                    .filter(|(id, _)| *id != entry.body.entry)
                    .flat_map(|(_, b)| &b.stmts)
                    .all(|s| !cached_capture(s, receiver)),
            "unclaimed cached capture in combined class"
        );
        events.sort_by_key(|e| e.range.start());
        let mut results = BTreeSet::new();
        let mut observed = BTreeSet::new();
        let mut previous = created;
        let mut previous_range = None;
        let mut keys = BTreeSet::new();
        for e in events {
            anyhow::ensure!(
                e.receiver == receiver
                    && e.begin > previous
                    && e.store >= e.begin
                    && e.store < end
                    && previous_range.is_none_or(|r: TextRange| r.end() <= e.range.start())
                    && results.insert(e.result)
                    && single_assignment(&entry.body, e.result)
                    && observed.insert(e.store)
                    && matches!(&statements[e.store],Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args}) if args==&[own.clone(),Operand::Const(Constant::Str(e.target.clone())),Operand::Local(e.result)]),
                "combined namespace event order, interval or identity mismatch"
            );
            previous = e.store;
            previous_range = Some(e.range);
            keys.insert(e.target);
        }
        let actual_stores: BTreeSet<_> = statements
            .iter()
            .enumerate()
            .filter_map(|(i, s)| keys.iter().any(|k| stores_key(s, receiver, k)).then_some(i))
            .collect();
        anyhow::ensure!(
            actual_stores == observed
                && entry
                    .body
                    .blocks
                    .iter()
                    .filter(|(id, _)| *id != entry.body.entry)
                    .flat_map(|(_, b)| &b.stmts)
                    .all(|s| keys.iter().all(|k| !stores_key(s, receiver, k))),
            "unclaimed combined namespace store"
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::{property_receipts, setter_receipts};
    use super::*;

    const SOURCE: &str = "from functools import cached_property\nclass Helper:\n    def __set__(self, receiver, value): receiver.raw=value\nclass Root:\n    @property\n    def value(self): return self.raw\n    original=value\n    field=Helper()\n    alias=field\n    @value.setter\n    def value(self,x): self.field=x\n    @cached_property\n    def summary(self): return self.raw\n    middle=value\n    other=Helper()\n    @value.setter\n    def value(self,x): self.other=x\n    current=value\nclass Peer: pass\nclass Both(Root,Peer): pass\n";

    fn swap_groups(stmts: &mut [Statement], a: (usize, usize), b: (usize, usize)) {
        assert!(a.1 < b.0);
        stmts[a.0..=b.1].rotate_left(a.1 - a.0 + 1);
        // [gap, second, first] -> [second, gap, first]
        stmts[a.0..b.1 - (a.1 - a.0)].rotate_left(b.0 - a.1 - 1);
    }

    #[test]
    fn actual_cross_protocol_mutants_require_combined_order() {
        for mutation in 0..9 {
            let temp = crate::test_temp::Root::new("combined-class-receipts");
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
            let exports = module.exports.clone();
            let bid = program.functions[init].body.entry;
            let family: BTreeMap<_, _> = program.functions[init].body.blocks[bid]
                .stmts
                .iter()
                .filter_map(|s| match s {
                    Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::PrepareSiblingClass),
                                args,
                            },
                        ..
                    } => {
                        let [
                            Operand::Const(Constant::Str(name)),
                            Operand::Array(_),
                            Operand::Const(Constant::Str(plan)),
                        ] = args.as_slice()
                        else {
                            return None;
                        };
                        Some((name.clone(), plan.clone()))
                    }
                    _ => None,
                })
                .collect();
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("entry.py", SOURCE);
            let (parsed, diags) = ryupy_syntax::parse(file, SOURCE);
            assert!(diags.is_empty());
            let body = &parsed.module.body;
            let property_plans = ryupy_hir::linked_property_sites("", body, &family);
            let setter_sites = ryupy_hir::linked_setter_sites("", body, &family);
            let setter_aliases = setter_receipts::aliases(body, &setter_sites);
            let plans = ryupy_hir::linked_combined_protocol_sites("", body, &family);
            assert_eq!(plans.len(), 1);
            assert_eq!(plans[0].cached.len(), 1);
            let setter_proof = |p: &ryupy_mir::LinkedProgram| {
                setter_receipts::validate_receipts(
                    &setter_sites,
                    &setter_aliases,
                    init,
                    &p.functions[init].body,
                    p.functions.iter(),
                    &exports,
                    &family,
                )
            };
            let property_proof = |p: &ryupy_mir::LinkedProgram| {
                property_receipts::validate_receipts(
                    SOURCE,
                    body,
                    &property_plans,
                    init,
                    &p.functions[init],
                    p.functions.iter(),
                    &family,
                )
            };
            let proof = |p: &ryupy_mir::LinkedProgram| {
                validate_receipts(
                    SOURCE,
                    body,
                    &plans,
                    &p.functions[init],
                    p.functions.iter(),
                    &exports,
                    &family,
                    &setter_proof(p)?,
                    &property_proof(p)?,
                )
            };
            let setters = setter_proof(&program).unwrap();
            let properties = property_proof(&program).unwrap();
            assert!(proof(&program).is_ok(), "real mixed proof");
            let receiver = properties[0].receiver;
            let class = body
                .iter()
                .find_map(|s| match s {
                    ast::Stmt::ClassDef(c) if c.range() == plans[0].class_range => Some(c),
                    _ => None,
                })
                .unwrap();
            let statements = &program.functions[init].body.blocks[bid].stmts;
            let creation = statements
                .iter()
                .position(|s| matches!(s,Statement::Assign{dest,..} if *dest==receiver))
                .unwrap();
            let end=statements.iter().position(|s|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==&[Operand::Local(receiver)])).unwrap();
            let functions: Vec<_> = program.functions.iter().collect();
            let cached = cache_event(
                SOURCE,
                class,
                &plans[0].cached[0],
                &functions,
                &program.functions[init],
                receiver,
                creation,
                end,
            )
            .unwrap();
            let setter = setters.iter().find(|e| e.target == "field").unwrap();
            let alias = properties.iter().find(|e| e.target == "original").unwrap();
            let update = properties
                .iter()
                .filter(|e| e.target == "value")
                .nth(1)
                .unwrap();
            let wrong_fn = statements[properties[0].begin..=properties[0].store]
                .iter()
                .find_map(|s| match s {
                    Statement::Assign {
                        value: Rvalue::MakeFunction { func, .. },
                        ..
                    } => Some(*func),
                    _ => None,
                })
                .unwrap();
            let stmts = &mut program.functions[init].body.blocks[bid].stmts;
            match mutation {
                0 => swap_groups(
                    stmts,
                    (update.begin, update.store),
                    (cached.begin, cached.store),
                ),
                1 => swap_groups(
                    stmts,
                    (alias.begin, alias.store),
                    (setter.begin, setter.store),
                ),
                2 => {
                    let moved = stmts.remove(cached.begin);
                    stmts.insert(update.store, moved);
                }
                3 => {
                    let s = stmts[cached.begin..=cached.store]
                        .iter_mut()
                        .find(|s| {
                            matches!(
                                s,
                                Statement::Assign {
                                    value: Rvalue::MakeFunction { .. },
                                    ..
                                }
                            )
                        })
                        .unwrap();
                    let Statement::Assign {
                        value: Rvalue::MakeFunction { func, .. },
                        ..
                    } = s
                    else {
                        panic!()
                    };
                    *func = wrong_fn;
                }
                4 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut stmts[cached.begin]
                    else {
                        panic!()
                    };
                    args[2] = Operand::Const(Constant::Bool(false));
                }
                5 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut stmts[cached.begin]
                    else {
                        panic!()
                    };
                    args[0] = Operand::Local(setter.result);
                }
                6 => {
                    let Statement::Eval(Rvalue::Call { args, .. }) = &mut stmts[cached.store]
                    else {
                        panic!()
                    };
                    args[1] = Operand::Const(Constant::Str("other".to_owned()));
                }
                7 => {
                    stmts.insert(cached.store + 1, stmts[cached.store].clone());
                }
                8 => {
                    stmts.insert(cached.begin, stmts[cached.begin].clone());
                }
                _ => unreachable!(),
            }
            if mutation <= 1 {
                assert!(
                    setter_proof(&program).is_ok(),
                    "old setter proof must still succeed for cross-group mutant {mutation}"
                );
                assert!(
                    property_proof(&program).is_ok(),
                    "old property proof must still succeed for cross-group mutant {mutation}"
                );
            }
            assert!(
                proof(&program).is_err(),
                "unrejected actual combined mutant {mutation}"
            );
        }
    }
}
