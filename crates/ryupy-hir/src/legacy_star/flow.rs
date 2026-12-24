//! 仅证明普通源码模块的公开键首次写入顺序。不折叠条件、不传播值或导入身份；
//! 每个成功出口必须具有同一顺序，真正的发布、导出值与缓存身份由执行期收据校验。
use super::{Leaves, StarExports, allowed};
use ryupy_syntax::{
    ParsedModule,
    ast::{
        self,
        visitor::{Visitor, walk_expr, walk_stmt},
    },
};
use std::collections::BTreeSet;

// Python 模块真实协议键（不是类型、类或函数的任意双下划线约定）。
// 与 PyModuleMetadata.IsName / PyModules / PyModuleConstructor / PyModuleInstances
// 和 ImportStar 实际元数据、身份、字典与缺名协议一致；运行时另核真实属性写入。
const RESERVED: &[&str] = &[
    "__all__",
    "__annotations__",
    "__builtins__",
    "__cached__",
    "__class__",
    "__delattr__",
    "__dict__",
    "__dir__",
    "__doc__",
    "__file__",
    "__getattr__",
    "__getattribute__",
    "__init__",
    "__loader__",
    "__name__",
    "__new__",
    "__package__",
    "__path__",
    "__repr__",
    "__setattr__",
    "__spec__",
];
fn private(name: &str) -> bool {
    name.starts_with('_') && !RESERVED.contains(&name)
}
// 仅用于隔离新增权限，不用于决定该键是否是实际模块协议。
fn added_hidden(name: &str) -> bool {
    private(name) && name.starts_with("__") && name.ends_with("__")
}

// 私有存储可改变任意次，但禁止模块协议名、公开 global 和海象表达式。
// globals/locals 等动态名字环境仍由原 HIR 规则处理，不凭此计划添加任何能力。
#[derive(Default)]
struct Indirect {
    refused: bool,
    hidden: bool,
}
impl<'a> Visitor<'a> for Indirect {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        if let ast::Stmt::Global(g) = stmt {
            self.refused |= g.names.iter().any(|n| !private(n.as_str()));
            self.hidden |= g.names.iter().any(|n| added_hidden(n.as_str()));
        }
        walk_stmt(self, stmt);
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Named(_)) {
            self.refused = true;
        }
        walk_expr(self, expr);
    }
}

#[derive(Clone, Default)]
struct Flow {
    keys: Vec<String>,
    seen: BTreeSet<String>,
    hidden: bool,
    annotation_dependency: bool,
    saw_annotation_only: bool,
    annotation_only: BTreeSet<String>,
    deleted_public: BTreeSet<String>,
    nonvalue_bindings: BTreeSet<String>,
}
#[derive(Clone, Copy)]
struct Mode {
    annotated: bool,
    own_eager: bool,
    deletion: bool,
}
impl Flow {
    fn add(&mut self, key: &str) -> Option<()> {
        if private(key) {
            self.hidden |= added_hidden(key);
            return Some(());
        }
        if key.starts_with('_') || !allowed(key) {
            return None;
        }
        if self.seen.insert(key.to_owned()) {
            self.keys.push(key.to_owned());
        }
        Some(())
    }

    fn target(&mut self, target: &ast::Expr) -> Option<()> {
        match target {
            ast::Expr::Name(n) => self.add(n.id.as_str()),
            // 真实执行期收据会捕获模块对象的公开写入；不把属性或下标视为本地键。
            ast::Expr::Attribute(_) | ast::Expr::Subscript(_) => Some(()),
            _ => None,
        }
    }

    fn annotation_only(&mut self, target: &ast::Expr) -> Option<()> {
        match target {
            ast::Expr::Name(n) if private(n.id.as_str()) => Some(()),
            ast::Expr::Name(n) if allowed(n.id.as_str()) => {
                self.annotation_only.insert(n.id.to_string());
                Some(())
            }
            ast::Expr::Attribute(_) | ast::Expr::Subscript(_) => Some(()),
            _ => None,
        }
    }

