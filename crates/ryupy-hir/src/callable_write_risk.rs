//! 公开callable写入风险：只选择可能失去静态特化的源码槽，不签发任何执行或存储权限。
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_syntax::{ParsedModule, ast};
use std::collections::{BTreeMap, BTreeSet, VecDeque};

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct CallableWriteRisk {
    pub module: String,
    /// 未知键只影响已知接收模块的实际直调候选，不全局扩大。
    pub key: Option<String>,
}

#[derive(Clone, Default)]
struct Facts {
    modules: BTreeSet<String>,
    setter: bool,
    getter: bool,
    modules_map: bool,
}
impl Facts {
    fn merge(&mut self, other: Facts) -> bool {
        let before = (
            self.modules.len(),
            self.setter,
            self.getter,
            self.modules_map,
        );
        self.modules.extend(other.modules);
        self.setter |= other.setter;
        self.getter |= other.getter;
        self.modules_map |= other.modules_map;
        before
            != (
                self.modules.len(),
                self.setter,
                self.getter,
                self.modules_map,
            )
    }
}

type Names = BTreeMap<String, Facts>;
fn literal(expr: &ast::Expr) -> Option<&str> {
    if let ast::Expr::StringLiteral(s) = expr {
        Some(s.value.to_str())
    } else {
        None
    }
}
fn member(base: &Facts, name: &str) -> Facts {
    let mut result = Facts::default();
    if base.modules.contains("builtins") {
        result.setter = matches!(name, "setattr" | "delattr");
        result.getter = name == "getattr";
    }
    if base.modules.contains("sys") && name == "modules" {
        result.modules_map = true;
    }
    result
}

// 名字/简单别名/已知模块属性或反射读取只作保守影响。未知来源不假装模块。
fn facts(expr: &ast::Expr, aliases: &Names) -> Facts {
    match expr {
        ast::Expr::Name(name) => aliases.get(name.id.as_str()).cloned().unwrap_or_default(),
        ast::Expr::Attribute(a) => member(&facts(&a.value, aliases), a.attr.as_str()),
        ast::Expr::Subscript(s) if facts(&s.value, aliases).modules_map => {
            let mut f = Facts::default();
            if let Some(module) = literal(&s.slice) {
                f.modules.insert(module.to_owned());
            }
            f
        }
        ast::Expr::Call(c) if c.arguments.keywords.is_empty() && facts(&c.func, aliases).getter => {
            if let [base, key] = c.arguments.args.as_ref()
                && let Some(key) = literal(key)
            {
                return member(&facts(base, aliases), key);
            }
            Facts::default()
        }
        _ => Facts::default(),
    }
}

#[derive(Default)]
struct Collect<'a> {
    aliases: Names,
    assignments: Vec<(&'a str, &'a ast::Expr)>,
}
impl<'a> Visitor<'a> for Collect<'a> {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::Import(i) => {
                for alias in &i.names {
                    let root = alias.name.as_str().split('.').next().unwrap_or_default();
                    let (bound, module) = alias
                        .asname
                        .as_ref()
                        .map_or((root, root), |a| (a.as_str(), alias.name.as_str()));
                    self.aliases
                        .entry(bound.to_owned())
                        .or_default()
                        .modules
                        .insert(module.to_owned());
                }
            }
            ast::Stmt::ImportFrom(i) if i.level == 0 => {
                if let Some(module) = &i.module {
                    for alias in &i.names {
                        let bound = alias
                            .asname
                            .as_ref()
                            .map_or(alias.name.as_str(), |a| a.as_str());
                        let mut source = Facts::default();
                        source.modules.insert(module.as_str().to_owned());
                        self.aliases
                            .entry(bound.to_owned())
                            .or_default()
                            .merge(member(&source, alias.name.as_str()));
                    }
                }
            }
            ast::Stmt::Assign(a) => {
                for target in &a.targets {
                    if let ast::Expr::Name(n) = target {
                        self.assignments.push((n.id.as_str(), &a.value));
                    }
                }
            }
            ast::Stmt::AnnAssign(a) => {
                if let (ast::Expr::Name(n), Some(value)) = (a.target.as_ref(), a.value.as_deref()) {
                    self.assignments.push((n.id.as_str(), value));
                }
            }
            _ => {}
        }
        walk_stmt(self, stmt);
    }
}

