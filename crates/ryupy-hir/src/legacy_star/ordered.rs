//! 有序首切：逐点证明直系星号，绝不从导出列表生成绑定或重新排序语句。
use super::{Leaves, ParsedModule, StarExports, allowed, ast};
use ryupy_base::{PublicationSite, StableStarRole};
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};
use std::collections::BTreeSet;

// 此次授权只覆盖直接初始化站点，不传给函数或方法里的导入。
#[derive(Default)]
struct OtherImport(bool);
impl<'a> Visitor<'a> for OtherImport {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        if matches!(stmt, ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_)) {
            self.0 = true;
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Name(n) if n.id.as_str() == "__import__") {
            self.0 = true;
        }
        walk_expr(self, expr);
    }
}

fn skip_docstring(body: &[ast::Stmt]) -> &[ast::Stmt] {
    if let Some(ast::Stmt::Expr(e)) = body.first()
        && matches!(&*e.value, ast::Expr::StringLiteral(_))
    {
        &body[1..]
    } else {
        body
    }
}

fn literal(e: &ast::Expr) -> bool {
    matches!(
        e,
        ast::Expr::NumberLiteral(_) | ast::Expr::StringLiteral(_) | ast::Expr::NoneLiteral(_)
    ) || matches!(e, ast::Expr::List(list) if list.elts.is_empty())
}

// 函数体仍走原有资格；这里只接受定义期没有求值协议的形式。
fn passive(f: &ast::StmtFunctionDef) -> bool {
    let mut other = OtherImport::default();
    other.visit_body(&f.body);
    !other.0
        && !f.is_async
        && f.type_params.is_none()
        && f.decorator_list.is_empty()
        && f.returns.is_none()
        && f.parameters.iter().all(|a| a.annotation().is_none())
        && f.parameters.args.iter().all(|a| a.default.is_none())
        && f.parameters.kwonlyargs.is_empty()
        && f.parameters.posonlyargs.is_empty()
        && f.parameters.kwarg.is_none()
        && f.parameters.vararg.is_none()
}

// 不接受任意初始化回调。类和实例仍由真实类构造及实例模块路径执行。
fn direct_source(
    parsed: &ParsedModule,
    reserved: &BTreeSet<&str>,
    publish: Option<&str>,
    read: Option<&str>,
) -> Option<()> {
    let mut bound = BTreeSet::new();
    let mut classes = BTreeSet::new();
    let mut body = skip_docstring(&parsed.module.body);
    if let Some(key) = read {
        let (site, rest) = body.split_first()?;
        require_named(site, None, key)?;
        bound.insert(key);
        body = rest;
    }
    for stmt in body {
        let key = match stmt {
            ast::Stmt::Pass(_) => continue,
            ast::Stmt::FunctionDef(f) if passive(f) => f.name.as_str(),
            ast::Stmt::ClassDef(c)
                if c.decorator_list.is_empty()
                    && c.type_params.is_none()
                    && c.arguments.is_none()
                    && skip_docstring(&c.body).iter().all(|s| match s {
                        ast::Stmt::Pass(_) => true,
                        ast::Stmt::FunctionDef(f) => {
                            let n = f.name.as_str();
                            passive(f) && (!n.starts_with("__") || n == "__eq__")
                        }
                        _ => false,
                    }) =>
            {
                classes.insert(c.name.as_str());
                c.name.as_str()
            }
            ast::Stmt::Assign(a) => {
                let [ast::Expr::Name(target)] = &a.targets[..] else {
                    return None;
                };
                match &*a.value {
                    value if literal(value) => {}
                    ast::Expr::Name(n) if bound.contains(n.id.as_str()) => {}
                    ast::Expr::Call(call)
                        if call.arguments.args.is_empty()
                            && call.arguments.keywords.is_empty()
                            && matches!(&*call.func, ast::Expr::Name(n) if classes.contains(n.id.as_str())) =>
                        {}
                    _ => return None,
                }
                target.id.as_str()
            }
            _ => return None,
        };
        if (!allowed(key) && Some(key) != publish) || reserved.contains(key) || !bound.insert(key) {
            return None;
        }
    }
    if publish.is_some_and(|key| !bound.contains(key)) {
        return None;
    }
    Some(())
}

fn require_named(site: &ast::Stmt, module: Option<&str>, key: &str) -> Option<()> {
    let ast::Stmt::ImportFrom(from) = site else {
        return None;
    };
    (from.level == 1
        && from.module.as_ref().map(|name| name.as_str()) == module
        && matches!(&from.names[..], [name] if name.name.as_str() == key && name.asname.is_none()))
    .then_some(())
}

pub fn ordered_instance_edges(
    package: &ParsedModule,
    owner: &str,
    peers: &[(&str, &ParsedModule)],
) -> Option<Leaves> {
    ordered_with_publication(package, owner, peers, None)
}

pub fn ordered_with_publication(
    package: &ParsedModule,
    owner: &str,
    peers: &[(&str, &ParsedModule)],
    member: Option<&str>,
) -> Option<Leaves> {
    // 老入口不携带发布顺序证明，不能用于命名先行的边。
    let (leaves, site) = prove_ordered_sites(package, owner, peers, member)?;
    (site != Some(PublicationSite::BeforeIssuerStar)).then_some(leaves)
}

