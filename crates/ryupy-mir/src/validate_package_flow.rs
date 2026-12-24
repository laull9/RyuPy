//! 实际包流站点、原生来源和动态导出同一闭图；不授予具名导入。
use crate::{
    Callee, Constant, ExportGuard, FnId, LinkedProgram, MirType, ModuleDef, ModuleExecutionKind,
    ModuleLocation, Operand, RuntimeFn, Rvalue, Statement,
};
use rustc_hash::FxHashSet;
use std::collections::BTreeSet;

fn kind(m: &ModuleDef) -> i32 {
    match m.location {
        ModuleLocation::SourceAbsolute(_) => 1,
        ModuleLocation::ExecutableRelative(_) => 2,
        _ => 0,
    }
}

fn legacy(p: &LinkedProgram, m: &ModuleDef, k: i32) -> bool {
    k != 0
        && kind(m) == k
        && m.execution == ModuleExecutionKind::LegacySingleton
        && m.file_backed_by_global
        && !p.candidate_modules.contains(&m.name)
        && p.modules.iter().filter(|(_, n)| n.name == m.name).count() == 1
        && m.instance_capabilities == Default::default()
}

fn ledger_calls(p: &LinkedProgram, init: FnId) -> Option<Vec<(RuntimeFn, Vec<Operand>)>> {
    let f = p.functions.iter().find(|(id, _)| *id == init)?.1;
    Some(
        f.body
            .blocks
            .iter()
            .flat_map(|(_, b)| b.stmts.iter())
            .filter_map(|s| {
                let (Statement::Eval(v) | Statement::Assign { value: v, .. }) = s else {
                    return None;
                };
                let Rvalue::Call {
                    callee: Callee::Runtime(op),
                    args,
                } = v
                else {
                    return None;
                };
                matches!(
                    op,
                    RuntimeFn::OpenFlowStar
                        | RuntimeFn::OpenHiddenFlowStar
                        | RuntimeFn::OpenAnnotationFlowStar
                        | RuntimeFn::OpenFacade
                )
                .then(|| (*op, args.clone()))
            })
            .collect(),
    )
}

pub(super) fn plan(p: &LinkedProgram) -> bool {
    if p.package_flow_sites.is_empty() {
        return true;
    }
    if p.external_provider.is_some() {
        return false;
    }
    let modules: rustc_hash::FxHashMap<_, _> = p.modules.iter().collect();
    let mut seen = FxHashSet::default();
    p.package_flow_sites.iter().all(|site| {
        let Some((owner,source))=modules.get(&site.owner).zip(modules.get(&site.source)) else {return false};
        let k=kind(owner);
        if !seen.insert((site.owner,site.site)) || site.site<0 || owner.init==source.init
            || !owner.is_package || source.is_package || owner.name!=owner.package || source.package!=owner.name
            || site.raw.is_empty() || !site.raw.bytes().all(|b|b.is_ascii_alphanumeric()||b==b'_')
            || source.name!=format!("{}.{}",owner.name,site.raw)
            || !legacy(p,owner,k) || !legacy(p,source,k)
            || site.keys.is_empty() || site.aliases.is_empty()
            || site.keys.iter().collect::<BTreeSet<_>>().len()!=site.keys.len()
            || site.aliases.iter().collect::<BTreeSet<_>>().len()!=site.aliases.len()
        {return false}
        let mut prefix=owner.name.as_str();
        while let Some((parent,_))=prefix.rsplit_once('.') {
            if !p.modules.iter().any(|(_,m)| m.name==parent && m.is_package && m.package==m.name && legacy(p,m,k)){return false}
            prefix=parent;
        }
        if !site.aliases.iter().all(|key| site.keys.contains(key) && {
            let mut exports=owner.exports.iter().filter(|e|e.name==*key);
            exports.next().is_some_and(|e|matches!(e.guard,ExportGuard::ValueSentinel)
                && p.globals.iter().any(|(id,g)|id==e.value && g.ty==MirType::Dynamic))
                && exports.next().is_none()
        }) {return false}
        let expected=match site.mode {
            1=>RuntimeFn::OpenFlowStar,
            2=>RuntimeFn::OpenHiddenFlowStar,
            3=>RuntimeFn::OpenAnnotationFlowStar,
            _=>return false,
        };
        ledger_calls(p,owner.init).is_some_and(|calls|calls.is_empty())
            && ledger_calls(p,source.init).is_some_and(|calls|matches!(&calls[..],[(op,args)]
                if *op==expected && matches!(&args[..],[Operand::Const(Constant::Str(n))] if n==&source.name)))
    })
}

pub(super) fn step(
    p: &LinkedProgram,
    function: FnId,
    statement: &Statement,
    value: &Rvalue,
    seen: &mut FxHashSet<(FnId, i64)>,
) -> bool {
    let Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::ImportPackageFlowStar),
        args,
    } = value
    else {
        return true;
    };
    let [
        Operand::Const(Constant::Str(owner)),
        Operand::Const(Constant::I64(site)),
        Operand::Const(Constant::Str(raw)),
        Operand::Const(Constant::I64(1)),
        Operand::Array(keys),
    ] = args.as_slice()
    else {
        return false;
    };
    matches!(statement, Statement::Eval(_))
        && p.package_flow_sites.iter().any(|s| {
            s.site == *site
                && s.raw == *raw
                && p.modules
                    .iter()
                    .any(|(id, m)| id == s.owner && m.init == function && m.name == *owner)
                && s.keys.len() == keys.len()
                && s.keys
                    .iter()
                    .zip(keys)
                    .all(|(n, k)| matches!(k,Operand::Const(Constant::Str(actual)) if actual==n))
        })
        && seen.insert((function, *site))
}
