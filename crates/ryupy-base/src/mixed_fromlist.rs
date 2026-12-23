//! 仅描述已解析身份的命名/星号事件，无包名策略。源码与最终链接各自提供输入，分别证明。
use std::collections::BTreeMap;
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum MixedFrom {
    Star,
    Copy(Vec<(String, String)>), // 单次读取本实例的实值，按顺序复制给各模块名。
    Module {
        root: bool,
        binding: [(String, String); 1],
    },
    Named(Vec<(String, String)>),
    Parent(Vec<(String, String)>),
}
impl MixedFrom {
    pub fn tape(&self) -> String {
        match self {
            Self::Star => "*".into(),
            Self::Module { root, binding } => format!(
                "{}{}~{}",
                if *root { "^" } else { "%" },
                binding[0].0,
                binding[0].1
            ),
            Self::Copy(v) | Self::Named(v) | Self::Parent(v) => {
                let prefix = if matches!(self, Self::Parent(_)) {
                    "@"
                } else if matches!(self, Self::Copy(_)) {
                    "="
                } else {
                    ""
                };
                format!(
                    "{prefix}{}",
                    v.iter()
                        .map(|(a, b)| format!("{a}~{b}"))
                        .collect::<Vec<_>>()
                        .join("+")
                )
            }
        }
    }
    pub fn names(&self) -> &[(String, String)] {
        match self {
            Self::Star => &[],
            Self::Module { binding, .. } => binding,
            Self::Copy(v) | Self::Named(v) | Self::Parent(v) => v,
        }
    }
    pub fn permits_key(s: &str) -> bool {
        !s.is_empty()
            && !s.chars().next().unwrap().is_ascii_digit()
            && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
            && !matches!(
                s,
                "__name__"
                    | "__dict__"
                    | "__package__"
                    | "__file__"
                    | "__cached__"
                    | "__builtins__"
                    | "__loader__"
                    | "__spec__"
                    | "__path__"
                    | "__class__"
                    | "__all__"
                    | "__getattr__"
                    | "__dir__"
                    | "__import__"
            )
    }
}
pub type MixedNodes = BTreeMap<usize, Vec<(usize, MixedFrom)>>;
/// 先排除真实加载回边，再把最早可触发每个节点的根站点沿拓扑传播。父读不是加载边。
pub fn prove_mixed(root: usize, nodes: &MixedNodes, first: &BTreeMap<String, usize>) -> bool {
    let Some(r) = nodes.get(&root) else {
        return false;
    };
    if r.is_empty() || nodes.len() > crate::MAX_PACKAGE_STAR_SITES + 1 {
        return false;
    }
    let mut indeg: BTreeMap<_, usize> = nodes.keys().map(|n| (*n, 0)).collect();
    let mut edges = 0;
    let mut has_star = false;
    let mut has_named = false;
    for (owner, row) in nodes {
        for (target, kind) in row {
            if matches!(kind, MixedFrom::Copy(_)) {
                return false;
            }
            edges += 1;
            if edges > crate::MAX_PACKAGE_STAR_SITES {
                return false;
            }
            if matches!(kind, MixedFrom::Module { .. }) {
                return false;
            }
            if !matches!(kind, MixedFrom::Star)
                && (kind.names().is_empty()
                    || kind.names().len() > 256
                    || kind
                        .names()
                        .iter()
                        .any(|(a, b)| !MixedFrom::permits_key(a) || !MixedFrom::permits_key(b)))
            {
                return false;
            }
            if matches!(kind, MixedFrom::Parent(_)) {
                if *target != root || *owner == root {
                    return false;
                }
                has_named = true;
                continue;
            }
            if *target == root {
                return false;
            }
            if matches!(kind, MixedFrom::Star) {
                has_star = true
            } else {
                has_named = true;
            }
            let Some(d) = indeg.get_mut(target) else {
                return false;
            };
            *d += 1;
        }
    }
    if !has_named || !has_star {
        return false;
    }
    let mut work = vec![root];
    let mut count = 0;
    let mut earliest = BTreeMap::new();
    let mut depth = BTreeMap::from([(root, 0usize)]);
    while let Some(n) = work.pop() {
        count += 1;
        for (site, (t, kind)) in nodes[&n].iter().enumerate() {
            if let MixedFrom::Parent(keys) = kind {
                let Some(start) = earliest.get(&n) else {
                    return false;
                };
                if keys
                    .iter()
                    .any(|(k, _)| first.get(k).is_none_or(|written| written > start))
                {
                    return false;
                }
                continue;
            }
            let start = if n == root { site } else { earliest[&n] };
            let arr = earliest.entry(*t).or_insert(usize::MAX);
            *arr = (*arr).min(start);
            let d = depth[&n] + 1;
            if d > 64 {
                return false;
            }
            let child = depth.entry(*t).or_insert(0);
            *child = (*child).max(d);
            let Some(deg) = indeg.get_mut(t) else {
                return false;
            };
            *deg -= 1;
            if *deg == 0 {
                work.push(*t)
            }
        }
    }
    count == nodes.len()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn longest_path_and_earliest_ancestor_dominate_all_readers() {
        for (depth, ok) in [(1, true), (63, true), (64, true), (65, false)] {
            let mut graph = MixedNodes::new();
            graph.insert(
                0,
                vec![
                    (1, MixedFrom::Named(vec![("a".into(), "x".into())])),
                    (1, MixedFrom::Star),
                ],
            );
            for i in 1..depth {
                graph.insert(i, vec![(i + 1, MixedFrom::Star)]);
            }
            graph.insert(
                depth,
                vec![(0, MixedFrom::Parent(vec![("known".into(), "alias".into())]))],
            );
            assert_eq!(
                prove_mixed(0, &graph, &BTreeMap::from([("known".into(), 0)])),
                ok
            );
            assert!(!prove_mixed(
                0,
                &graph,
                &BTreeMap::from([("known".into(), 1)])
            ));
        }
    }
    #[test]
    fn unreachable_cycle_unproven_target_and_reserved_name_refused() {
        let mut g = MixedNodes::from([
            (
                0,
                vec![
                    (1, MixedFrom::Named(vec![("a".into(), "b".into())])),
                    (1, MixedFrom::Star),
                ],
            ),
            (1, vec![]),
        ]);
        assert!(prove_mixed(0, &g, &BTreeMap::new()));
        g.insert(7, vec![(7, MixedFrom::Star)]);
        assert!(!prove_mixed(0, &g, &BTreeMap::new()));
        g.remove(&7);
        g.get_mut(&0).unwrap().push((5, MixedFrom::Star));
        assert!(!prove_mixed(0, &g, &BTreeMap::new()));
        assert!(!MixedFrom::permits_key("__loader__"));
        assert!(!MixedFrom::permits_key("0bad"));
    }
}
