//! 混合图只沿真实子源码加载，读父包是已发布键访问而不是隐式发现子文件。
use super::*;
use ryupy_base::mixed_fromlist::{MixedFrom, MixedNodes, prove_mixed};
pub(super) fn collect<'a>(
    root: usize,
    name: &str,
    sources: &'a [SourceModule],
    endpoint: &impl Fn(&str, SourceKind) -> Result<(usize, &'a SourceModule)>,
    endpoints: &mut Vec<usize>,
) -> Result<BTreeMap<usize, DagNode>> {
    let mut nodes = BTreeMap::new();
    let mut topology = MixedNodes::new();
    let mut first = BTreeMap::new();
    let mut todo = vec![root];
    let mut seen = BTreeSet::from([root]);
    let mut total = 0;
    while let Some(i) = todo.pop() {
        let m = &sources[i];
        let proof = ryupy_hir::legacy_star::MixedNode::new(name, &m.name, &m.parsed)
            .context("混合节点真实来源或语句未证明")?;
        let mut sites = vec![];
        let mut kinds = vec![];
        let mut edges = vec![];
        for (n, k) in &proof.sites {
            total += 1;
            ensure!(
                total <= ryupy_base::MAX_PACKAGE_STAR_SITES,
                "混合图超出预算"
            );
            let t = if matches!(k, MixedFrom::Parent(_)) {
                root
            } else {
                let (j, _) = endpoint(n, SourceKind::ModuleFile)?;
                if seen.insert(j) {
                    todo.push(j);
                    endpoints.push(j);
                }
                j
            };
            sites.push(t);
            kinds.push(k.clone());
            edges.push((t, k.clone()));
        }
        if i == root {
            first = proof.first.clone();
        }
        topology.insert(i, edges);
        nodes.insert(
            i,
            DagNode {
                leaves: proof.targets(),
                class: proof.class,
                sites,
                kinds: Some(kinds),
            },
        );
    }
    ensure!(
        prove_mixed(root, &topology, &first),
        "混合图存在未证明回边或父键在首次可能读取前未发布"
    );
    Ok(nodes)
}
