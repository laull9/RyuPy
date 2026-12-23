//! 把源图独立签发的模块 ID 序列与实际程序实体、位置、调用参数和正常 CFG 逐一对照。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, ModuleLocation,
    Operand, RuntimeFn, Rvalue, Statement, Terminator,
};
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::StableStarRole as Role;
pub(super) fn validate(p: &LinkedProgram, calls: usize) -> bool {
    let Some(g) = &p.package_star_graph else {
        return false;
    };
    if p.external_provider.is_some()
        || !(1..=ryupy_base::MAX_PACKAGE_STAR_SITES).contains(&calls)
        || g.sites.len() != calls
        || p.entry == g.owner
    {
        return false;
    }
    let modules: FxHashMap<_, _> = p.modules.iter().collect();
    let Some(dst) = modules.get(&g.owner) else {
        return false;
    };
    if !dst.is_package
        || dst.name.is_empty()
        || dst.name.contains(['.', ','])
        || dst.name != dst.package
    {
        return false;
    }
    let expected: FxHashSet<_> = g.sites.iter().copied().collect();
    if expected.contains(&g.owner) || expected.contains(&p.entry) {
        return false;
    }
    let functions: FxHashMap<_, _> = p.functions.iter().collect();
    let mut names = FxHashSet::default();
    let mut inits = FxHashSet::default();
    for (id, m) in p.modules.iter() {
        if !names.insert(&m.name) || !inits.insert(m.init) {
            return false;
        }
        let caps = m.instance_capabilities;
        let role = if id == g.owner {
            Role::PackageGraphOwner(calls as u32)
        } else if expected.contains(&id) {
            Role::PackageGraphLeaf
        } else {
            if caps.stable_star != Role::None {
                return false;
            }
            continue;
        };
        let Some(init) = functions.get(&m.init) else {
            return false;
        };
        if init.module_state_source != Some(InstanceStateSource::ModuleEntryParameter)
            || init.instance_capabilities != caps
        {
            return false;
        }
        if caps.stable_star != role
            || caps.provider_namespace
            || caps.entry_namespace
            || caps.aot_class_guards
            || !caps.ordinary_name_handlers
            || !caps.relative_from_import
            || (id == g.owner) != caps.package_globals
            || (id == g.owner) != caps.direct_globals
            || m.execution != ModuleExecutionKind::InstanceGlobals
            || !m.file_backed_by_global
            || m.name == "__main__"
            || p.candidate_modules.contains(&m.name)
            || !matches!(
                m.location,
                ModuleLocation::SourceAbsolute(_) | ModuleLocation::ExecutableRelative(_)
            )
            || id != g.owner
                && (m.is_package
                    || m.package != dst.name
                    || !m.name.rsplit_once('.').is_some_and(|(owner, child)| {
                        owner == dst.name && !child.is_empty() && !child.contains(',')
                    }))
        {
            return false;
        }
    }
    let Some((_, f)) = p.functions.iter().find(|(id, _)| *id == dst.init) else {
        return false;
    };
    if !f.body.regions.is_empty()
        || f.module_state_source != Some(InstanceStateSource::ModuleEntryParameter)
        || f.instance_capabilities != dst.instance_capabilities
    {
        return false;
    }
    let blocks: FxHashMap<_, _> = f.body.blocks.iter().collect();
    let mut block = f.body.entry;
    let mut visited = FxHashSet::default();
    let mut next = 0;
    loop {
        if !visited.insert(block) {
            return false;
        }
        let Some(b) = blocks.get(&block) else {
            return false;
        };
        for s in &b.stmts {
            let Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceImportPackageGraphStar),
                args,
            }) = s
            else {
                continue;
            };
            let Some(src) = g.sites.get(next).and_then(|id| modules.get(id)) else {
                return false;
            };
            if !matches!(args.as_slice(),[Operand::Local(c),Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(n)),Operand::Const(Constant::I64(i))]
                if Some(*c)==f.module_state && o==&dst.name && n==&src.name && *i==next as i64)
            {
                return false;
            }
            next += 1;
        }
        match b.terminator {
            Terminator::Goto(to) => block = to,
            Terminator::Return(None) => return next == calls && visited.len() == blocks.len(),
            _ => return false,
        }
    }
}
