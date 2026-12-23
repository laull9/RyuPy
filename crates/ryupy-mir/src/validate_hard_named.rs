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
    statement: &'a Statement,
    value: &'a Rvalue,
    pending: &mut Pending<'a>,
) -> bool {
    let Rvalue::Call {
        callee: Callee::Runtime(op),
        args,
    } = value
    else {
        return true;
    };
    match op {
        RuntimeFn::ImportHardDottedAlias => {
            let [Operand::Const(Constant::Str(full))] = args.as_slice() else {
                return false;
            };
            matches!(statement, Statement::Assign { .. })
                && full.contains('.')
                && std::iter::successors(Some(full.as_str()), |p| p.rsplit_once('.').map(|x| x.0))
                    .all(|n| {
                        p.hard_named_sources.contains(n)
                            && p.modules
                                .iter()
                                .any(|(_, m)| m.name == n && (n == full || m.is_package))
                    })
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
