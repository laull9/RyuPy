//! 由静态包正文生成完整站点表；重复来源保留不同位置，来源资格只检查一次。
use super::{StarExports, package_pair::closed_source};
use ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_base::{StableStarRole, TextRange};
use ryupy_syntax::{ParsedModule, ast};
use std::{collections::BTreeMap, sync::Arc};
pub struct PackageGraph {
    owner: String,
    sites: BTreeMap<String, Arc<rustc_hash::FxHashMap<TextRange, u32>>>,
    count: u32,
}
#[derive(Default)]
struct All {
    stars: usize,
    dynamic: bool,
}
impl<'a> Visitor<'a> for All {
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        if matches!(s,ast::Stmt::ImportFrom(f) if f.names.iter().any(|a|a.name.as_str()=="*")) {
            self.stars += 1;
        }
        walk_stmt(self, s);
    }
    fn visit_expr(&mut self, e: &'a ast::Expr) {
        if matches!(e,ast::Expr::Name(n) if matches!(n.id.as_str(),"__import__"|"eval"|"exec")) {
            self.dynamic = true;
        }
        walk_expr(self, e);
    }
}
impl PackageGraph {
    pub fn new(owner: &str, body: &ParsedModule) -> Option<Self> {
        if owner.is_empty()
            || owner.contains(['.', ','])
            || !crate::validate_package_aot_direct_globals(body).is_empty()
        {
            return None;
        }
        let mut scan = All::default();
        scan.visit_body(&body.module.body);
        if scan.dynamic || !(1..=ryupy_base::MAX_PACKAGE_STAR_SITES).contains(&scan.stars) {
            return None;
        }
        let mut groups: BTreeMap<String, rustc_hash::FxHashMap<TextRange, u32>> = BTreeMap::new();
        let mut index = 0;
        for stmt in &body.module.body {
            let ast::Stmt::ImportFrom(i) = stmt else {
                continue;
            };
            if !i.names.iter().any(|a| a.name.as_str() == "*") {
                continue;
            }
            let child = i.module.as_ref()?.as_str();
            if i.level != 1
                || child.is_empty()
                || child == "__init__"
                || child.contains(['.', ','])
                || !matches!(&i.names[..],[a] if a.name.as_str()=="*" && a.asname.is_none())
            {
                return None;
            }
            groups
                .entry(format!("{owner}.{child}"))
                .or_default()
                .insert(i.range, index);
            index += 1;
        }
        if index as usize != scan.stars {
            return None;
        }
        Some(Self {
            owner: owner.to_owned(),
            sites: groups.into_iter().map(|(k, v)| (k, Arc::new(v))).collect(),
            count: index,
        })
    }
    pub fn ordered_sources(&self) -> Vec<&str> {
        let mut order = vec![""; self.count as usize];
        for (name, sites) in &self.sites {
            for index in sites.values() {
                order[*index as usize] = name;
            }
        }
        order
    }
    pub fn count(&self) -> u32 {
        self.count
    }
    pub fn sources(&self) -> impl Iterator<Item = &str> {
        self.sites.keys().map(String::as_str)
    }
    pub fn leaf(&self, child: &str, leaf: &ParsedModule) -> Option<StarExports> {
        if !closed_source(leaf) {
            return None;
        }
        let table = self.sites.get(child)?;
        Some(StarExports {
            graph_sites: Some(table.clone()),
            instance: Some((
                self.owner.clone(),
                *table.iter().min_by_key(|(_, i)| **i)?.0,
                StableStarRole::PackageGraphOwner(self.count),
            )),
            direct: Default::default(),
            facade: false,
            explicit: false,
            names: vec![],
        })
    }
}