#[derive(Default)]
struct Reads(BTreeSet<String>);
impl<'a> Visitor<'a> for Reads {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if let ast::Expr::Name(n) = expr {
            self.0.insert(n.id.as_str().to_owned());
        }
        walk_expr(self, expr);
    }
}

// 每个简单别名表达式只在依赖事实增长时重访；事实有限且单调，无运行时字符串解释。
fn solve(mut collected: Collect<'_>) -> Names {
    for name in ["setattr", "delattr"] {
        collected.aliases.entry(name.to_owned()).or_default().setter = true;
    }
    collected
        .aliases
        .entry("getattr".into())
        .or_default()
        .getter = true;
    let mut users: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    for (i, (_, expr)) in collected.assignments.iter().enumerate() {
        let mut reads = Reads::default();
        reads.visit_expr(expr);
        for name in reads.0 {
            users.entry(name).or_default().push(i);
        }
    }
    let mut pending: VecDeque<_> = (0..collected.assignments.len()).collect();
    let mut queued = vec![true; collected.assignments.len()];
    while let Some(i) = pending.pop_front() {
        queued[i] = false;
        let (name, expr) = collected.assignments[i];
        let next = facts(expr, &collected.aliases);
        if collected
            .aliases
            .entry(name.to_owned())
            .or_default()
            .merge(next)
        {
            for j in users.get(name).into_iter().flatten().copied() {
                if !queued[j] {
                    queued[j] = true;
                    pending.push_back(j);
                }
            }
        }
    }
    collected.aliases
}
// 仅收集真实顶层透明position wrapper的有限写入形状。它仍只影响退化：
// wrapper或setter被替换最多产生过估，不授权调用/存储或把函数结果静态化。
struct Relay {
    arity: usize,
    receiver: usize,
    key: usize,
}
fn relays(parsed: &ParsedModule, aliases: &Names) -> BTreeMap<String, Vec<Relay>> {
    let mut result: BTreeMap<String, Vec<Relay>> = BTreeMap::new();
    for stmt in &parsed.module.body {
        let ast::Stmt::FunctionDef(f) = stmt else {
            continue;
        };
        let p = &f.parameters;
        if !f.decorator_list.is_empty()
            || !p.kwonlyargs.is_empty()
            || p.vararg.is_some()
            || p.kwarg.is_some()
        {
            continue;
        }
        let params: Vec<_> = p.posonlyargs.iter().chain(&p.args).collect();
        if params.iter().any(|p| p.default.is_some()) {
            continue;
        }
        let [ast::Stmt::Expr(body)] = f.body.as_slice() else {
            continue;
        };
        let ast::Expr::Call(call) = body.value.as_ref() else {
            continue;
        };
        if !call.arguments.keywords.is_empty() || !facts(&call.func, aliases).setter {
            continue;
        }
        let Some(ast::Expr::Name(receiver)) = call.arguments.args.first() else {
            continue;
        };
        let Some(ast::Expr::Name(key)) = call.arguments.args.get(1) else {
            continue;
        };
        let index = |name: &str| {
            params
                .iter()
                .position(|p| p.parameter.name.as_str() == name)
        };
        if let (Some(receiver), Some(key)) = (index(receiver.id.as_str()), index(key.id.as_str())) {
            result
                .entry(f.name.as_str().to_owned())
                .or_default()
                .push(Relay {
                    arity: params.len(),
                    receiver,
                    key,
                });
        }
    }
    result
}
struct Writes<'a> {
    aliases: &'a Names,
    relays: &'a BTreeMap<String, Vec<Relay>>,
    found: BTreeSet<CallableWriteRisk>,
}
impl Writes<'_> {
    fn field(&mut self, receiver: &ast::Expr, key: Option<&str>) {
        for module in facts(receiver, self.aliases).modules {
            self.found.insert(CallableWriteRisk {
                module,
                key: key.map(str::to_owned),
            });
        }
    }
}
impl<'a> Visitor<'a> for Writes<'_> {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Attribute(a)
                if matches!(a.ctx, ast::ExprContext::Store | ast::ExprContext::Del) =>
            {
                self.field(&a.value, Some(a.attr.as_str()))
            }
            ast::Expr::Call(c)
                if facts(&c.func, self.aliases).setter && c.arguments.keywords.is_empty() =>
            {
                if let Some(receiver) = c.arguments.args.first()
                    && let Some(key) = c.arguments.args.get(1)
                {
                    self.field(receiver, literal(key));
                }
            }
            ast::Expr::Call(c) if c.arguments.keywords.is_empty() => {
                if let ast::Expr::Name(name) = c.func.as_ref() {
                    for relay in self.relays.get(name.id.as_str()).into_iter().flatten() {
                        if relay.arity == c.arguments.args.len() {
                            self.field(
                                &c.arguments.args[relay.receiver],
                                literal(&c.arguments.args[relay.key]),
                            );
                        }
                    }
                }
            }
            _ => {}
        }
        walk_expr(self, expr);
    }
}

