//! 静态图预筛不是权限。只为可能参与普通 MI 的源码求 HIR 证明，完整有限祖先图逐一核销。
use super::{Key, Plans};
use crate::modules::SourceModule;
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

#[path = "linked_reexports.rs"]
mod reexports;
use reexports::Reexports;

const MAX_NODES: usize = 128;
const MAX_EDGES: usize = 256;
type Graph = BTreeMap<Key, Vec<Key>>;

fn named_bases(c: &ast::StmtClassDef) -> Option<&[ast::Expr]> {
    let args = c.arguments.as_ref().map_or(&[][..], |a| a.args.as_ref());
    if c.arguments.as_ref().is_some_and(|a| !a.keywords.is_empty())
        || args.len() > ryupy_hir::ORDINARY_GRAPH_BASE_LIMIT
        || args
            .iter()
            .any(|a| !matches!(a, ast::Expr::Name(_) | ast::Expr::Attribute(_)))
    {
        return None;
    }
    Some(args)
}

// 此层只为索引减少不相关模块扫描，包含重复/后来重绑也不会签发任何票据。
fn hints<'a>(
    s: &'a SourceModule,
    out: &mut Graph,
    exports: &mut Reexports<'a>,
    seeds: &mut Vec<Key>,
) {
    let mut has_class = false;
    let mut bindings = BTreeMap::new();
    let mut modules = BTreeMap::new();
    for stmt in &s.parsed.module.body {
        match stmt {
            ast::Stmt::Import(_) => {
                for r in ryupy_hir::imports::collect_imports(std::slice::from_ref(stmt), &s.package)
                {
                    if !r.bind_root && !r.module.contains('.') {
                        modules.insert(r.bind, r.module);
                    }
                }
            }
            ast::Stmt::ImportFrom(_) => {
                for r in ryupy_hir::imports::collect_imports(std::slice::from_ref(stmt), &s.package)
                {
                    if let Some(name) = r.name {
                        bindings.insert(r.bind, (r.module, name));
                    }
                }
            }
            ast::Stmt::ClassDef(c) => {
                has_class = true;
                let me = (s.name.clone(), c.name.to_string());
                if let Some(args) = named_bases(c)
                    && let Some(parents) = args
                        .iter()
                        .map(|a| {
                            if let ast::Expr::Attribute(a) = a
                                && let ast::Expr::Name(n) = a.value.as_ref()
                            {
                                return Some((
                                    modules.get(n.id.as_str())?.clone(),
                                    a.attr.to_string(),
                                ));
                            }
                            let ast::Expr::Name(n) = a else { return None };
                            bindings.get(n.id.as_str()).cloned()
                        })
                        .collect::<Option<Vec<_>>>()
                {
                    if parents.len() >= 2 {
                        seeds.push(me.clone());
                    }
                    out.insert(me.clone(), parents);
                }
                bindings.insert(c.name.to_string(), me);
            }
            _ => {}
        }
    }
    if !has_class {
        exports.offer(s);
    }
}
fn reachable(graph: &Graph, seeds: &[Key]) -> BTreeSet<Key> {
    let mut todo = seeds.to_vec();
    let mut seen = BTreeSet::new();
    while let Some(key) = todo.pop() {
        if seen.insert(key.clone())
            && let Some(next) = graph.get(&key)
        {
            todo.extend(next.iter().cloned());
        }
    }
    seen
}
fn close(
    key: &Key,
    graph: &Graph,
    closed: &mut BTreeSet<Key>,
    active: &mut BTreeSet<Key>,
    edges: &mut usize,
) -> bool {
    if closed.contains(key) {
        return true;
    }
    let Some(parents) = graph.get(key) else {
        return false;
    };
    if closed.len() + active.len() >= MAX_NODES || !active.insert(key.clone()) {
        return false;
    }
    *edges += parents.len();
    if *edges > MAX_EDGES
        || !parents
            .iter()
            .all(|p| close(p, graph, closed, active, edges))
    {
        return false;
    }
    active.remove(key);
    closed.insert(key.clone());
    true
}
// 入口只扩展已证同源闭图。重复、冗余直接祖先或两个已MI分支合流仍沿旧拒绝，
// 不在编译器重新实现 C3；被选择的合法实际父图由原运行时入口重新计算。
fn entry_edges(graph: &Graph, closed: &BTreeSet<Key>) -> bool {
    for key in closed {
        let parents = &graph[key];
        if parents.len() < 2 {
            continue;
        }
        if parents.iter().collect::<BTreeSet<_>>().len() != parents.len() {
            return false;
        }
        let ancestors: Vec<_> = parents
            .iter()
            .map(|parent| reachable(graph, std::slice::from_ref(parent)))
            .collect();
        if parents.iter().enumerate().any(|(i, parent)| {
            ancestors
                .iter()
                .enumerate()
                .any(|(j, tree)| i != j && tree.contains(parent))
        }) || ancestors
            .iter()
            .filter(|tree| tree.iter().any(|node| graph[node].len() >= 2))
            .count()
            > 1
        {
            return false;
        }
    }
    true
}

