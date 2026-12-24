//! 逐真实源码核销普通闭图的property setter；只允许原raw读、实际定义、单次调用、同键写入。
use super::combined_receipts::VerifiedNamespaceEvent;
use crate::modules::SourceModule;
use ryupy_base::{Ranged, TextRange};
use ryupy_hir::{LinkedPropertyAlias, LinkedPropertyPlan, LinkedPropertyUpdate};
use ryupy_mir::{
    Body, Callee, Constant, FnId, Function, FunctionCore, LocalId, Operand, Program, RuntimeFn,
    Rvalue, Statement,
};
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

pub(crate) fn validate(
    source: &SourceModule,
    program: &Program,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<Vec<VerifiedNamespaceEvent>> {
    let plans =
        ryupy_hir::linked_property_sites(&source.package, &source.parsed.module.body, family);
    validate_receipts(
        &source.text,
        &source.parsed.module.body,
        &plans,
        program.entry,
        &program.functions[program.entry],
        program.functions.iter(),
        family,
    )
}

enum Step<'a> {
    Initial { key: &'a str, range: TextRange },
    Update(&'a LinkedPropertyUpdate),
    Alias(&'a LinkedPropertyAlias),
}
impl Step<'_> {
    fn range(&self) -> TextRange {
        match self {
            Self::Initial { range, .. } => *range,
            Self::Update(s) => s.range,
            Self::Alias(s) => s.range,
        }
    }
    fn key(&self) -> &str {
        match self {
            Self::Initial { key, .. } => key,
            Self::Update(s) => &s.key,
            Self::Alias(s) => &s.target,
        }
    }
}

// 已有动态函数原始定义元数据源自真实AST不可变位置；不使用可变__name__或代码符号猜FuncId。
pub(super) fn actual_function(
    source: &str,
    class: &ast::StmtClassDef,
    range: TextRange,
    functions: &[(FnId, &Function)],
    source_file: &str,
) -> anyhow::Result<(FnId, String)> {
    let mut methods = class.body.iter().filter_map(|s| match s {
        ast::Stmt::FunctionDef(f) if f.range() == range => Some(f),
        _ => None,
    });
    let method = methods
        .next()
        .ok_or_else(|| anyhow::anyhow!("missing property source method"))?;
    anyhow::ensure!(methods.next().is_none(), "ambiguous source method");
    let [decorator] = method.decorator_list.as_slice() else {
        anyhow::bail!("wrong property source decorator")
    };
    let pos = decorator.expression.range().start().to_usize();
    let line = source
        .as_bytes()
        .get(..pos)
        .ok_or_else(|| anyhow::anyhow!("invalid property source range"))?
        .iter()
        .filter(|&&byte| byte == b'\n')
        .count()
        + 1;
    let qualname = format!("{}.{}", class.name, method.name);
    let mut ids = functions.iter().filter_map(|(id, f)| {
        (f.source_file == source_file
            && matches!(
                f.core,
                FunctionCore::Ordinary | FunctionCore::TypedWithGeneric { .. }
            )
            && f.definition
                .as_ref()
                .is_some_and(|d| d.lexical_qualname == qualname && d.firstlineno as usize == line))
        .then_some(*id)
    });
    let id = ids
        .next()
        .ok_or_else(|| anyhow::anyhow!("missing actual property definition ID"))?;
    anyhow::ensure!(
        ids.next().is_none(),
        "ambiguous actual property definition ID"
    );
    let key = match &decorator.expression {
        ast::Expr::Name(name) => name.id.to_string(),
        ast::Expr::Attribute(a) if a.attr.as_str() == "setter" => {
            let ast::Expr::Name(name) = a.value.as_ref() else {
                anyhow::bail!("property source not local")
            };
            name.id.to_string()
        }
        _ => anyhow::bail!("unknown property source decorator"),
    };
    Ok((id, key))
}

pub(super) fn single_assignment(body: &Body, local: LocalId) -> bool {
    body.blocks
        .iter()
        .flat_map(|(_, b)| &b.stmts)
        .filter(|s| matches!(s,Statement::Assign{dest,..} if *dest==local))
        .count()
        == 1
}

pub(super) fn validate_receipts<'a>(
    source: &str,
    body: &[ast::Stmt],
    plans: &[LinkedPropertyPlan],
    entry_id: FnId,
    entry: &Function,
    functions: impl Iterator<Item = (FnId, &'a Function)>,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<Vec<VerifiedNamespaceEvent>> {
    let functions: Vec<_> = functions.collect();
    let mut receipts = BTreeSet::new();
    for (fid, f) in &functions {
        for (bid, b) in f.body.blocks.iter() {
            for (i, stmt) in b.stmts.iter().enumerate() {
                let op = match stmt {
                    Statement::Assign {
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(op),
                                ..
                            },
                        ..
                    }
                    | Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(op),
                        ..
                    }) => *op,
                    _ => continue,
                };
                if op == RuntimeFn::CaptureLinkedPropertySetter {
                    anyhow::ensure!(
                        *fid == entry_id
                            && bid == entry.body.entry
                            && f.module_state.is_none()
                            && matches!(stmt, Statement::Assign { .. }),
                        "property capture outside ordinary module entry"
                    );
                    receipts.insert(i);
                }
            }
        }
    }
    let mut claimed = BTreeSet::new();
    let mut events = Vec::new();
    let statements = &entry.body.blocks[entry.body.entry].stmts;
    for plan in plans {
        let mut classes = body.iter().filter_map(|s| match s {
            ast::Stmt::ClassDef(c)
                if c.range() == plan.class_range && c.name.as_str() == plan.class =>
            {
                Some(c)
            }
            _ => None,
        });
        let class = classes
            .next()
            .ok_or_else(|| anyhow::anyhow!("missing property class AST"))?;
        anyhow::ensure!(classes.next().is_none(), "ambiguous property class AST");
        let proof = family
            .get(&plan.class)
            .ok_or_else(|| anyhow::anyhow!("missing property graph proof"))?;
        let mut created=statements.iter().enumerate().filter_map(|(i,s)|match s {
            Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::PrepareSiblingClass),args}}
                if matches!(args.as_slice(),[Operand::Const(Constant::Str(name)),Operand::Array(_),Operand::Const(Constant::Str(key))] if name==&plan.class && key==proof && key.starts_with("@linked:@live:"))=>Some((i,*dest)),_=>None,
        });
        let (created_index, receiver) = created
            .next()
            .ok_or_else(|| anyhow::anyhow!("missing actual property receiver"))?;
        anyhow::ensure!(
            created.next().is_none() && single_assignment(&entry.body, receiver),
            "ambiguous property receiver"
        );
        let own = Operand::Local(receiver);
        let mut finished=statements.iter().enumerate().filter_map(|(i,s)|matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::FinalizeOrdinaryClass),args}) if args==std::slice::from_ref(&own)).then_some(i));
        let end = finished
            .next()
            .ok_or_else(|| anyhow::anyhow!("missing ordinary property finalization"))?;
        anyhow::ensure!(
            finished.next().is_none() && created_index < end,
            "property finalize order mismatch"
        );
        let mut expected = Vec::new();
        let mut initials = BTreeSet::new();
        for update in &plan.updates {
            if initials.insert(update.initial.start()) {
                expected.push(Step::Initial {
                    key: &update.key,
                    range: update.initial,
                });
            }
            expected.push(Step::Update(update));
        }
        expected.extend(plan.aliases.iter().map(Step::Alias));
        expected.sort_by_key(|s| s.range().start());
        let keys: BTreeSet<_> = expected.iter().map(Step::key).collect();
        let stores:Vec<_>=statements[created_index+1..end].iter().enumerate().filter_map(|(offset,s)|match s {
            Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::SetAttr),args})
                if matches!(args.as_slice(),[Operand::Local(id),Operand::Const(Constant::Str(key)),_] if *id==receiver && keys.contains(key.as_str()))=>Some((created_index+1+offset,args)),_=>None,
        }).collect();
        anyhow::ensure!(
            stores.len() == expected.len(),
            "property namespace store count mismatch"
        );
        let mut current = BTreeMap::new();
        let mut last = created_index;
        for (step, (store, args)) in expected.into_iter().zip(stores) {
            let [
                _,
                Operand::Const(Constant::Str(key)),
                Operand::Local(result),
            ] = args.as_slice()
            else {
                anyhow::bail!("property store operand mismatch")
            };
            anyhow::ensure!(
                key == step.key() && store > last + 1 && single_assignment(&entry.body, *result),
                "property store order or identity mismatch"
            );
            let previous = &statements[store - 1];
            let source_range = step.range();
            let begin = match step {
                Step::Alias(a) => {
                    anyhow::ensure!(
                        current.get(a.key.as_str()) == Some(&a.generation),
                        "property alias has wrong captured generation"
                    );
                    anyhow::ensure!(
                        matches!(previous,Statement::Assign{dest,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ClassNamespaceGet),args}}
                        if dest==result && args==&[own.clone(),Operand::Const(Constant::Str(a.key.clone()))]),
                        "property alias must read raw current class namespace"
                    );
                    current.insert(a.target.as_str(), a.generation);
                    store - 1
                }
                other => {
                    let range = other.range();
                    let (method, decorator_key) =
                        actual_function(source, class, range, &functions, &entry.source_file)?;
                    let Statement::Assign {
                        dest,
                        value:
                            Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::CallValue),
                                args,
                            },
                    } = previous
                    else {
                        anyhow::bail!("property updater does not publish one actual call result")
                    };
                    let [
                        Operand::Local(callable),
                        Operand::Array(argv),
                        Operand::Array(names),
                        Operand::Array(values),
                    ] = args.as_slice()
                    else {
                        anyhow::bail!("property call has wrong actual arguments")
                    };
                    let [Operand::Local(raw_function)] = argv.as_slice() else {
                        anyhow::bail!("property accessor requires one actual function")
                    };
                    anyhow::ensure!(
                        dest == result
                            && names.is_empty()
                            && values.is_empty()
                            && single_assignment(&entry.body, *callable)
                            && single_assignment(&entry.body, *raw_function),
                        "property call/result identity mismatch"
                    );
                    let mut fn_creates=statements[last+1..store-1].iter().enumerate().filter_map(|(i,s)|matches!(s,Statement::Assign{dest,value:Rvalue::MakeFunction{func,..}} if dest==raw_function && *func==method).then_some(last+1+i));
                    let make = fn_creates.next().ok_or_else(|| {
                        anyhow::anyhow!("missing exact property function creation")
                    })?;
                    anyhow::ensure!(
                        fn_creates.next().is_none(),
                        "duplicate property function creation"
                    );
                    let mut captures = statements[last + 1..make].iter().enumerate().filter_map(
                        |(i, s)| match s {
                            Statement::Assign {
                                dest,
                                value:
                                    Rvalue::Call {
                                        callee: Callee::Runtime(op),
                                        args,
                                    },
                            } if dest == callable => Some((last + 1 + i, *op, args)),
                            _ => None,
                        },
                    );
                    let (capture, op, operands) = captures.next().ok_or_else(|| {
                        anyhow::anyhow!("missing exact property accessor capture")
                    })?;
                    anyhow::ensure!(
                        captures.next().is_none(),
                        "duplicate property accessor capture"
                    );
                    match other {
                        Step::Initial { .. } => anyhow::ensure!(
                            op == RuntimeFn::CaptureLinkedDescriptor
                                && operands
                                    == &[
                                        own.clone(),
                                        Operand::Const(Constant::Str(decorator_key)),
                                        Operand::Const(Constant::Bool(false))
                                    ],
                            "property initial descriptor source mismatch"
                        ),
                        Step::Update(u) => {
                            anyhow::ensure!(
                                current.get(u.key.as_str()) == Some(&u.previous)
                                    && decorator_key == u.key
                                    && op == RuntimeFn::CaptureLinkedPropertySetter
                                    && operands
                                        == &[
                                            own.clone(),
                                            Operand::Const(Constant::Str(u.key.clone()))
                                        ]
                                    && claimed.insert(capture),
                                "property setter predecessor or actual raw capture mismatch"
                            );
                        }
                        Step::Alias(_) => unreachable!(),
                    }
                    current.insert(key.as_str(), range);
                    capture
                }
            };
            events.push(VerifiedNamespaceEvent {
                class_range: plan.class_range,
                receiver,
                range: source_range,
                begin,
                store,
                target: key.clone(),
                result: *result,
            });
            last = store;
        }
    }
    anyhow::ensure!(
        claimed == receipts,
        "unclaimed linked property setter capture"
    );
    Ok(events)
}

