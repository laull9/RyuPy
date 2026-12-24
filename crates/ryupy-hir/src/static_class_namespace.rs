//! 普通跨源码类的有限命名空间证明。仅判资格；已有 HIR 按源码顺序执行每项并发布实际方法对象。
use rustc_hash::FxHashMap;
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;

#[derive(Debug, Clone)]
pub struct LinkedCachedSite {
    pub key: String,
    pub alias: String,
    pub range: TextRange,
}

// 新组合只认可本类尚未遮蔽的真实前序导入候选；旧单协议路径不变。
pub(crate) fn combined_cache_sites(
    c: &ast::StmtClassDef,
    is_cache: impl Fn(&str) -> bool,
) -> Option<Vec<LinkedCachedSite>> {
    let mut stored = rustc_hash::FxHashSet::default();
    let mut result = Vec::new();
    for stmt in &c.body {
        match stmt {
            ast::Stmt::FunctionDef(f) => {
                if let [d] = f.decorator_list.as_slice()
                    && let ast::Expr::Name(n) = &d.expression
                    && is_cache(n.id.as_str())
                {
                    if stored.contains(n.id.as_str()) {
                        return None;
                    }
                    result.push(LinkedCachedSite {
                        key: f.name.to_string(),
                        alias: n.id.to_string(),
                        range: f.range(),
                    });
                }
                stored.insert(f.name.as_str());
            }
            ast::Stmt::Assign(a) => {
                let [ast::Expr::Name(n)] = a.targets.as_slice() else {
                    return None;
                };
                stored.insert(n.id.as_str());
            }
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(e.value.as_ref(), ast::Expr::StringLiteral(_)) => {}
            _ => return None,
        }
    }
    Some(result)
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Value {
    Data,
    Function,
    Cached,
    Setter,
    Captured,
}

#[cfg(test)]
pub(crate) fn eligible_with(
    c: &ast::StmtClassDef,
    postponed: bool,
    descriptor_name: impl Fn(&str) -> Option<bool>,
    external_name: impl Fn(&str) -> bool,
) -> bool {
    eligible_with_setters(c, postponed, descriptor_name, external_name, |_| false, &[])
}

pub(crate) fn eligible_with_setters(
    c: &ast::StmtClassDef,
    postponed: bool,
    descriptor_name: impl Fn(&str) -> Option<bool>,
    external_name: impl Fn(&str) -> bool,
    helper_name: impl Fn(&str) -> bool,
    property_updates: &[crate::LinkedPropertyUpdate],
) -> bool {
    if c.type_params.is_some() {
        return false;
    }
    let mut locals = FxHashMap::<&str, Value>::default();
    for stmt in &c.body {
        match stmt {
            ast::Stmt::Pass(_) => {}
            ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_)) => {}
            ast::Stmt::FunctionDef(f) if super::safe_method_signature(f, postponed) => {
                // 只有独立的当前类raw property代次证明才许可同名setter更新，其他重定义规则原样。
                if property_updates
                    .iter()
                    .any(|site| site.range == f.range && site.key == f.name.as_str())
                {
                    if locals.get(f.name.as_str()) != Some(&Value::Function) {
                        return false;
                    }
                    continue;
                }
                let value = match f.decorator_list.as_slice() {
                    [] => Value::Function,
                    [d] if !f.name.as_str().starts_with("__") => {
                        let ast::Expr::Name(n) = &d.expression else {
                            return false;
                        };
                        if n.id.as_str().starts_with("__") {
                            return false;
                        }
                        match descriptor_name(n.id.as_str()) {
                            Some(true) => Value::Cached,
                            Some(false) => Value::Function,
                            None => return false,
                        }
                    }
                    _ => return false,
                };
                if locals.insert(f.name.as_str(), value).is_some() {
                    return false;
                }
            }
            ast::Stmt::Assign(a) => {
                let [ast::Expr::Name(n)] = a.targets.as_slice() else {
                    return false;
                };
                let key = n.id.as_str();
                if key.starts_with("__") {
                    return false;
                }
                let value = match &*a.value {
                    ast::Expr::StringLiteral(_)
                    | ast::Expr::NumberLiteral(_)
                    | ast::Expr::BooleanLiteral(_)
                    | ast::Expr::NoneLiteral(_) => Value::Data,
                    // 这里只认类体中已经发布的对象，不能把未写入的类域或模块全局名当成本地。
                    ast::Expr::Name(rhs) => {
                        let key = rhs.id.as_str();
                        let v = match locals.get(key) {
                            Some(&v) => v,
                            None if external_name(key) => Value::Captured,
                            None => return false,
                        };
                        // 同一缓存描述符在类体中有第二个名字会在 __set_name__ 失败，异常包装随 CPython 版本而异。
                        if v == Value::Cached {
                            return false;
                        }
                        v
                    }
                    ast::Expr::Call(call)
                        if call.arguments.args.is_empty()
                            && call.arguments.keywords.is_empty()
                            && matches!(call.func.as_ref(), ast::Expr::Name(n)
                                if !locals.contains_key(n.id.as_str()) && helper_name(n.id.as_str())) =>
                    {
                        Value::Setter
                    }
                    _ => return false,
                };
                // 普通标量字段可连续写入；方法既不会按新名字复制，也不会被第二个声明偷换。
                if let Some(old) = locals.insert(key, value)
                    && (old != Value::Data || value != Value::Data)
                {
                    return false;
                }
            }
            _ => return false,
        }
    }
    // 新 helper 构造只限本次已证明含实际缓存装饰器候选的同一类。
    // 纯 setter 图（或只继承缓存的未证组合）保持旧静态拒绝。
    let has_setter = locals.values().any(|value| *value == Value::Setter);
    let has_cache = locals.values().any(|value| *value == Value::Cached);
    if has_setter && !has_cache {
        return false;
    }
    // 组合限本类实际helper+cache：既有helper路径才延期真实公开槽发布。
    // 无helper的property/cache保持旧静态拒绝；联合后置核销仍逐实际事件验证。
    property_updates.is_empty()
        || !has_cache && !has_setter
        || has_setter
            && has_cache
            && combined_cache_sites(c, |key| descriptor_name(key) == Some(true))
                .is_some_and(|sites| !sites.is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn static_namespace_tracks_visible_fields_and_exact_methods_in_source_order() {
        for (src, yes) in [
            (
                "x=1\ny=x\nx=2\ndef m(self): return self.y\nalias=m\nsaved=alias",
                true,
            ),
            ("x=before\nbefore=1", false),
            ("x=1\nx=build()", false),
            ("def m(self): pass\nm=1", false),
            ("x=1\ndef x(self): pass", false),
            ("def m(self): pass\nx=m\nx=2", false),
            ("@same\ndef m(self): pass", false),
            ("__slots__=()", false),
            ("x=[1]", false),
        ] {
            let source = format!(
                "class T:\n{}",
                src.lines()
                    .map(|s| format!("    {s}\n"))
                    .collect::<String>()
            );
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("ordinary.py", source.as_str());
            let (module, ds) = ryupy_syntax::parse(file, &source);
            assert!(ds.is_empty(), "{ds:?}");
            let ast::Stmt::ClassDef(class) = &module.module.body[0] else {
                panic!("class")
            };
            assert_eq!(
                eligible_with(class, false, |_| None, |_| false),
                yes,
                "{src}"
            );
        }
    }

    #[test]
    fn new_setter_constructor_requires_same_class_cached_candidate() {
        for (src, yes) in [
            ("x=Helper()\nalias=x", false),
            ("x=Helper()\n@property\ndef value(self): return 1", false),
            (
                "x=Helper()\nalias=x\n@cache\ndef value(self): return 1",
                true,
            ),
            ("@cache\ndef value(self): return 1\nx=Helper()", true),
            ("x=Helper(1)\n@cache\ndef value(self): return 1", false),
            (
                "Helper=1\nx=Helper()\n@cache\ndef value(self): return 1",
                false,
            ),
        ] {
            let source = format!(
                "class T:\n{}",
                src.lines()
                    .map(|s| format!("    {s}\n"))
                    .collect::<String>()
            );
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("ordinary.py", source.as_str());
            let (module, ds) = ryupy_syntax::parse(file, &source);
            assert!(ds.is_empty(), "{ds:?}");
            let ast::Stmt::ClassDef(class) = &module.module.body[0] else {
                panic!("class")
            };
            assert_eq!(
                eligible_with_setters(
                    class,
                    false,
                    |name| match name {
                        "cache" => Some(true),
                        "property" => Some(false),
                        _ => None,
                    },
                    |_| false,
                    |name| name == "Helper",
                    &[],
                ),
                yes,
                "{src}"
            );
        }
    }
}
