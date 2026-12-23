//! 独立核查整图与每个原生模块入口的真实 CFG；叶子类能力不能由调用本身声明。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, ModuleLocation,
    Operand, RuntimeFn, Rvalue, Statement, Terminator,
};
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::StableStarRole as Role;
pub(super) fn validate(p: &LinkedProgram, calls: usize) -> bool {
    let Some(g) = &p.package_star_dag else {
        return false;
    };
    if p.external_provider.is_some()
        || p.package_star_graph.is_some()
        || !(1..=ryupy_base::MAX_PACKAGE_STAR_SITES).contains(&calls)
        || g.nodes.len() > calls + 1
        || p.entry == g.root
    {
        return false;
    }
    let modules: FxHashMap<_, _> = p.modules.iter().collect();
    let funcs: FxHashMap<_, _> = p.functions.iter().collect();
    let by_id: FxHashMap<_, _> = g
        .nodes
        .iter()
        .map(|(id, sites, class)| (*id, (sites, *class)))
        .collect();
    let Some(root) = modules.get(&g.root) else {
        return false;
    };
    if root.name.is_empty()
        || root.name.contains(['.', ',', '|', ';'])
        || root.name != root.package
        || !root.is_package
        || by_id.len() != g.nodes.len()
        || !by_id.contains_key(&g.root)
        || by_id.contains_key(&p.entry)
    {
        return false;
    }
    let mut deg: FxHashMap<_, usize> = by_id.keys().map(|id| (*id, 0)).collect();
    let mut total = 0usize;
    for (id, sites, _) in &g.nodes {
        if !modules.contains_key(id) {
            return false;
        }
        total += sites.len();
        if total > calls {
            return false;
        }
        for t in sites {
            let Some(n) = deg.get_mut(t) else {
                return false;
            };
            if *t == g.root {
                return false;
            }
            *n += 1;
        }
    }
    if total != calls {
        return false;
    }
    let mut work = vec![g.root];
    let mut reached = 0;
    while let Some(id) = work.pop() {
        reached += 1;
        for t in by_id[&id].0 {
            let Some(n) = deg.get_mut(t) else {
                return false;
            };
            *n -= 1;
            if *n == 0 {
                work.push(*t);
            }
        }
    }
    if reached != g.nodes.len() {
        return false;
    }
    let mut names = FxHashSet::default();
    let mut inits = FxHashSet::default();
    for (id, m) in p.modules.iter() {
        if !names.insert(&m.name) || !inits.insert(m.init) {
            return false;
        }
        let caps = m.instance_capabilities;
        let Some(&(sites, class)) = by_id.get(&id) else {
            if caps.stable_star != Role::None {
                return false;
            }
            continue;
        };
        let pkg = id == g.root;
        if m.name == "__main__"
            || m.is_package != pkg
            || m.package != root.name
            || (!pkg
                && !m.name.rsplit_once('.').is_some_and(|(n, c)| {
                    n == root.name
                        && !c.is_empty()
                        && c != "__init__"
                        && !c.contains([',', ';', '|'])
                }))
            || pkg && class
            || m.execution != ModuleExecutionKind::InstanceGlobals
            || !m.file_backed_by_global
            || p.candidate_modules.contains(&m.name)
            || !matches!(
                m.location,
                ModuleLocation::SourceAbsolute(_) | ModuleLocation::ExecutableRelative(_)
            )
            || caps.stable_star != Role::PackageDagNode(sites.len() as u32)
            || caps.provider_namespace
            || caps.entry_namespace
            || !caps.relative_from_import
            || !caps.ordinary_name_handlers
            || caps.package_globals != pkg
            || caps.direct_globals != pkg
            || caps.aot_class_guards != class
        {
            return false;
        }
        let Some(f) = funcs.get(&m.init) else {
            return false;
        };
        if f.module_state_source != Some(InstanceStateSource::ModuleEntryParameter)
            || f.instance_capabilities != caps
            || !f.body.regions.is_empty()
        {
            return false;
        }
        let blocks: FxHashMap<_, _> = f.body.blocks.iter().collect();
        let mut seen = FxHashSet::default();
        let mut b = f.body.entry;
        let mut next = 0;
        loop {
            if !seen.insert(b) {
                return false;
            }
            let Some(block) = blocks.get(&b) else {
                return false;
            };
            for s in &block.stmts {
                let Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::InstanceImportPackageDagStar),
                    args,
                }) = s
                else {
                    continue;
                };
                let Some(target) = sites.get(next).and_then(|id| modules.get(id)) else {
                    return false;
                };
                if !matches!(args.as_slice(),[Operand::Local(c),Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(n)),Operand::Const(Constant::I64(i))] if Some(*c)==f.module_state && o==&m.name && n==&target.name && *i==next as i64)
                {
                    return false;
                }
                next += 1;
            }
            match block.terminator {
                Terminator::Goto(to) => b = to,
                Terminator::Return(None) if next == sites.len() && seen.len() == blocks.len() => {
                    break;
                }
                _ => return false,
            }
        }
    }
    true
}
