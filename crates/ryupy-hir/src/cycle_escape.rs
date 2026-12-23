//! 识别两份普通源码之间可能的实际初始化回入，而非把整个强连通分量切成实例。
use ryupy_syntax::{ParsedModule, ast};
use std::collections::{BTreeMap, BTreeSet};

type Defined = BTreeSet<String>;
type Peers = BTreeMap<String, Defined>;

// 记录执行 import 那一刻已经公开的本模块函数。分支只继承先前的事实，不把另一边的定义借过来。
fn visit(body: &[ast::Stmt], mut defined: Defined, mut imports: Peers, output: &mut Peers) {
    for stmt in body {
        match stmt {
            ast::Stmt::Import(s) => {
                for alias in &s.names {
                    let name = alias.name.as_str();
                    let bind = alias
                        .asname
                        .as_ref()
                        .map_or_else(|| name.split('.').next().unwrap_or(""), |n| n.as_str());
                    defined.remove(bind);
                    if !name.contains('.') {
                        imports
                            .entry(name.to_owned())
                            .or_insert_with(|| defined.clone());
                    }
                }
            }
            ast::Stmt::FunctionDef(f) => {
                defined.remove(f.name.as_str());
                if f.decorator_list.is_empty() {
                    defined.insert(f.name.to_string());
                }
            }
            ast::Stmt::Assign(a) => {
                for target in &a.targets {
                    match target {
                        ast::Expr::Name(n) => {
                            defined.remove(n.id.as_str());
                        }
                        ast::Expr::Attribute(_) => {}
                        _ => return,
                    }
                }
            }
            ast::Stmt::If(s) => {
                visit(&s.body, defined.clone(), imports.clone(), output);
                for branch in &s.elif_else_clauses {
                    visit(&branch.body, defined.clone(), imports.clone(), output);
                }
                return;
            }
            ast::Stmt::Raise(_) => {
                for (peer, active) in imports {
                    output.entry(peer).or_default().extend(active);
                }
                return;
            }
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_)) => {}
            _ => return,
        }
    }
}

pub fn imports_before_raise(parsed: &ParsedModule) -> BTreeMap<String, BTreeSet<String>> {
    let mut result = Peers::new();
    if crate::escaping_initialization::has_init_raise(&parsed.module.body) {
        visit(
            &parsed.module.body,
            Defined::new(),
            Peers::new(),
            &mut result,
        );
    }
    result
}

#[derive(Copy, Clone, PartialEq, Eq)]
enum Ref {
    Module,
    Function,
}

// 观察方必须在其正常、无分支的模块正文中保留旧对象本身或在回入点已经定义的函数。
// 仅保存标量副本以及把唯一见证名随后重绑，不能改变源模块的编译策略。
pub fn retains_active_origin(
    parsed: &ParsedModule,
    owner: &str,
    defined: &BTreeSet<String>,
) -> bool {
    let mut vars: BTreeMap<String, Ref> = BTreeMap::new();
    for stmt in &parsed.module.body {
        match stmt {
            ast::Stmt::Import(s) => {
                for alias in &s.names {
                    let name = alias.name.as_str();
                    let bind = alias
                        .asname
                        .as_ref()
                        .map_or_else(|| name.split('.').next().unwrap_or(""), |n| n.as_str());
                    vars.remove(bind);
                    if name != owner {
                        return false;
                    }
                    vars.insert(bind.to_owned(), Ref::Module);
                }
            }
            ast::Stmt::ImportFrom(s) => {
                if s.level != 0 || s.module.as_ref().is_none_or(|n| n.as_str() != owner) {
                    return false;
                }
                for alias in &s.names {
                    let name = alias.name.as_str();
                    if name == "*" {
                        return false;
                    }
                    let bind = alias.asname.as_ref().map_or(name, |n| n.as_str());
                    vars.remove(bind);
                    if defined.contains(name) {
                        vars.insert(bind.to_owned(), Ref::Function);
                    }
                }
            }
            ast::Stmt::Assign(a) => {
                let value = match &*a.value {
                    ast::Expr::Name(n) => vars.get(n.id.as_str()).copied(),
                    ast::Expr::Attribute(t)
                        if matches!(&*t.value, ast::Expr::Name(n) if vars.get(n.id.as_str())==Some(&Ref::Module))
                            && defined.contains(t.attr.as_str()) =>
                    {
                        Some(Ref::Function)
                    }
                    ast::Expr::Attribute(t) if matches!(&*t.value,ast::Expr::Name(n) if vars.get(n.id.as_str())==Some(&Ref::Module)) => {
                        None
                    }
                    ast::Expr::NoneLiteral(_)
                    | ast::Expr::NumberLiteral(_)
                    | ast::Expr::BooleanLiteral(_)
                    | ast::Expr::StringLiteral(_) => None,
                    _ => return false,
                };
                for target in &a.targets {
                    let ast::Expr::Name(n) = target else {
                        return false;
                    };
                    vars.remove(n.id.as_str());
                    if let Some(v) = value {
                        vars.insert(n.id.to_string(), v);
                    }
                }
            }
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_)) => {}
            _ => return false,
        }
    }
    !vars.is_empty()
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse(src: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("unit.py", src);
        let (p, d) = ryupy_syntax::parse(file, src);
        assert!(d.is_empty());
        p
    }
    #[test]
    fn import_position_and_actual_persistent_peer_binding_are_distinct() {
        let p = parse(
            "def first(): return 1\nimport observer\ndef later(): return 2\nraise ValueError()\n",
        );
        let peers = imports_before_raise(&p);
        let defs = &peers["observer"];
        assert!(defs.contains("first") && !defs.contains("later"));
        let accepted = |s| retains_active_origin(&parse(s), "subject", defs);
        assert!(accepted("import subject as s\n"));
        assert!(accepted("from subject import first as keep\n"));
        assert!(accepted("import subject as s\nf=s.first\ns=None\n"));
        assert!(!accepted("from subject import later\n"));
        assert!(!accepted("import subject as s\nvalue=s.scalar\ns=None\n"));
        assert!(!accepted("import subject as s\nkeep=unknown()\n"));
        assert!(!accepted("from other import first\n"));
        assert!(
            imports_before_raise(&parse("import observer\ndef run(): raise ValueError()\n"))
                .is_empty()
        );
        assert!(
            imports_before_raise(&parse(
                "if flag:\n import observer\nelse:\n raise ValueError()\n"
            ))
            .is_empty()
        );
    }
}