fn entry_plan(source: &SourceModule) -> BTreeMap<String, String> {
    if source.kind != crate::modules::SourceKind::Entry
        || source.name != "__main__"
        || !source.package.is_empty()
    {
        return BTreeMap::new();
    }
    let body = &source.parsed.module.body;
    if !body.iter().any(|stmt| {
        matches!(stmt, ast::Stmt::ClassDef(c) if named_bases(c).is_some_and(|b| b.len() >= 2))
    }) {
        return BTreeMap::new();
    }
    let graph: Graph = ryupy_hir::entry_local_graph_candidates(&source.name, &source.package, body)
        .into_iter()
        .map(|(name, parents)| ((source.name.clone(), name), parents))
        .collect();
    let seeds: Vec<_> = graph
        .iter()
        .filter_map(|(key, parents)| (parents.len() >= 2).then_some(key.clone()))
        .collect();
    let mut backward = Graph::new();
    for (key, parents) in &graph {
        for parent in parents {
            backward
                .entry(parent.clone())
                .or_default()
                .push(key.clone());
        }
    }
    let mut chosen = BTreeSet::new();
    for key in reachable(&backward, &seeds) {
        let mut closed = BTreeSet::new();
        if close(&key, &graph, &mut closed, &mut BTreeSet::new(), &mut 0)
            && entry_edges(&graph, &closed)
        {
            chosen.extend(closed);
        }
    }
    // 只为旧兄弟入口不能覆盖的完整普通声明引入新计划；旧纯兄弟路径保持原 ABI。
    // 若新旧候选未全部闭合，不抢占共享根，也不把旧部分声明移到第二种签发入口。
    let siblings = ryupy_hir::aot_sibling_candidates(body);
    if !chosen.iter().any(|key| !siblings.contains_key(&key.1))
        || siblings
            .keys()
            .any(|name| !chosen.contains(&(source.name.clone(), name.clone())))
    {
        return BTreeMap::new();
    }
    chosen
        .into_iter()
        .map(|key| {
            let ordered = std::iter::once(&key)
                .chain(graph[&key].iter())
                .map(|(module, name)| format!("{module}#{name}"))
                .collect::<Vec<_>>()
                .join(",");
            (key.1, format!("@linked:@live:{ordered}"))
        })
        .collect()
}