    fn walk(
        &mut self,
        body: &[ast::Stmt],
        graph: Option<(&str, &Leaves)>,
        depth: usize,
        mode: Mode,
    ) -> Option<()> {
        // 限制证明复杂度，不改变实际执行的条件和表达式。
        if depth > 32 {
            return None;
        }
        for stmt in body {
            match stmt {
                ast::Stmt::Pass(_) | ast::Stmt::Expr(_) => {}
                ast::Stmt::FunctionDef(f) => {
                    if mode.deletion {
                        self.nonvalue_bindings.insert(f.name.to_string());
                    }
                    self.add(f.name.as_str())?;
                }
                ast::Stmt::ClassDef(c) if !mode.deletion => self.add(c.name.as_str())?,
                ast::Stmt::Assign(a) => {
                    for t in &a.targets {
                        self.target(t)?;
                    }
                }
                ast::Stmt::AnnAssign(a) if !mode.deletion && a.value.is_some() => {
                    self.target(&a.target)?
                }
                ast::Stmt::AnnAssign(a) if mode.own_eager => {
                    self.annotation_only(&a.target)?;
                    self.saw_annotation_only = true;
                }
                ast::Stmt::Delete(d)
                    if d.targets
                        .iter()
                        .all(|t| matches!(t, ast::Expr::Name(n) if private(n.id.as_str()))) =>
                {
                    self.hidden |= d
                        .targets
                        .iter()
                        .any(|t| matches!(t,ast::Expr::Name(n) if added_hidden(n.id.as_str())));
                }
                ast::Stmt::Delete(d) if mode.deletion => {
                    for target in &d.targets {
                        let ast::Expr::Name(name) = target else {
                            return None;
                        };
                        let key = name.id.as_str();
                        if private(key) {
                            self.hidden |= added_hidden(key);
                            continue;
                        }
                        if !allowed(key) || !self.seen.remove(key) {
                            return None;
                        }
                        self.keys.retain(|n| n != key);
                        self.deleted_public.insert(key.to_owned());
                    }
                }
                ast::Stmt::Import(i) => {
                    for a in &i.names {
                        let key = a.asname.as_ref().map(|n| n.as_str()).unwrap_or_else(|| {
                            a.name.as_str().split('.').next().unwrap_or_default()
                        });
                        if mode.deletion {
                            self.nonvalue_bindings.insert(key.to_owned());
                        }
                        self.add(key)?;
                    }
                }
                ast::Stmt::ImportFrom(i)
                    if i.module.as_ref().is_none_or(|n| n.as_str() != "__future__") =>
                {
                    for a in &i.names {
                        if a.name.as_str() != "*" {
                            let key = a.asname.as_ref().unwrap_or(&a.name).as_str();
                            if mode.deletion {
                                self.nonvalue_bindings.insert(key.to_owned());
                            }
                            self.add(key)?;
                            continue;
                        }
                        // 旧边枚举仅支持模块直属星号；条件星号仍拒绝。
                        if depth != 0 || mode.deletion {
                            return None;
                        }
                        let (package, leaves) = graph?;
                        let source = crate::imports::absolute_module(
                            i.module.as_ref().map(|n| n.as_str()),
                            i.level,
                            package,
                        )?;
                        let plan = leaves.get(&source)?;
                        if plan.facade
                            || plan.instance.is_some()
                            || plan.explicit
                            || plan.deletion_flow
                            || (plan.annotation_flow && !mode.annotated)
                        {
                            return None;
                        }
                        for key in &plan.names {
                            self.add(key)?;
                        }
                        self.hidden |= plan.hidden_flow;
                        self.annotation_dependency |= plan.annotation_flow;
                    }
                }
                ast::Stmt::If(branch) => {
                    let before = self.clone();
                    let mut first = before.clone();
                    first.walk(&branch.body, graph, depth + 1, mode)?;
                    let mut has_else = false;
                    for arm in &branch.elif_else_clauses {
                        let mut current = before.clone();
                        current.walk(&arm.body, graph, depth + 1, mode)?;
                        if current.keys != first.keys {
                            return None;
                        }
                        has_else |= arm.test.is_none();
                        first.hidden |= current.hidden;
                        first.annotation_dependency |= current.annotation_dependency;
                        first.saw_annotation_only |= current.saw_annotation_only;
                        first.annotation_only.extend(current.annotation_only);
                        first.deleted_public.extend(current.deleted_public);
                        first.nonvalue_bindings.extend(current.nonvalue_bindings);
                    }
                    if !has_else && first.keys != before.keys {
                        return None;
                    }
                    *self = first;
                }
                _ => return None,
            }
        }
        Some(())
    }
}

