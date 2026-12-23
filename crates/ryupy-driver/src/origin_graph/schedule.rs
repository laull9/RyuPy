//! 对已解析源码图做冷加载顺序检查；完整包路径必须先完成祖先，父包可在此期间先加载目标。
//! 活跃父包读取只记录已执行过的明确命名发布。缓存、当前对象和值必须由真实运行期再次核验。
use super::*;
#[derive(Debug, PartialEq, Eq, Serialize)]
pub(super) enum Event {
    Enter(usize),
    Cached(usize),
    CompletedByAncestor(usize),
    Site(usize, usize),
    NativeRequest(usize, usize, String),
    ReadActive(usize, usize, Vec<String>),
    Exit(usize),
}
struct Walk<'a> {
    graph: &'a BTreeMap<usize, Origin>,
    package_fromlist: bool,
    state: BTreeMap<usize, u8>,
    // 先前星号只说明某键可由现场证明；不授予任何实际读权。
    starred: BTreeSet<usize>,
    bound: BTreeMap<usize, BTreeSet<String>>,
    events: Vec<Event>,
}
impl Walk<'_> {
    fn load(&mut self, id: usize, depth: usize) -> Result<()> {
        ensure!(depth < 64 && self.events.len() < 8192, "超出来源路径预算");
        match self.state.get(&id) {
            Some(2) => {
                self.events.push(Event::Cached(id));
                return Ok(());
            }
            Some(_) => anyhow::bail!("未证明的环：{}", self.graph[&id].name),
            None => {}
        }
        if let Some(p) = self.graph[&id].parent {
            // 结构性祖先搜索允许当前初始化中的包；显式来源边仍不能因此接受一般环。
            if !self.state.contains_key(&p) {
                self.load(p, depth + 1)?;
            }
            if self.state.get(&id) == Some(&2) {
                self.events.push(Event::CompletedByAncestor(id));
                return Ok(());
            }
        }
        self.state.insert(id, 1);
        self.events.push(Event::Enter(id));
        for (ordinal, site) in self.graph[&id].sites.iter().enumerate() {
            self.events.push(Event::Site(id, ordinal));
            let target = match &site.target {
                Target::Object(t, _) => {
                    let mut route = Some(*t);
                    while let Some(prefix) = route {
                        if self.state.get(&prefix) == Some(&1) {
                            let mut up = Some(id);
                            while up.is_some() && up != Some(prefix) {
                                up = up.and_then(|n| self.graph[&n].parent);
                            }
                            ensure!(
                                up.is_some() && self.graph[&prefix].is_package,
                                "普通 import 不可途经正在初始化的非结构祖先"
                            );
                        }
                        route = self.graph[&prefix].parent;
                    }
                    if self.state.get(t) != Some(&1) {
                        self.load(*t, depth + 1)?;
                    }
                    self.bound
                        .entry(id)
                        .or_default()
                        .insert(site.names[0].1.clone());
                    continue;
                }
                Target::Binding => {
                    let (source, _) = site.names.first().context("无模块值 RHS")?;
                    ensure!(
                        self.starred.contains(&id)
                            || self
                                .bound
                                .get(&id)
                                .is_some_and(|keys| keys.contains(source)),
                        "模块 RHS 没有先行发布：{}.{source}",
                        self.graph[&id].name
                    );
                    self.bound
                        .entry(id)
                        .or_default()
                        .extend(site.names.iter().map(|(_, a)| a.clone()));
                    continue;
                }
                Target::Source(t) => *t,
                Target::NativeRequest(name) => {
                    self.events
                        .push(Event::NativeRequest(id, ordinal, name.clone()));
                    self.bound
                        .entry(id)
                        .or_default()
                        .extend(site.names.iter().map(|(_, a)| a.clone()));
                    continue;
                }
            };
            if (self.package_fromlist && !site.children.is_empty())
                || site.children.iter().any(Option::is_some)
            {
                if self.package_fromlist {
                    if self.state.get(&target) == Some(&1) {
                        let mut current = Some(id);
                        while current.is_some() && current != Some(target) {
                            current = current.and_then(|i| self.graph[&i].parent);
                        }
                        ensure!(current == Some(target), "普通包导入环未经证明");
                    } else {
                        self.load(target, depth + 1)?;
                    }
                }
                ensure!(
                    (self.state.get(&target) == Some(&1)
                        || (self.package_fromlist && self.state.get(&target) == Some(&2)))
                        && self.graph[&target].is_package
                        && site.names.len() == site.children.len(),
                    "包 fromlist 没有真实活跃来源"
                );
                for (child, (key, _)) in site.children.iter().zip(&site.names) {
                    if let Some(j) = child {
                        ensure!(
                            self.graph[j].parent == Some(target)
                                && self.graph[j].name
                                    == format!("{}.{}", self.graph[&target].name, key),
                            "子项身份不符"
                        );
                        self.load(*j, depth + 1)?;
                    } else {
                        ensure!(
                            (self.package_fromlist && self.state.get(&target) == Some(&2))
                                || self.starred.contains(&target)
                                || self
                                    .bound
                                    .get(&target)
                                    .is_some_and(|keys| keys.contains(key)),
                            "包 fromlist 既无先行发布也无真实直接硬源：{}.{key}",
                            self.graph[&target].name
                        );
                    }
                }
            } else if self.state.get(&target) == Some(&1) {
                let mut anc = self.graph[&id].parent;
                while anc.is_some() && anc != Some(target) {
                    anc = anc.and_then(|a| self.graph[&a].parent);
                }
                ensure!(
                    anc == Some(target)
                        && self.graph[&target].is_package
                        && site.level > 0
                        && site.raw.is_none()
                        && site.names.iter().all(|(key, _)| key != "*"
                            && (self.starred.contains(&target)
                                || self.bound.get(&target).is_some_and(|d| d.contains(key)))),
                    "活跃祖先尚无明确的先行命名发布，或为普通回边：{} 第 {} 个导入 → {}；所需键 {:?}",
                    self.graph[&id].name,
                    ordinal + 1,
                    self.graph[&target].name,
                    site.names.iter().map(|p| &p.0).collect::<Vec<_>>()
                );
                self.events.push(Event::ReadActive(
                    id,
                    target,
                    site.names.iter().map(|v| v.0.clone()).collect(),
                ));
            } else {
                self.load(target, depth + 1)?;
            }
            if site.names.iter().any(|(k, _)| k == "*") {
                self.starred.insert(id);
            }
            for (key, alias) in &site.names {
                if key != "*" {
                    self.bound.entry(id).or_default().insert(alias.clone());
                }
            }
        }
        self.events.push(Event::Exit(id));
        self.state.insert(id, 2);
        Ok(())
    }
}
pub(super) fn build(
    root: usize,
    g: &BTreeMap<usize, Origin>,
    package_fromlist: bool,
) -> Result<Vec<Event>> {
    let mut s = Walk {
        graph: g,
        package_fromlist,
        state: BTreeMap::new(),
        starred: BTreeSet::new(),
        bound: BTreeMap::new(),
        events: Vec::new(),
    };
    s.load(root, 0)?;
    ensure!(s.state.len() == g.len(), "存在脱离实际起点的来源");
    Ok(s.events)
}
