//! 独立核查整图与每个原生模块入口的真实 CFG；叶子类能力不能由调用本身声明。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, ModuleLocation,
    Operand, RuntimeFn, Rvalue, Statement, Terminator,
};
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::StableStarRole as Role;
#[path = "validate_qualified_origins.rs"]
mod qualified;
pub(super) fn validate(p: &LinkedProgram, calls: usize) -> bool {
    let Some(g) = &p.package_star_dag else {
        return false;
    };
    if (g.value_flow && (!g.ancestor_search || !g.qualified))
        || (g.registry_tree && !g.value_flow)
        || (g.package_fromlist && !g.registry_tree)
        || (g.module_values && !g.package_fromlist)
    {
        return false;
    }
    if g.qualified {
        return qualified::check(p, g, calls);
    }
    if g.ancestor_search
        || g.registry_occupancy.is_some()
        || !g.structural_ancestors.is_empty()
        || !g.native_sites.is_empty()
        || p.external_provider.is_some()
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
    use ryupy_base::mixed_fromlist::{MixedFrom, MixedNodes, prove_mixed};
    let mut first = std::collections::BTreeMap::new();
    let ix = |id: crate::ModuleId| id.into_raw().into_u32() as usize;
    let tags = g.mixed.as_ref().map(|items| {
        items
            .iter()
            .map(|(i, k)| (*i, k))
            .collect::<FxHashMap<_, _>>()
    });
    let mut topology = MixedNodes::new();
    if let Some(rows) = &tags {
        if rows.len() != g.nodes.len() || rows.len() != g.mixed.as_ref().map_or(0, Vec::len) {
            return false;
        }
        for (i, ss, _) in &g.nodes {
            let Some(tags) = rows.get(i) else {
                return false;
            };
            if tags.len() != ss.len() {
                return false;
            }
            topology.insert(
                ix(*i),
                ss.iter()
                    .zip(tags.iter())
                    .map(|(j, k)| (ix(*j), k.clone()))
                    .collect(),
            );
        }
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
        for (index, t) in sites.iter().enumerate() {
            if tags
                .as_ref()
                .is_some_and(|rows| matches!(rows[id][index], MixedFrom::Parent(_)))
            {
                continue;
            }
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
        for (index, t) in by_id[&id].0.iter().enumerate() {
            if tags
                .as_ref()
                .is_some_and(|rows| matches!(rows[&id][index], MixedFrom::Parent(_)))
            {
                continue;
            }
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
            || caps.stable_star
                != if tags.is_some() {
                    Role::PackageMixedNode(sites.len() as u32)
                } else {
                    Role::PackageDagNode(sites.len() as u32)
                }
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
                if let Some(rows) = &tags {
                    if pkg
                        && let Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceStoreName),
                            args,
                        }) = s
                        && let [Operand::Local(st), Operand::Const(Constant::Str(key)), _] =
                            &args[..]
                        && Some(*st) == f.module_state
                    {
                        first.entry(key.clone()).or_insert(next);
                    }
                    if let Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportMixedSite),
                        args,
                    }) = s
                    {
                        let Some(kind) = rows[&id].get(next) else {
                            return false;
                        };
                        let Some(target) = sites.get(next).and_then(|i| modules.get(i)) else {
                            return false;
                        };
                        if !matches!(args.as_slice(),[Operand::Local(c),Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(n)),Operand::Const(Constant::I64(i)),Operand::Const(Constant::Str(recipe))] if Some(*c)==f.module_state && o==&m.name && n==&target.name && *i==next as i64 && recipe==&kind.tape())
                        {
                            return false;
                        }
                        next += 1;
                        if pkg {
                            for (_, alias) in kind.names() {
                                first.entry(alias.clone()).or_insert(next);
                            }
                        }
                    }
                    continue;
                }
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
    tags.is_none() || prove_mixed(ix(g.root), &topology, &first)
}