#[cfg(test)]
mod tests {
    use super::*;
    const SOURCE: &str = "class Root:\n    @property\n    def value(self): return self.raw\n    original=value\n    @value.setter\n    def value(self,x): self.raw=x+1\n    middle=value\n    @value.setter\n    def value(self,x): self.raw=x+2\n    current=value\nclass Peer: pass\nclass Both(Root,Peer): pass\n";

    #[test]
    fn actual_compiled_property_setter_receipts_reject_mutations() {
        for mutation in 0..8 {
            let temp = crate::test_temp::Root::new("property-setter-receipts");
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
            let init = program
                .modules
                .iter()
                .find(|(_, m)| m.name == "__main__")
                .unwrap()
                .1
                .init;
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
            let plans = ryupy_hir::linked_property_sites("", &parsed.module.body, &family);
            assert_eq!(plans.len(), 1);
            assert_eq!(plans[0].updates.len(), 2);
            assert_eq!(plans[0].aliases.len(), 3);
            let proof = |p: &ryupy_mir::LinkedProgram| {
                validate_receipts(
                    SOURCE,
                    &parsed.module.body,
                    &plans,
                    init,
                    &p.functions[init],
                    p.functions.iter(),
                    &family,
                )
            };
            assert!(proof(&program).is_ok(), "actual linked property proof");
            let statements = &mut program.functions[init].body.blocks[bid].stmts;
            let capture = statements
                .iter()
                .position(|s| {
                    matches!(
                        s,
                        Statement::Assign {
                            value: Rvalue::Call {
                                callee: Callee::Runtime(RuntimeFn::CaptureLinkedPropertySetter),
                                ..
                            },
                            ..
                        }
                    )
                })
                .unwrap();
            let getter = statements[..capture]
                .iter()
                .find_map(|s| match s {
                    Statement::Assign {
                        dest,
                        value: Rvalue::MakeFunction { func, .. },
                    } => Some((*dest, *func)),
                    _ => None,
                })
                .unwrap();
            let (make, function) = statements
                .iter()
                .enumerate()
                .skip(capture + 1)
                .find_map(|(i, s)| match s {
                    Statement::Assign {
                        dest,
                        value: Rvalue::MakeFunction { .. },
                    } => Some((i, *dest)),
                    _ => None,
                })
                .unwrap();
            let call=statements.iter().enumerate().skip(make+1).find_map(|(i,s)|matches!(s,Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::CallValue),args},..} if args.get(1)==Some(&Operand::Array(vec![Operand::Local(function)]))).then_some(i)).unwrap();
            let alias = statements[..capture]
                .iter()
                .position(|s| {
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
            match mutation {
                0 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut statements[capture]
                    else {
                        panic!()
                    };
                    args[1] = Operand::Const(Constant::Str("original".to_owned()));
                }
                1 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut statements[capture]
                    else {
                        panic!()
                    };
                    args[0] = Operand::Local(getter.0);
                }
                2 => {
                    let Statement::Assign {
                        value: Rvalue::MakeFunction { func, .. },
                        ..
                    } = &mut statements[make]
                    else {
                        panic!()
                    };
                    *func = getter.1;
                }
                3 => {
                    let op = statements.remove(capture);
                    statements.insert(make, op);
                }
                4 => statements.push(statements[capture].clone()),
                5 => {
                    let Statement::Assign {
                        value: Rvalue::Call { args, .. },
                        ..
                    } = &mut statements[call]
                    else {
                        panic!()
                    };
                    args[1] = Operand::Array(vec![Operand::Local(getter.0)]);
                }
                6 => {
                    let Statement::Assign {
                        value: Rvalue::Call { callee, .. },
                        ..
                    } = &mut statements[alias]
                    else {
                        panic!()
                    };
                    *callee = Callee::Runtime(RuntimeFn::DynGetAttr);
                }
                7 => {
                    let moved = vec![statements.remove(alias), statements.remove(alias)];
                    statements.splice(call..call, moved);
                }
                _ => unreachable!(),
            }
            assert!(
                proof(&program).is_err(),
                "unrejected actual property mutant {mutation}"
            );
        }
    }
}
