// 隔离验证：一次相对 fromlist、两次原序实读；不授予任何父回读。
pub struct PairSite {
    pub target: String,
    pub source: String,
    pub span: ryupy_base::Span,
    pub keys: [String; 2],
}

pub fn paired_edges(owner: &str, entry: &ParsedModule, package: &ParsedModule,
                    peers: &[(&str, &ParsedModule)]) -> Option<(Leaves, [PairSite; 2])> {
    let &[(dep, d), (issuer, i)] = peers else { return None };
    let (p, left) = dep.rsplit_once('.')?;
    let (q, right) = issuer.rsplit_once('.')?;
    if p != owner || q != owner || left == right || !allowed(left) || !allowed(right)
        || [left, right].iter().any(|k| k.starts_with('_'))
        || !matches!(entry.module.body.first(), Some(ast::Stmt::Import(s))
            if matches!(&s.names[..], [k] if k.name.as_str()==owner && k.asname.is_none()))
    { return None; }
    let [named, first, second] = package.module.body.as_slice() else { return None };
    let (dependency, remaining) = i.module.body.split_first()?;
    let safe = |k: &str| (allowed(k) || ryupy_base::ordered_private_member(k))
        && k != left && k != right;
    let start = |m: &ParsedModule, stmt: &ast::Stmt, dst: &str, src: &str| {
        let ast::Stmt::ImportFrom(f) = stmt else { return None };
        let [a, b] = f.names.as_slice() else { return None };
        if f.level != 1 || f.module.as_ref()?.as_str() != src.rsplit_once('.')?.1
            || a.asname.is_some() || b.asname.is_some() || a.name.as_str() == b.name.as_str()
            || !safe(a.name.as_str()) || !safe(b.name.as_str())
        { return None; }
        Some(PairSite { target: dst.into(), source: src.into(),
            span: ryupy_base::Span::new(m.file, f.range),
            keys: [a.name.as_str().to_owned(), b.name.as_str().to_owned()] })
    };
    let publish = start(package, named, owner, issuer)?;
    let inner = start(i, dependency, issuer, dep)?;
    if !publish.keys.iter().all(|k| ryupy_base::ordered_private_member(k)) { return None; }
    // 只用字面量证明槽存在，不由键表生成执行或决定值。两次 named 不能从父包或缺键子模块取得。
    let slots = |body: &[ast::Stmt], mut names: BTreeSet<String>| {
        for s in body {
            let ast::Stmt::Assign(a) = s else { return None };
            let [ast::Expr::Name(n)] = a.targets.as_slice() else { return None };
            if !safe(n.id.as_str()) || !literal(&a.value) || !names.insert(n.id.as_str().to_owned()) {
                return None;
            }
        }
        Some(names)
    };
    let data = slots(&d.module.body, BTreeSet::new())?;
    let upper = slots(remaining, BTreeSet::from(inner.keys.clone()))?;
    if upper.intersection(&data).any(|k| !inner.keys.contains(k))
        || !inner.keys.iter().all(|k| data.contains(k))
        || !publish.keys.iter().all(|k| upper.contains(k) && !data.contains(k))
    { return None; }
    let mut leaves = Leaves::new();
    for (s, src, child) in [(first, dep, left), (second, issuer, right)] {
        require_named(s, Some(child), "*")?;
        let ast::Stmt::ImportFrom(site) = s else { return None };
        leaves.insert(src.to_owned(), StarExports {
            instance: Some((owner.into(), site.range, StableStarRole::OrderedOwner(2))),
            direct: Default::default(), facade: false, explicit: false, names: Vec::new(),
        });
    }
    Some((leaves, [publish, inner]))
}
