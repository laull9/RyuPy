//! 跨层源链接独立于旧的直系 DAG；逐模块核验已登记实体、来源路径、实际入口及其站点常量。
use super::*;
use crate::{ModuleId, PackageStarDag, QualifiedTarget};
use ryupy_base::mixed_fromlist::MixedFrom;
use std::collections::{BTreeMap, BTreeSet};
pub(super) fn check(p: &LinkedProgram, g: &PackageStarDag, calls: usize) -> bool {
    proof(p, g, calls).is_some()
}
fn proof(p: &LinkedProgram, g: &PackageStarDag, calls: usize) -> Option<()> {
    if p.external_provider.is_some()
        || p.package_star_graph.is_some()
        || !(1..=1024).contains(&calls)
        || g.nodes.len() > 1024
        || p.entry == g.root
    {
        return None;
    }
    let all: BTreeMap<_, _> = p.modules.iter().collect();
    let functions: BTreeMap<_, _> = p.functions.iter().collect();
    let tags: BTreeMap<_, _> = g.mixed.as_ref()?.iter().map(|(i, k)| (*i, k)).collect();
    let nodes: BTreeMap<_, _> = g.nodes.iter().map(|(i, ss, c)| (*i, (ss, *c))).collect();
    let names: BTreeMap<_, _> = p
        .modules
        .iter()
        .map(|(i, m)| (m.name.as_str(), i))
        .collect();
    let root = all.get(&g.root)?;
    if names.len() != all.len()
        || nodes.len() != g.nodes.len()
        || tags.len() != nodes.len()
        || tags.len() != g.mixed.as_ref()?.len()
        || !root.is_package
        || root.name.split('.').count() != g.structural_ancestors.len() + 1
        || g.structural_ancestors.len() > 63
        || !nodes.contains_key(&g.root)
        || !root.name.split('.').all(valid)
        || nodes.contains_key(&p.entry)
    {
        return None;
    }

    fn path(loc: &ModuleLocation) -> Option<(&str, bool)> {
        match loc {
            ModuleLocation::SourceAbsolute(s) => Some((s, false)),
            ModuleLocation::ExecutableRelative(s) => Some((s, true)),
            _ => None,
        }
    }
    let (path_root, kind) = path(&root.location)?;
    let base = std::path::Path::new(path_root)
        .ancestors()
        .nth(2 + g.structural_ancestors.len())?;
    for ((dot, _), id) in root.name.match_indices('.').zip(&g.structural_ancestors) {
        let m = all.get(id)?;
        let c = m.instance_capabilities;
        let expected = &root.name[..dot];
        let (actual, k) = path(&m.location)?;
        if m.name != expected
            || !m.is_package
            || m.package != m.name
            || m.execution != ModuleExecutionKind::InstanceGlobals
            || !m.file_backed_by_global
            || !c.direct_globals
            || !c.package_globals
            || c.stable_star != Role::None
            || c.provider_namespace
            || c.entry_namespace
            || p.candidate_modules.contains(&m.name)
            || nodes.contains_key(id)
            || k != kind
            || base.join(expected.replace('.', "/")).join("__init__.py")
                != std::path::Path::new(actual)
            || functions.get(&m.init)?.module_state_source
                != Some(InstanceStateSource::ModuleEntryParameter)
            || functions.get(&m.init)?.instance_capabilities != c
            || crate::source_provenance::for_function(&p.globals, m.init).is_none()
        {
            return None;
        }
    }
    if let Some(occupied) = &g.registry_occupancy {
        if occupied.len() > 8192
            || occupied.iter().map(String::len).sum::<usize>() > 65536
            || !occupied.iter().all(|n| valid(n))
            || g.nodes.iter().any(|(id, _, _)| {
                all.get(id)
                    .and_then(|m| m.name.split('.').next())
                    .is_none_or(|top| !occupied.iter().any(|s| s == top))
            })
            || occupied.windows(2).any(|s| s[0] >= s[1])
            || !g.native_sites.values().any(|n| n.contains('.'))
        {
            return None;
        }
    }
    let mut total = 0usize;
    let mut all_sites = BTreeMap::new();
    for (owner, ord) in g.native_sites.keys() {
        if *ord >= tags.get(owner)?.len() {
            return None;
        }
    }
    let mut children = BTreeMap::new();
    let mut parents = BTreeMap::new();
    let mut inits = BTreeSet::new();
    for (&id, &m) in &all {
        if !inits.insert(m.init) {
            return None;
        }
        let c = m.instance_capabilities;
        let Some((sites, class)) = nodes.get(&id) else {
            if c.stable_star != Role::None {
                return None;
            }
            continue;
        };
        let keys = tags.get(&id)?;
        let resolved = g.qualified_targets(id, sites, keys.len())?;
        total += keys.len();
        if total > calls {
            return None;
        }
        let parts: Vec<_> = m.name.split('.').collect();
        if parts.len() > 64
            || (m.name != root.name
                && !m
                    .name
                    .strip_prefix(&root.name)
                    .is_some_and(|s| s.starts_with('.')))
            || !parts.iter().all(|v| valid(v))
        {
            return None;
        }
        let parent = if id == g.root {
            None
        } else if let Some((n, _)) = m.name.rsplit_once('.') {
            let a = *names.get(n)?;
            if !nodes.contains_key(&a) || !all.get(&a)?.is_package {
                return None;
            }
            Some(a)
        } else {
            if id != g.root {
                return None;
            }
            None
        };
        if let Some(up) = parent {
            children.insert((up, m.name.rsplit_once('.')?.1.to_owned()), id);
        }
        parents.insert(id, parent);
        let package = if m.is_package {
            m.name.as_str()
        } else {
            m.name.rsplit_once('.')?.0
        };
        if m.package != package
            || m.execution != ModuleExecutionKind::InstanceGlobals
            || !m.file_backed_by_global
            || p.candidate_modules.contains(&m.name)
            || c.stable_star != Role::QualifiedOrigin(keys.len() as u32)
            || c.provider_namespace
            || c.entry_namespace
            || c.package_globals != m.is_package
            || c.direct_globals != m.is_package
            || c.aot_class_guards != *class
            || (*class && m.is_package)
            || !c.relative_from_import
            || !c.ordinary_name_handlers
        {
            return None;
        }
        let (actual, actual_kind) = path(&m.location)?;
        let tail = m.name.replace('.', "/");
        let expected = if m.is_package {
            base.join(tail).join("__init__.py")
        } else {
            base.join(tail).with_extension("py")
        };
        if kind != actual_kind || expected != std::path::Path::new(actual) {
            return None;
        }
        for (&target, tag) in resolved.iter().zip(keys.iter()) {
            if !matches!(tag, MixedFrom::Star)
                && (tag.names().is_empty()
                    || tag.names().len() > 256
                    || !tag
                        .names()
                        .iter()
                        .all(|(n, a)| MixedFrom::permits_key(n) && MixedFrom::permits_key(a)))
            {
                return None;
            }
            if let MixedFrom::Copy(keys) = tag
                && (!g.value_flow
                    || !matches!(target,QualifiedTarget::Source(t) if t==id)
                    || keys.iter().any(|(key, _)| key != &keys[0].0))
            {
                return None;
            }
            if let MixedFrom::Module {
                root: root_binding,
                binding,
            } = tag
            {
                let QualifiedTarget::Source(t) = target else {
                    return None;
                };
                let target_name = all.get(&t)?.name.as_str();
                let key = if *root_binding {
                    target_name.split('.').next()?
                } else {
                    target_name.rsplit('.').next()?
                };
                if !g.module_values
                    || !g.structural_ancestors.is_empty()
                    || binding[0].0 != key
                    || (*root_binding && (!target_name.contains('.') || binding[0].1 != key))
                {
                    return None;
                }
            }
            match target {
                QualifiedTarget::Source(t) => {
                    if !nodes.contains_key(&t)
                        || (matches!(tag, MixedFrom::Parent(_))
                            && (!all.get(&t)?.is_package
                                || (id != t
                                    && !m.name.starts_with(&(all.get(&t)?.name.clone() + ".")))))
                    {
                        return None;
                    }
                }
                QualifiedTarget::Dictionary(n) => {
                    let first = n.split('.').next()?;
                    let dotted = n.contains('.');
                    if (dotted
                        && ((n.split('.').count() != 2
                            && !(g.registry_tree && n.split('.').count() <= 64))
                            || g.registry_occupancy.is_none()
                            || !n.split('.').all(valid)))
                        || (!dotted && !valid(n))
                        || names.contains_key(first)
                        || g.registry_occupancy
                            .as_ref()
                            .is_some_and(|v| v.iter().any(|k| k == first))
                        || n.starts_with("__")
                        || names.contains_key(n)
                        || p.candidate_modules
                            .iter()
                            .any(|v| v.split('.').next() == Some(first))
                        || !matches!(tag, MixedFrom::Named(_))
                        || tag.names().iter().any(|(x, _)| x.starts_with("__"))
                    {
                        return None;
                    }
                }
            }
        }
        let f = *functions.get(&m.init)?;
        if f.module_state_source != Some(InstanceStateSource::ModuleEntryParameter)
            || f.instance_capabilities != c
            || !f.body.regions.is_empty()
        {
            return None;
        }
        let bs: BTreeMap<_, _> = f.body.blocks.iter().collect();
        let mut seen = BTreeSet::new();
        let mut block = f.body.entry;
        let mut flow = effects::Flow::new(p, m.init, f.module_state?)?;
        let mut ord = 0;
        loop {
            if !seen.insert(block) {
                return None;
            }
            let b = bs.get(&block)?;
            for s in &b.stmts {
                match s {
                    Statement::Eval(Rvalue::Call {
                        callee:
                            Callee::Runtime(
                                op @ (RuntimeFn::InstanceImportMixedSite
                                | RuntimeFn::InstancePublishQualifiedValue
                                | RuntimeFn::InstanceImportModuleObject),
                            ),
                        args,
                    }) => {
                        let t = match resolved.get(ord)? {
                            QualifiedTarget::Source(id) => all.get(id)?.name.as_str(),
                            QualifiedTarget::Dictionary(n) => *n,
                        };
                        let k = keys.get(ord)?;
                        if matches!(k, MixedFrom::Copy(_))
                            != (*op == RuntimeFn::InstancePublishQualifiedValue)
                            || matches!(k, MixedFrom::Module { .. })
                                != (*op == RuntimeFn::InstanceImportModuleObject)
                        {
                            return None;
                        }
                        if !matches!(args.as_slice(),[Operand::Local(ctx),Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(src)),Operand::Const(Constant::I64(j)),Operand::Const(Constant::Str(recipe))] if Some(*ctx)==f.module_state && o==&m.name && src==t && *j==ord as i64 && recipe==&k.tape())
                        {
                            return None;
                        }
                        flow.after_import();
                        ord += 1;
                    }
                    Statement::Line(_) => {}
                    Statement::Assign { dest, value } => flow.assign(*dest, value)?,
                    Statement::Eval(value) => flow.eval(value)?,
                    _ => return None,
                }
            }
            match b.terminator {
                Terminator::Goto(next) => block = next,
                Terminator::Return(None) if ord == keys.len() && seen.len() == bs.len() => break,
                _ => return None,
            }
        }
        all_sites.insert(id, resolved);
    }
    if total != calls {
        return None;
    }
    // 身份与站点取自链接模块，独立于 source AST。冷绑定还会再次核对同一拓扑。
    struct Walk<'a> {
        rows: &'a BTreeMap<ModuleId, Vec<QualifiedTarget<'a>>>,
        tags: &'a BTreeMap<ModuleId, &'a Vec<MixedFrom>>,
        parents: &'a BTreeMap<ModuleId, Option<ModuleId>>,
        ancestor_search: bool,
        resolved_packages: BTreeSet<ModuleId>,
        children: &'a BTreeMap<(ModuleId, String), ModuleId>,
        states: BTreeMap<ModuleId, u8>,
        starred: BTreeSet<ModuleId>,
        pubs: BTreeMap<ModuleId, BTreeSet<String>>,
    }
    impl Walk<'_> {
        fn load(&mut self, id: ModuleId, depth: usize) -> Option<()> {
            if depth > 64 {
                return None;
            }
            if let Some(s) = self.states.get(&id) {
                return (*s == 2).then_some(());
            }
            if let Some(up) = self.parents[&id]
                && !self.states.contains_key(&up)
            {
                self.load(up, depth + 1)?;
                if self.states.get(&id) == Some(&2) {
                    return Some(());
                }
            }
            self.states.insert(id, 1);
            self.pubs.insert(id, BTreeSet::new());
            for (&target, k) in self.rows[&id].iter().zip(self.tags[&id].iter()) {
                if let MixedFrom::Module { .. } = k {
                    let QualifiedTarget::Source(t) = target else {
                        return None;
                    };
                    let mut route = Some(t);
                    while let Some(prefix) = route {
                        if self.states.get(&prefix) == Some(&1) {
                            let mut up = Some(id);
                            while up.is_some() && up != Some(prefix) {
                                up = up.and_then(|n| self.parents[&n]);
                            }
                            up?;
                            if !self.resolved_packages.contains(&prefix) {
                                return None;
                            }
                        }
                        route = self.parents[&prefix];
                    }
                    if self.states.get(&t) != Some(&1) {
                        self.load(t, depth + 1)?;
                    }
                } else if let MixedFrom::Copy(keys) = k {
                    if !self.starred.contains(&id) && !self.pubs[&id].contains(&keys.first()?.0) {
                        return None;
                    }
                } else if matches!(k, MixedFrom::Parent(_))
                    || matches!(target,QualifiedTarget::Source(t) if self.resolved_packages.contains(&t) && matches!(k,MixedFrom::Named(_)))
                {
                    let QualifiedTarget::Source(t) = target else {
                        return None;
                    };
                    let resolved = self.resolved_packages.contains(&t);
                    if resolved {
                        if self.states.get(&t) == Some(&1) {
                            let mut up = Some(id);
                            while up.is_some() && up != Some(t) {
                                up = up.and_then(|i| self.parents[&i]);
                            }
                            up?;
                        } else {
                            self.load(t, depth + 1)?;
                        }
                    } else if self.states.get(&t) != Some(&1) {
                        return None;
                    }
                    for (key, _) in k.names() {
                        if (t == id || self.ancestor_search)
                            && let Some(child) = self.children.get(&(t, key.clone()))
                        {
                            self.load(*child, depth + 1)?;
                        } else if (!resolved && t == id)
                            || (!(resolved && self.states[&t] == 2)
                                && !self.starred.contains(&t)
                                && !self.pubs[&t].contains(key))
                        {
                            return None;
                        }
                    }
                } else if let QualifiedTarget::Source(t) = target {
                    self.load(t, depth + 1)?;
                }
                let pubs = self.pubs.get_mut(&id)?;
                if matches!(k, MixedFrom::Star) {
                    self.starred.insert(id);
                } else {
                    pubs.extend(k.names().iter().map(|(_, a)| a.clone()));
                }
            }
            self.states.insert(id, 2);
            Some(())
        }
    }
    let mut w = Walk {
        rows: &all_sites,
        tags: &tags,
        parents: &parents,
        ancestor_search: g.ancestor_search,
        resolved_packages: nodes
            .keys()
            .copied()
            .filter(|id| g.package_fromlist && all[id].is_package)
            .collect(),
        children: &children,
        states: Default::default(),
        pubs: Default::default(),
        starred: Default::default(),
    };
    w.load(g.root, 0)?;
    (w.states.len() == nodes.len()).then_some(())
}
fn valid(s: &str) -> bool {
    !s.is_empty()
        && !s.as_bytes()[0].is_ascii_digit()
        && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
}
#[path = "qualified_origin_effects.rs"]
mod effects;
