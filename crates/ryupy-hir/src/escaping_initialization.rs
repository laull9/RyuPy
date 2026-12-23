//! 识别初始化尚未完成时向另一个导入模块发布本次执行对象、随后显式失败的普通源文件。
use ryupy_syntax::{ParsedModule, ast};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, PartialEq, Eq)]
enum Binding {
    Definition,
    Module(String),
}
type Names = BTreeMap<String, Binding>;

// 只认同条语句路径上可见的简单名称。分支返回后不猜哪边保留名称或有哪些新发布。
fn suite(
    body: &[ast::Stmt],
    owner: &str,
    mut names: Names,
    mut published: BTreeSet<String>,
    sinks: &mut BTreeSet<String>,
) {
    for stmt in body {
        match stmt {
            ast::Stmt::Import(import) => {
                for alias in &import.names {
                    let qualified = alias.name.as_str();
                    let binding = alias
                        .asname
                        .as_ref()
                        .map_or_else(|| qualified.split('.').next().unwrap_or(""), |s| s.as_str());
                    names.remove(binding);
                    if !qualified.contains('.') {
                        names.insert(binding.to_owned(), Binding::Module(qualified.to_owned()));
                    }
                }
            }
            ast::Stmt::FunctionDef(d) => {
                names.remove(d.name.as_str());
                if d.decorator_list.is_empty() {
                    names.insert(d.name.to_string(), Binding::Definition);
                }
            }
            ast::Stmt::Assign(a) => {
                let value = match &*a.value {
                    ast::Expr::Name(n) => names.get(n.id.as_str()).cloned(),
                    _ => None,
                };
                for target in &a.targets {
                    match target {
                        ast::Expr::Attribute(attr) => {
                            if let ast::Expr::Name(n) = &*attr.value
                                && let Some(Binding::Module(dest)) = names.get(n.id.as_str())
                                && dest != owner
                                && (matches!(&value, Some(Binding::Definition))
                                    || matches!(&value, Some(Binding::Module(m)) if m == owner))
                            {
                                published.insert(dest.clone());
                            }
                        }
                        ast::Expr::Name(n) => {
                            names.remove(n.id.as_str());
                            if let Some(v) = &value {
                                names.insert(n.id.to_string(), v.clone());
                            }
                        }
                        _ => return,
                    }
                }
            }
            ast::Stmt::If(s) => {
                suite(&s.body, owner, names.clone(), published.clone(), sinks);
                for arm in &s.elif_else_clauses {
                    suite(&arm.body, owner, names.clone(), published.clone(), sinks);
                }
                // 本切片不做分支合流证明。已观测到的分支失败仍计入。
                return;
            }
            ast::Stmt::Raise(_) => {
                sinks.extend(published);
                return;
            }
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_)) => {}
            _ => return,
        }
    }
}

// 普通无顶层显式失败的模块不建名称表；不扫描函数体中的异常。
pub(super) fn has_init_raise(body: &[ast::Stmt]) -> bool {
    body.iter().any(|stmt| match stmt {
        ast::Stmt::Raise(_) => true,
        ast::Stmt::If(s) => {
            has_init_raise(&s.body)
                || s.elif_else_clauses
                    .iter()
                    .any(|arm| has_init_raise(&arm.body))
        }
        _ => false,
    })
}

// 先找真实语法需求，再跑完整实例 AOT 合同；未命中时不为普通代码增加实例编译。
pub fn published_before_raise(parsed: &ParsedModule, owner: &str) -> BTreeSet<String> {
    let mut sinks = BTreeSet::new();
    if !has_init_raise(&parsed.module.body) {
        return sinks;
    }
    suite(
        &parsed.module.body,
        owner,
        Names::new(),
        BTreeSet::new(),
        &mut sinks,
    );
    if !sinks.is_empty() && !crate::validate_instance_aot_direct_globals(parsed, false).is_empty() {
        sinks.clear();
    }
    sinks
}

#[cfg(test)]
mod tests {
    use super::*;
    fn selected(src: &str) -> Vec<String> {
        let mut db = ryupy_base::SourceDb::default();
        let id = db.add("origin.py", src);
        let (parsed, errors) = ryupy_syntax::parse(id, src);
        assert!(errors.is_empty());
        published_before_raise(&parsed, "origin")
            .into_iter()
            .collect()
    }
    #[test]
    fn actual_generation_and_separate_source_are_required_on_one_path() {
        let start = "import sink as other\ndef live(): return 1\n";
        for (tail, found) in [
            ("other.kept=live\nraise ValueError()\n", true),
            (
                "alias=live\nif other.flag:\n other.item=alias\n raise ValueError()\n",
                true,
            ),
            (
                "import origin as here\nother.item=here\nraise ValueError()\n",
                true,
            ),
            ("other.kept=live\n", false),
            ("other.kept=18\nraise ValueError()\n", false),
            ("live=15\nother.kept=live\nraise ValueError()\n", false),
            ("other=27\nother.kept=live\nraise ValueError()\n", false),
            (
                "if other.flag:\n other.item=live\nelse:\n raise ValueError()\n",
                false,
            ),
            (
                "def later():\n other.item=live\n raise ValueError()\n",
                false,
            ),
            (
                "import origin as here\nhere.item=live\nraise ValueError()\n",
                false,
            ),
        ] {
            let expected = if found {
                vec!["sink".to_owned()]
            } else {
                vec![]
            };
            assert_eq!(selected(&format!("{start}{tail}")), expected, "{tail}");
        }
    }
}
