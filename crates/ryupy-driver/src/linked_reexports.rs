//! 普通类图的静态转发索引：仅解释封闭硬源码内的直属具名导入，普通文件保留原导入；已认证包单成员由独立冷协议读取，类基仍从实际对象求值。
//! 最终票据仍指向真正类定义的执行，运行时用消费位置实际冻结的每一个对象核对。
use super::Key;
use crate::modules::SourceModule;
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

const MAX_HOPS: usize = 128;
#[derive(Default)]
pub(super) struct Reexports<'a> {
    pending: BTreeMap<&'a str, &'a SourceModule>,
    edges: BTreeMap<Key, Key>,
}

impl<'a> Reexports<'a> {
    pub(super) fn offer(&mut self, source: &'a SourceModule) {
        self.pending.insert(&source.name, source);
    }

    fn collect(&mut self, source: &SourceModule) {
        let public = |s: &str| !s.starts_with("__");
        let mut names = BTreeSet::new();
        let mut forward = Vec::new();
        let mut declared_all = false;
        // 只认透明的源码文件，不把普通赋值、条件、工厂、星号、模块 getattr 或动态 exec 当作转发。
        // 允许无关的真实导入副作用；不会在此静态索引中执行或重放它们。
        for (i, stmt) in source.parsed.module.body.iter().enumerate() {
            match stmt {
                ast::Stmt::Pass(_) => continue,
                ast::Stmt::Expr(e)
                    if i == 0 && matches!(&*e.value, ast::Expr::StringLiteral(_)) =>
                {
                    continue;
                }
                ast::Stmt::Assign(a)
                    if matches!(a.targets.as_slice(), [ast::Expr::Name(n)] if n.id.as_str() == "__all__")
                        && !declared_all =>
                {
                    let members = match a.value.as_ref() {
                        ast::Expr::Tuple(t) => &t.elts,
                        ast::Expr::List(l) => &l.elts,
                        _ => return,
                    };
                    if !members
                        .iter()
                        .all(|e| matches!(e, ast::Expr::StringLiteral(_)))
                    {
                        return;
                    }
                    // 允许纯字面量元数据原样执行；显式导入证明绝不从 __all__ 增加任何名字。
                    declared_all = true;
                    continue;
                }
                ast::Stmt::ImportFrom(f) if f.names.iter().any(|a| a.name.as_str() == "*") => {
                    return;
                }
                ast::Stmt::ImportFrom(_) | ast::Stmt::Import(_) => {}
                _ => return,
            }
            for r in
                ryupy_hir::imports::collect_imports(std::slice::from_ref(stmt), &source.package)
            {
                // 重复或特殊导出不是唯一可信的转发槽，不通过读取最终字典来猜位置。
                if !public(&r.bind) || !names.insert(r.bind.clone()) {
                    return;
                }
                if let Some(name) = r.name
                    && public(&name)
                {
                    forward.push(((source.name.clone(), r.bind), (r.module, name)));
                }
            }
        }
        self.edges.extend(forward);
    }

    fn origin(&mut self, mut key: Key) -> Option<Key> {
        // 只有进入具体转发边才访问下一节点。不存在边则原键仍须在普通类表中被真正定义。
        // 有限预算同时截断环和过长链；每次按完整键查，不能以同名或链长识别类。
        for hops in 0..=MAX_HOPS {
            // 按需解析，未被任何类父边引用的转发候选不建导出映射。
            if let Some(source) = self.pending.remove(key.0.as_str()) {
                self.collect(source);
            }
            let Some(next) = self.edges.get(&key) else {
                return Some(key);
            };
            if hops == MAX_HOPS {
                return None;
            }
            key.clone_from(next);
        }
        None
    }
    /// 普通文件转发链未到达任何源码包时，不启动路径认证或第二轮 AST 扫描。
    pub(super) fn reaches_package(&mut self, key: &Key, packages: &BTreeSet<&str>) -> bool {
        self.origin(key.clone())
            .is_some_and(|end| packages.contains(end.0.as_str()))
    }
    pub(super) fn requirements(
        &self,
        from: &str,
        bases: &[Key],
        packages: &BTreeSet<&str>,
        sources: &BTreeMap<&str, &SourceModule>,
    ) -> Option<(super::super::transits::Captures, bool)> {
        let mut captures = super::super::transits::Captures::new();
        let mut absolute = true;
        for base in bases {
            let mut current = base;
            let mut receiver = from;
            for _ in 0..=MAX_HOPS {
                let source = *sources.get(receiver)?;
                // 同模块真实类定义是唯一无需具名导入的位置；显式自导入不能借此通过。
                if receiver != current.0
                    || super::super::transits::inputs::imports_key(source, current)
                {
                    let site = super::super::transits::inputs::site(source, current);
                    absolute &= site.is_some();
                    if packages.contains(current.0.as_str()) {
                        let site = site?;
                        captures
                            .entry(receiver.to_owned())
                            .or_default()
                            .insert(site.0, site.1);
                    }
                }
                match self.edges.get(current) {
                    None => break,
                    Some(next) => {
                        receiver = &current.0;
                        current = next;
                    }
                }
            }
        }
        Some((captures, absolute))
    }
    pub(super) fn origins(&mut self, keys: Vec<Key>) -> Option<Vec<Key>> {
        if self.edges.is_empty() && self.pending.is_empty() {
            return Some(keys);
        }
        keys.into_iter().map(|key| self.origin(key)).collect()
    }
}

#[cfg(test)]
mod limits {
    use super::*;
    fn key(i: usize) -> Key {
        (i.to_string(), "Alias".into())
    }
    #[test]
    fn path_limit_is_independent_of_lookup_order_and_cycles_never_resolve() {
        let mut g = Reexports::default();
        for i in 1..=MAX_HOPS + 1 {
            g.edges.insert(key(i), key(i - 1));
        }
        for _ in 0..2 {
            assert_eq!(g.origin(key(MAX_HOPS)), Some(key(0)));
            assert_eq!(g.origin(key(MAX_HOPS + 1)), None);
        }
        g.edges.insert(key(0), key(4));
        assert_eq!(g.origin(key(8)), None);
    }
}