pub(super) fn plan(parsed: &ParsedModule, graph: Option<(&str, &Leaves)>) -> Option<StarExports> {
    plan_mode(
        parsed,
        graph,
        Mode {
            annotated: false,
            own_eager: false,
            deletion: false,
        },
    )
}

pub(super) fn plan_annotated(
    parsed: &ParsedModule,
    graph: Option<(&str, &Leaves)>,
    own_eager: bool,
) -> Option<StarExports> {
    // 未获真实模块急切注解资格的 relay 只能无本地模块注解，不能借依赖激活 future 或其他域。
    if crate::annotation_stmts::has_module_annotations(&parsed.module.body)
        && (!own_eager || !crate::annotation_stmts::has_eager_module_annotations(parsed))
    {
        return None;
    }
    plan_mode(
        parsed,
        graph,
        Mode {
            annotated: true,
            own_eager,
            deletion: false,
        },
    )
}

/// 新删除流只证明直接普通非包叶子的有序成功出口，不继承组合或注解权限。
pub fn plan_deletion(parsed: &ParsedModule) -> Option<StarExports> {
    if crate::annotation_stmts::has_module_annotations(&parsed.module.body)
        || crate::future_imports::annotations(&parsed.module.body)
    {
        return None;
    }
    plan_mode(
        parsed,
        None,
        Mode {
            annotated: false,
            own_eager: false,
            deletion: true,
        },
    )
}