pub fn scan(parsed: &ParsedModule) -> BTreeSet<CallableWriteRisk> {
    let mut collected = Collect::default();
    for stmt in &parsed.module.body {
        collected.visit_stmt(stmt);
    }
    let aliases = solve(collected);
    let relays = relays(parsed, &aliases);
    let mut writes = Writes {
        aliases: &aliases,
        relays: &relays,
        found: BTreeSet::new(),
    };
    for stmt in &parsed.module.body {
        writes.visit_stmt(stmt);
    }
    writes.found
}

#[cfg(test)]
mod tests {
    use super::*;
    fn risks(source: &str) -> BTreeSet<CallableWriteRisk> {
        let mut db = ryupy_base::SourceDb::default();
        let id = db.add("risk.py", source);
        let (p, d) = ryupy_syntax::parse(id, source);
        assert!(d.is_empty());
        scan(&p)
    }
    #[test]
    fn actual_module_aliases_and_first_class_setter_only_influence_corresponding_keys() {
        let r = risks(
            "import subject as origin\nimport builtins as b\nfrom builtins import getattr as lookup\nimport sys as s\nalias=origin\nwrite=lookup(b, 'setattr')\nrelay=write\nrelay(alias, 'target', replacement)\nalias.other=5\ns.modules['second'].field=7\nsetattr(alias, key, replacement)\nclass X:\n def f(self):\n  self.target=1\ndef unknown(receiver):\n write(receiver, 'cold', replacement)\n",
        );
        let expected = [
            ("subject", Some("target")),
            ("subject", Some("other")),
            ("subject", None),
            ("second", Some("field")),
        ]
        .into_iter()
        .map(|(module, key)| CallableWriteRisk {
            module: module.into(),
            key: key.map(str::to_owned),
        })
        .collect();
        assert_eq!(r, expected);
    }
    #[test]
    fn direct_transparent_wrapper_projects_actual_receiver_and_key() {
        let r = risks(
            "import subject\nsetter=setattr\ndef write(module,name,value):\n setter(module,name,value)\nwrite(subject,'stable',replacement)\nwrite(subject,'solo',replacement)\n",
        );
        assert_eq!(
            r,
            ["stable", "solo"]
                .into_iter()
                .map(|key| CallableWriteRisk {
                    module: "subject".into(),
                    key: Some(key.into())
                })
                .collect()
        );
    }
    #[test]
    fn plain_getattr_and_unknown_receiver_do_not_authorize_or_deopt() {
        assert!(risks("import subject\nread=getattr(subject, 'target')\nclass X:\n def f(self):\n  self.target=1\ndef f(receiver):\n setattr(receiver, 'target', read)\n").is_empty());
    }
}