/// 只允许倒数第二个直系来源的一次命名发布，紧邻同来源星号。
pub fn prove_ordered_sites(
    package: &ParsedModule,
    owner: &str,
    peers: &[(&str, &ParsedModule)],
    member: Option<&str>,
) -> Option<(Leaves, Option<PublicationSite>)> {
    if peers.len() < 2 || owner.is_empty() || owner.contains(['.', ',']) {
        return None;
    }
    let mut reserved = BTreeSet::new();
    for (name, _) in peers {
        let (parent, child) = name.rsplit_once('.')?;
        if owner != parent || child.is_empty() || child.contains(',') || !reserved.insert(child) {
            return None;
        }
    }
    if member.is_some_and(|k| !ryupy_base::ordered_private_member(k) || reserved.contains(k)) {
        return None;
    }
    let mut body = skip_docstring(&package.module.body);
    let mut seen = BTreeSet::new();
    while let Some(ast::Stmt::Assign(a)) = body.first() {
        let [ast::Expr::Name(n)] = &a.targets[..] else {
            return None;
        };
        let key = n.id.as_str();
        if !allowed(key)
            || key.starts_with('_')
            || reserved.contains(key)
            || !seen.insert(key)
            || !literal(&a.value)
        {
            return None;
        }
        body = &body[1..];
    }
    let (sites, suffix) = body.split_at_checked(peers.len() + usize::from(member.is_some()))?;
    for stmt in suffix {
        let ast::Stmt::FunctionDef(f) = stmt else {
            return None;
        };
        let key = f.name.as_str();
        if !passive(f)
            || !allowed(key)
            || seen.contains(key)
            || Some(key) == member
            || !reserved.insert(key)
        {
            return None;
        }
    }
    let mut leaves = Leaves::new();
    let mut sites = sites.iter().peekable();
    let mut publication = None;
    for (i, &(source, leaf)) in peers.iter().enumerate() {
        let issuer = i == peers.len() - 2;
        let reader = i == peers.len() - 1;
        if issuer
            && let Some(key) = member
            && require_named(sites.peek()?, Some(source.rsplit_once('.')?.1), key).is_some()
        {
            // 此次先证明没有父包预写的命名先行；旧发布顺序仍允许原有字面量前缀。
            if !seen.is_empty() {
                return None;
            }
            sites.next()?;
            publication = Some(PublicationSite::BeforeIssuerStar);
        }
        if reader
            && publication.is_none()
            && let Some(key) = member
        {
            let published = peers[i - 1].0.rsplit_once('.')?.1;
            require_named(sites.next()?, Some(published), key)?;
            publication = Some(PublicationSite::AfterIssuerStar);
        }
        let site = sites.next()?;
        let ast::Stmt::ImportFrom(from) = site else {
            return None;
        };
        if from.level != 1
            || from.module.as_ref()?.as_str() != source.rsplit_once('.')?.1
            || !matches!(&from.names[..], [a] if a.name.as_str()=="*" && a.asname.is_none())
        {
            return None;
        }
        direct_source(
            leaf,
            &reserved,
            if issuer { member } else { None },
            if reader { member } else { None },
        )?;
        leaves.insert(
            source.to_owned(),
            StarExports {
                instance: Some((
                    owner.to_owned(),
                    from.range,
                    StableStarRole::OrderedOwner(peers.len()),
                )),
                direct: Default::default(),
                facade: false,
                flow: false,
                hidden_flow: false,
                annotation_flow: false,
                own_eager_annotations: false,
                deletion_flow: false,
                deleted_public: Default::default(),
                unpublished_annotations: Default::default(),
                explicit: false,
                names: Vec::new(),
            },
        );
    }
    (sites.next().is_none()).then_some((leaves, publication))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(src: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("probe.py", src);
        let (m, errors) = ryupy_syntax::parse(file, src);
        assert!(errors.is_empty());
        m
    }

    #[test]
    fn one_publication_is_an_exact_pair_not_a_member_hint() {
        let prior = parse("class T: pass\n_pin=T");
        let post = parse("from . import _pin\nout=_pin");
        let pair = [("p.first", &prior), ("p.last", &post)];
        let good = "from .first import *\nfrom .first import _pin\nfrom .last import *";
        let ok = |body: &str, key: &str| {
            ordered_with_publication(&parse(body), "p", &pair, Some(key)).is_some()
        };
        assert!(ok(good, "_pin"));
        assert!(!ok(good, "_other"));
        assert!(!ok(
            &good.replace("import _pin", "import _pin as _pin"),
            "_pin"
        ));
        assert!(!ok(
            &good.replace("from .first import _pin", "from .last import _pin"),
            "_pin"
        ));
        assert!(!ok(
            &good.replace("from .last", "_pin=3\nfrom .last"),
            "_pin"
        ));
        for key in ["__name__", "__loader__", "__path__", "__all__", "public"] {
            assert!(!ryupy_base::ordered_private_member(key));
        }
        assert!(ordered_instance_edges(&parse(good), "p", &pair).is_none());
    }

    #[test]
    fn ordered_sites_require_same_source_order_and_plain_children() {
        let a = parse("prior = 1");
        let b = parse("class Value:\n    pass\nprior = Value()\n");
        let pair = [("p.z", &a), ("p.a", &b)];
        let src = "from .z import *\nfrom .a import *\n";
        let package = parse(src);
        let plan = ordered_instance_edges(&package, "p", &pair).unwrap();
        assert_eq!(plan.len(), 2);
        assert!(plan.values().all(|s| s.names.is_empty()));
        assert!(ordered_instance_edges(&package, "p", &[pair[1], pair[0]]).is_none());
        assert!(ordered_instance_edges(&package, "p", &[pair[0], pair[0]]).is_none());
        assert!(ordered_instance_edges(&package, "p", &pair[..1]).is_none());
        for bad in [
            "import p",
            "def f(): from . import k",
            "from . import x",
            "from .a import *",
            "x = f()",
            "__all__ = []",
            "class C:\n    def __del__(self): pass",
            "def f(x=bad()): pass",
            "if True:\n    y = 1",
        ] {
            assert!(
                ordered_instance_edges(&package, "p", &[("p.z", &parse(bad)), pair[1]]).is_none()
            );
        }
    }
}