fn plan_mode(
    parsed: &ParsedModule,
    graph: Option<(&str, &Leaves)>,
    mode: Mode,
) -> Option<StarExports> {
    let mut indirect = Indirect::default();
    indirect.visit_body(&parsed.module.body);
    if indirect.refused {
        return None;
    }
    let mut state = Flow {
        hidden: indirect.hidden,
        ..Default::default()
    };
    state.walk(&parsed.module.body, graph, 0, mode)?;
    if mode.deletion {
        if state.deleted_public.is_empty() || state.hidden {
            return None;
        }
        if !state.deleted_public.is_disjoint(&state.nonvalue_bindings) {
            return None;
        }
        for stmt in crate::module_definitions::definitions(&parsed.module.body) {
            match stmt {
                ast::Stmt::FunctionDef(f) if state.deleted_public.contains(f.name.as_str()) => {
                    return None;
                }
                ast::Stmt::ClassDef(_) => return None,
                _ => {}
            }
        }
        if super::flow_alias::has_static_use(
            parsed,
            &state.deleted_public.iter().cloned().collect::<Vec<_>>(),
        ) {
            return None;
        }
    }
    if mode.annotated && !state.saw_annotation_only && !state.annotation_dependency {
        return None;
    }
    state
        .annotation_only
        .retain(|name| !state.seen.contains(name));
    Some(StarExports {
        instance: None,
        direct: Default::default(),
        facade: false,
        flow: true,
        hidden_flow: state.hidden && !mode.annotated,
        annotation_flow: mode.annotated,
        own_eager_annotations: mode.own_eager,
        deletion_flow: mode.deletion,
        deleted_public: state.deleted_public,
        unpublished_annotations: state.annotation_only,
        explicit: false,
        names: state.keys,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn prove(text: &str) -> Option<Vec<String>> {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("leaf.py", text);
        let (parsed, d) = ryupy_syntax::parse(file, text);
        assert!(d.is_empty());
        plan(&parsed, None).map(|p| p.names)
    }
    #[test]
    fn deletion_flow_is_separate_and_requires_same_real_success_order() {
        let prove_deleted = |text: &str| {
            let mut db = ryupy_base::SourceDb::default();
            let file = db.add("deleted.py", text);
            let (parsed, d) = ryupy_syntax::parse(file, text);
            assert!(d.is_empty());
            assert!(plan(&parsed, None).is_none());
            plan_deletion(&parsed)
        };
        let result = prove_deleted("a=1\nb=2\ndel a\na=3\nlast=4\ndel last").unwrap();
        assert!(result.deletion_flow);
        assert_eq!(result.names, ["b", "a"]);
        assert_eq!(
            result.deleted_public,
            BTreeSet::from(["a".to_owned(), "last".to_owned()])
        );
        assert_eq!(
            prove_deleted("a=1\nb=2\nif flag:\n del a\n a=3\nelse:\n del a\n a=4")
                .unwrap()
                .names,
            ["b", "a"]
        );
        for text in [
            "a=1\nb=2\nif flag:\n del a\n a=3\nelse:\n del b\n b=4",
            "a=1\ndel absent",
            "from source import f as key\nsaved=key\ndel key\nkey=1",
            "a=1\ndel a\nfrom source import *",
            "a=1\ndel a\nb:int=2",
            "class C: pass\na=1\ndel a",
        ] {
            assert!(prove_deleted(text).is_none(), "{text}");
        }
    }
    #[test]
    fn joins_public_order_not_only_set_and_retains_private_mutation() {
        assert_eq!(
            prove(
                "head = 1\nif check():\n a=3\n b=4\nelse:\n a=5\n b=6\n_private=9\ndef f():\n global _private\n _private=2\ndel _private"
            ),
            Some(["head", "a", "b", "f"].map(str::to_owned).to_vec())
        );
        assert_eq!(prove("a=1\nif flag: a=2"), Some(vec!["a".into()]));
        for text in [
            "if flag: x=1",
            "if flag:\n a=1\n b=2\nelse:\n b=1\n a=2",
            "a=1\ndel a",
            "if flag:\n __all__=['a']",
            "def f():\n global x\n x=1",
            "def f():\n global __all__\n __all__=[]",
            "if (x:=1): pass",
            "if flag: from other import *",
        ] {
            assert!(prove(text).is_none(), "{text}");
        }
    }
    #[test]
    fn only_real_module_protocol_keys_remain_reserved() {
        let text = "class __carrier__: pass\nif flag: value=1\nelse: value=2\n__scratch__=1\ndef update():\n global __scratch__\n __scratch__=2";
        assert_eq!(
            prove(text),
            Some(["value", "update"].map(str::to_owned).to_vec())
        );
        let text = "if flag: value=1\nelse: value=2";
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("hidden.py", text);
        let (parsed, d) = ryupy_syntax::parse(file, text);
        assert!(d.is_empty());
        assert!(!plan(&parsed, None).unwrap().hidden_flow);
        for key in RESERVED {
            assert!(
                prove(&format!("if flag: {key}=None\nelse: {key}=None\nvalue=1")).is_none(),
                "{key}"
            );
        }
        for key in ["__carrier__", "__scratch__", "__slots__", "__local__"] {
            let text = format!("if flag: {key}=1\nelse: {key}=2\nvalue=3");
            let (parsed, d) = ryupy_syntax::parse(file, &text);
            assert!(d.is_empty());
            let p = plan(&parsed, None).unwrap();
            assert!(p.hidden_flow && p.names == ["value"], "{key}");
        }
    }
}
