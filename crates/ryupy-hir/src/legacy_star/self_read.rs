//! 隐式包中的顺序自读：先从直系子包星号导入，再读取自身同名属性。
//! 不推断值是子模块，也不插入导入。ImportAttr 仍按执行时机读属性，真实子模块的
//! 首次成功初始化才会调用父 setter；缓存命中、失败都不能借此恢复旧挂接。
use super::{ParsedModule, TextRange, allowed, ast};

/// 调用者已证明包体除可选文档字符串外只有直属 from 语句。仅放行无别名的
/// 单次绝对自读；不把通用多项 fromlist、无关导入或特殊内建纳入这个证明。
pub(super) fn single_after(
    parsed: &ParsedModule,
    package: &str,
    star: TextRange,
    name: &str,
) -> bool {
    if !allowed(name) {
        return false;
    }
    let mut found = false;
    for stmt in &parsed.module.body {
        let ast::Stmt::ImportFrom(i) = stmt else {
            continue;
        };
        for alias in &i.names {
            if alias.asname.as_ref().unwrap_or(&alias.name).as_str() != name {
                continue;
            }
            if found
                || i.range.start() <= star.start()
                || i.names.len() != 1
                || alias.asname.is_some()
                || i.level != 0
                || i.module.as_ref().is_none_or(|n| n.as_str() != package)
            {
                return false;
            }
            found = true;
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use super::super::{Leaves, facade, plan};
    use std::collections::BTreeSet;

    #[test]
    fn require_one_later_unaliased_package_read() {
        let parse = |src: &str| {
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("__init__.py", src);
            let (parsed, d) = ryupy_syntax::parse(file, src);
            assert!(d.is_empty(), "{d:?}");
            parsed
        };
        let users = BTreeSet::from(["p.child".into(), "p.child.key".into()]);
        let mut sources = Leaves::new();
        sources.insert("p.child.key".into(), plan(&parse("__all__=[]")).unwrap());
        let child = facade(&parse("from .key import *"), "p.child", &sources, &users).unwrap();
        sources.insert("p.child".into(), child);
        let lower = |src: &str, owner: &str| {
            let ast = parse(src);
            let mut plans = sources.clone();
            if let Some(plan) = facade(&ast, "p", &sources, &users) {
                plans.insert("p".into(), plan);
            }
            let info = crate::ModuleInfo {
                name: owner.into(),
                package: "p".into(),
                ..Default::default()
            };
            crate::lower_module_with_stars(&ast, &info, src, &[], &plans)
        };
        let valid = "from .child import *\nfrom p import key";
        let (module, errors) = lower(valid, "p");
        assert!(errors.is_empty(), "{errors:?}");
        let mut keys = module.vars.iter().filter(|(_, v)| v.name.as_str() == "key");
        assert!(keys.next().unwrap().1.is_global);
        assert!(keys.next().is_none());
        for (src, owner) in [
            (valid, "p.module"),
            ("from p import key\nfrom .child import *", "p"),
            ("from .child import *\nfrom p import key as key", "p"),
            ("from .child import *\nfrom p import other as key", "p"),
            ("from .child import *\nfrom p import key, other", "p"),
            (
                "from .child import *\nfrom p import key\nfrom p import key",
                "p",
            ),
            ("from .child import *\nfrom . import key", "p"),
            ("from .child import *\nfrom other import key", "p"),
            ("from .child import *\nfrom p import key\nadded = 1", "p"),
        ] {
            let (_, errors) = lower(src, owner);
            assert!(
                errors
                    .iter()
                    .any(|d| d.code == Some("E0100") && d.message.contains("import *")),
                "{src}: {errors:?}"
            );
        }
    }
}
