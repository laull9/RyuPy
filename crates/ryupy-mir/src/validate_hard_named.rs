//! 只校验由原生真实程序产生的来源签发者、每次准备的文字参数与同一收据的顺序读取。
use crate::{
    Callee, Constant, LinkedProgram, LocalId, ModuleExecutionKind, ModuleLocation, Operand,
    RuntimeFn, Rvalue, Statement,
};
use std::collections::{BTreeSet, VecDeque};
pub(super) fn owners(p: &LinkedProgram) -> bool {
    p.hard_named_sources.iter().all(|n| {
        p.external_provider.is_none()
            && !p.candidate_modules.contains(n)
            && p.modules.iter().filter(|(_, m)| m.name == *n).count() == 1
            && p.modules.iter().any(|(_, m)| {
                m.name == *n
                    && m.execution == ModuleExecutionKind::LegacySingleton
                    && m.file_backed_by_global
                    && matches!(
                        m.location,
                        ModuleLocation::SourceAbsolute(_) | ModuleLocation::ExecutableRelative(_)
                    )
            })
    })
}
pub(super) type Pending<'a> = Option<(LocalId, VecDeque<&'a str>)>;
fn text(o: &Operand) -> Option<&str> {
    match o {
        Operand::Const(Constant::Str(s))
            if !s.is_empty() && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') =>
        {
            Some(s)
        }
        _ => None,
    }
}
pub(super) fn step<'a>(
    p: &LinkedProgram,
    function: crate::FnId,
    statement: &'a Statement,
    value: &'a Rvalue,
    pending: &mut Pending<'a>,
) -> bool {
    if let (Some((receipt, _)), Statement::Assign { dest, .. }) = (pending.as_ref(), statement)
        && receipt == dest
    {
        return false;
    }
    let Rvalue::Call {
        callee: Callee::Runtime(op),
        args,
    } = value
    else {
        return true;
    };
    match op {
        RuntimeFn::PrepareHardRelativeFromList => {
            let Statement::Assign { dest, .. } = statement else {
                return false;
            };
            let [
                Operand::Const(Constant::Str(caller)),
                Operand::Const(Constant::Str(raw)),
                Operand::Const(Constant::I64(level)),
                Operand::Array(keys),
                Operand::Const(Constant::Str(targets)),
            ] = args.as_slice()
            else {
                return false;
            };
            if pending.is_some()
                || *level < 1
                || keys.is_empty()
                || targets.is_empty()
                || !raw.is_empty()
                    && raw.split('.').any(|n| {
                        n.is_empty() || !n.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
                    })
            {
                return false;
            }
            let Some((i, module)) = p.modules.iter().find(|(_, m)| m.name == *caller) else {
                return false;
            };
            let fid = u32::from(function.into_raw()) as usize;
            if !p.hard_named_sources.contains(caller)
                || !p
                    .source_fn_ranges
                    .get(u32::from(i.into_raw()) as usize)
                    .is_some_and(|range| range.contains(&fid))
                || module.execution != ModuleExecutionKind::LegacySingleton
            {
                return false;
            }
            let Some(names): Option<VecDeque<&str>> = keys.iter().map(text).collect() else {
                return false;
            };
            let mut seen = BTreeSet::new();
            for row in targets.lines() {
                let Some((n, missing)) = row.split_once('\t') else {
                    return false;
                };
                let absent: Vec<_> = if missing.is_empty() {
                    vec![]
                } else {
                    missing.split(',').collect()
                };
                let Some((_, m)) = p.modules.iter().find(|(_, m)| m.name == n) else {
                    return false;
                };
                if !seen.insert(n)
                    || !p.hard_named_sources.contains(n)
                    || !raw.is_empty() && !n.ends_with(&format!(".{raw}"))
                {
                    return false;
                }
                let no: BTreeSet<&str> = absent.iter().copied().collect();
                if no.len() != absent.len()
                    || no.iter().any(|n| !names.contains(n))
                    || (!m.is_package && (!no.is_empty() || raw.is_empty()))
                    || m.is_package
                        && names.iter().any(|k| {
                            no.contains(k) == p.hard_named_sources.contains(&format!("{n}.{k}"))
                        })
                {
                    return false;
                }
                let mut ancestor = n;
                while let Some((parent, _)) = ancestor.rsplit_once('.') {
                    if !p.hard_named_sources.contains(parent) {
                        return false;
                    }
                    ancestor = parent;
                }
            }
            *pending = Some((*dest, names));
            true
        }
        RuntimeFn::PrepareHardNamedFromList => {
            let Statement::Assign { dest, .. } = statement else {
                return false;
            };
            let [
                Operand::Const(Constant::Str(owner)),
                Operand::Array(keys),
                Operand::Array(missing),
            ] = args.as_slice()
            else {
                return false;
            };
            if pending.is_some()
                || keys.len() < 2
                || !p.hard_named_sources.contains(owner)
                || !p
                    .modules
                    .iter()
                    .any(|(_, m)| m.name == *owner && m.is_package)
            {
                return false;
            }
            let Some(names): Option<VecDeque<&str>> = keys.iter().map(text).collect() else {
                return false;
            };
            let Some(absent): Option<BTreeSet<&str>> = missing.iter().map(text).collect() else {
                return false;
            };
            if absent.len() != missing.len()
                || !absent.iter().all(|s| names.contains(s))
                || !names.iter().all(|k| {
                    absent.contains(k) != p.hard_named_sources.contains(&format!("{owner}.{k}"))
                })
            {
                return false;
            }
            *pending = Some((*dest, names));
            true
        }
        RuntimeFn::ReadHardNamedFromList => {
            let [Operand::Local(src), key] = args.as_slice() else {
                return false;
            };
            let Some((receipt, queue)) = pending.as_mut() else {
                return false;
            };
            if receipt != src || queue.pop_front() != text(key) {
                return false;
            }
            if queue.is_empty() {
                *pending = None;
            }
            true
        }
        _ => true,
    }
}