pub(super) fn plan<'a>(
    inputs: &[&'a SourceModule],
    cx: &super::transits::inputs::Inputs<'a>,
    captures: &mut super::transits::Captures,
) -> Plans {
    let mut selected = Plans::new();
    for source in inputs.iter().filter(|s| s.name == "__main__") {
        let family = entry_plan(source);
        if !family.is_empty() {
            selected.insert(source.name.clone(), family);
        }
    }
    let sources: Vec<_> = inputs
        .iter()
        .copied()
        .filter(|s| s.name != "__main__" && !s.candidate && s.parse_diagnostics.is_empty())
        .collect();
    // 普通无多基项目不建立导入索引、完整绑定表或祖先图。
    if !sources.iter().any(|s| {
        s.parsed.module.body.iter().any(
            |st| matches!(st,ast::Stmt::ClassDef(c) if named_bases(c).is_some_and(|b|b.len()>=2)),
        )
    }) {
        return selected;
    }
    let (mut raw, mut exports, mut seeds) = (Graph::new(), Reexports::default(), vec![]);
    for s in &sources {
        hints(s, &mut raw, &mut exports, &mut seeds);
    }
    // 包只放进透明转发表，不参与 hints()/候选类定义扫描。真正普通类始终由原路径证明。
    let packages = if cx.resources.is_some() {
        let possible: BTreeSet<_> = cx
            .sources
            .iter()
            .filter(|s| s.kind == crate::modules::SourceKind::Package)
            .map(|s| s.name.as_str())
            .collect();
        if !possible.is_empty()
            && raw
                .values()
                .flatten()
                .any(|k| exports.reaches_package(k, &possible))
        {
            super::transits::inputs::eligible(cx)
        } else {
            Vec::new()
        }
    } else {
        Vec::new()
    };
    let names: BTreeSet<&str> = packages.iter().map(|s| s.name.as_str()).collect();
    let by_name = if packages.is_empty() {
        BTreeMap::new()
    } else {
        BTreeMap::from_iter(
            sources
                .iter()
                .chain(&packages)
                .map(|s| (s.name.as_str(), *s)),
        )
    };
    for pkg in packages {
        exports.offer(pkg);
    }
    let mut requirements = BTreeMap::new();
    let mut unproved_imports = BTreeSet::new();
    let mut backward = Graph::new();
    let forward = raw
        .into_iter()
        .filter_map(|(key, parents)| {
            let actual = exports.origins(parents)?;
            for parent in &actual {
                backward
                    .entry(parent.clone())
                    .or_default()
                    .push(key.clone());
            }
            Some((key, actual))
        })
        .collect();
    let descendants = reachable(&backward, &seeds);
    let mut relevant = reachable(&forward, &seeds);
    relevant.extend(descendants.iter().cloned());
    let modules: BTreeSet<_> = relevant.iter().map(|(m, _)| m.as_str()).collect();
    let mut graph = Graph::new();
    for s in sources.iter().filter(|s| modules.contains(s.name.as_str())) {
        for (name, edges) in
            ryupy_hir::linked_graph_candidates(&s.name, &s.package, &s.parsed.module.body)
        {
            let key = (s.name.clone(), name);
            if !relevant.contains(&key) {
                continue;
            }
            if names.is_empty() {
                if let Some(edges) = exports.origins(edges) {
                    graph.insert(key, edges);
                }
            } else if let Some(actual) = exports.origins(edges.clone())
                && let Some((sites, absolute)) =
                    exports.requirements(&s.name, &edges, &names, &by_name)
            {
                if !absolute {
                    unproved_imports.insert(key.clone());
                }
                if !sites.is_empty() {
                    requirements.insert(key.clone(), sites);
                }
                graph.insert(key, actual);
            }
        }
    }
    let mut chosen = BTreeSet::new();
    // 每个完整连通祖先集独立预算。菱形的共享远祖按节点核一次，重边仍逐项计数。
    for key in descendants {
        let mut closed = BTreeSet::new();
        if close(&key, &graph, &mut closed, &mut BTreeSet::new(), &mut 0)
            && closed.iter().any(|c| graph[c].len() >= 2)
            // 只限制新增包分量：其每条具名取得基类的边（含兄弟祖先）都须证明使用绝对导入。
            // Legacy 历史路径丢弃 __package__ 的动态语义；终点对象/当前元数据不能反证中途重定向。
            && (!closed.iter().any(|c| requirements.contains_key(c))
                || closed.is_disjoint(&unproved_imports))
        {
            chosen.extend(closed);
        }
    }
    for k in chosen {
        if let Some(sites) = requirements.remove(&k) {
            for (owner, ranges) in sites {
                captures.entry(owner).or_default().extend(ranges);
            }
        }
        let ordered = std::iter::once(&k)
            .chain(graph[&k].iter())
            .map(|(m, n)| format!("{m}#{n}"))
            .collect::<Vec<_>>()
            .join(",");
        selected
            .entry(k.0)
            .or_default()
            .insert(k.1, format!("@linked:@live:{ordered}"));
    }
    selected
}

#[cfg(test)]
mod limits {
    use super::*;
    fn key(i: usize) -> Key {
        ("owner".into(), i.to_string())
    }
    fn ok(graph: &Graph, tip: usize) -> bool {
        close(
            &key(tip),
            graph,
            &mut BTreeSet::new(),
            &mut BTreeSet::new(),
            &mut 0,
        )
    }
    #[test]
    fn count_unique_nodes_but_every_ordered_edge_and_never_follow_cycles() {
        let mut g = Graph::new();
        g.insert(key(0), vec![]);
        for i in 1..129 {
            g.insert(key(i), vec![key(i - 1)]);
        }
        assert!(ok(&g, 127));
        assert!(!ok(&g, 128));
        g.insert(key(1), vec![key(1)]);
        assert!(!ok(&g, 2));
        let mut g = Graph::new();
        g.insert(key(0), vec![]);
        for i in 1..=32 {
            g.insert(key(i), vec![key(i - 1); 8]);
        }
        assert!(ok(&g, 32));
        g.insert(key(33), vec![key(32)]);
        assert!(!ok(&g, 33));
    }
}
