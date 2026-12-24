//! 真实异常路径的普通公开键证明：值不进入抽象域，handler 可从任何已执行前缀开始。
//! 保守纳入可能失败的每个真实写位置；只有所有成功出口的有序键相同才使用原 Flow 收据。
use super::{Flow, Indirect, Mode};
use crate::legacy_star::{Leaves, StarExports};
use ryupy_syntax::{ParsedModule, ast, ast::visitor::Visitor};
use std::collections::BTreeMap;

const OLD: Mode = Mode {
    annotated: false,
    own_eager: false,
};
const MAX_PREFIXES: usize = 128;
const MAX_WORK: usize = 4096;
type Prefixes = BTreeMap<Vec<String>, Flow>;

struct Budget {
    remaining: usize,
    saw_try: bool,
}
impl Budget {
    fn step(&mut self) -> Option<()> {
        self.remaining = self.remaining.checked_sub(1)?;
        Some(())
    }
}

fn note(state: &Flow, trace: Option<&mut Prefixes>) -> Option<()> {
    // 不让异常路径借用注解、隐藏协议或其它写入模式。
    if state.hidden || state.annotation_dependency || state.saw_annotation_only {
        return None;
    }
    if let Some(trace) = trace {
        if trace.len() == MAX_PREFIXES && !trace.contains_key(&state.keys) {
            return None;
        }
        trace
            .entry(state.keys.clone())
            .or_insert_with(|| state.clone());
    }
    Some(())
}

// 检查整个模块控制流的能力边界，包括明确异常终止后的不可达语句；
// 无正常出口并不代表可借类、删除、循环或其它未经认证的源码权限。
fn checked_shape(
    body: &[ast::Stmt],
    depth: usize,
    remaining: &mut usize,
    qualified: Option<&str>,
) -> Option<()> {
    if depth > 32 {
        return None;
    }
    for stmt in body {
        *remaining = remaining.checked_sub(1)?;
        match stmt {
            ast::Stmt::Pass(_)
            | ast::Stmt::Expr(_)
            | ast::Stmt::Import(_)
            | ast::Stmt::Raise(_) => {}
            ast::Stmt::Assign(a)
                if a.targets.iter().all(|t| {
                    matches!(
                        t,
                        ast::Expr::Name(_) | ast::Expr::Attribute(_) | ast::Expr::Subscript(_)
                    )
                }) => {}
            ast::Stmt::FunctionDef(_) if depth == 0 => {}
            ast::Stmt::ImportFrom(i)
                if (i.level == 0
                    || qualified.is_some_and(|package| {
                        i.names.iter().all(|a| a.name.as_str() != "*")
                            && crate::imports::absolute_module(
                                i.module.as_ref().map(|n| n.as_str()),
                                i.level,
                                package,
                            )
                            .is_some()
                    }))
                    && i.module.as_ref().is_none_or(|n| n.as_str() != "__future__")
                    && (depth == 0 || i.names.iter().all(|a| a.name.as_str() != "*")) => {}
            ast::Stmt::If(i) => {
                checked_shape(&i.body, depth + 1, remaining, qualified)?;
                for arm in &i.elif_else_clauses {
                    checked_shape(&arm.body, depth + 1, remaining, qualified)?;
                }
            }
            ast::Stmt::Try(t) if !t.is_star && t.finalbody.is_empty() && !t.handlers.is_empty() => {
                checked_shape(&t.body, depth + 1, remaining, qualified)?;
                checked_shape(&t.orelse, depth + 1, remaining, qualified)?;
                for h in &t.handlers {
                    let ast::ExceptHandler::ExceptHandler(h) = h;
                    if h.name.is_some() {
                        return None;
                    }
                    checked_shape(&h.body, depth + 1, remaining, qualified)?;
                }
            }
            _ => return None,
        }
    }
    Some(())
}

fn merge_success(out: &mut Option<Flow>, candidate: Flow) -> Option<()> {
    if let Some(old) = out {
        if old.keys != candidate.keys {
            return None;
        }
    } else {
        *out = Some(candidate);
    }
    Some(())
}

impl Flow {
    // Some(true) 是可能正常成功；Some(false) 为此路径明确异常终止；None 为未证语义。
    fn exception_walk(
        &mut self,
        body: &[ast::Stmt],
        leaves: &Leaves,
        depth: usize,
        budget: &mut Budget,
        mut trace: Option<&mut Prefixes>,
    ) -> Option<bool> {
        if depth > 32 {
            return None;
        }
        note(self, trace.as_deref_mut())?;
        for stmt in body {
            budget.step()?;
            note(self, trace.as_deref_mut())?;
            match stmt {
                ast::Stmt::Assign(assign) => {
                    // RHS 尚未成功时是旧状态；每个可能已写入的目标都给 handler 独立前缀。
                    for target in &assign.targets {
                        self.target(target)?;
                        note(self, trace.as_deref_mut())?;
                    }
                }
                ast::Stmt::Import(import) => {
                    for alias in &import.names {
                        self.add(
                            alias
                                .asname
                                .as_ref()
                                .map(|n| n.as_str())
                                .unwrap_or_else(|| {
                                    alias.name.as_str().split('.').next().unwrap_or_default()
                                }),
                        )?;
                        note(self, trace.as_deref_mut())?;
                    }
                }
                ast::Stmt::ImportFrom(import)
                    if import
                        .module
                        .as_ref()
                        .is_none_or(|n| n.as_str() != "__future__") =>
                {
                    if import.names.iter().any(|a| a.name.as_str() == "*") {
                        // 仅在保护块之外组合已经签发的直属普通叶子；不让新证明递归扩权。
                        if depth != 0 || import.level != 0 {
                            return None;
                        }
                        let [a] = import.names.as_slice() else {
                            return None;
                        };
                        if a.name.as_str() != "*" {
                            return None;
                        }
                        let source = import.module.as_ref()?.as_str();
                        if source.contains('.') {
                            return None;
                        }
                        let plan = leaves.get(source)?;
                        if plan.facade
                            || plan.instance.is_some()
                            || plan.explicit
                            || plan.hidden_flow
                            || plan.annotation_flow
                            || plan.exception_flow
                        {
                            return None;
                        }
                        self.walk(std::slice::from_ref(stmt), Some(("", leaves)), depth, OLD)?;
                    } else {
                        for alias in &import.names {
                            self.add(alias.asname.as_ref().unwrap_or(&alias.name).as_str())?;
                            note(self, trace.as_deref_mut())?;
                        }
                    }
                }
                ast::Stmt::If(branch) => {
                    let before = self.clone();
                    let mut success = None;
                    let mut first = before.clone();
                    if first.exception_walk(
                        &branch.body,
                        leaves,
                        depth + 1,
                        budget,
                        trace.as_deref_mut(),
                    )? {
                        merge_success(&mut success, first)?;
                    }
                    let mut has_else = false;
                    for arm in &branch.elif_else_clauses {
                        let mut current = before.clone();
                        if current.exception_walk(
                            &arm.body,
                            leaves,
                            depth + 1,
                            budget,
                            trace.as_deref_mut(),
                        )? {
                            merge_success(&mut success, current)?;
                        }
                        has_else |= arm.test.is_none();
                    }
                    if !has_else {
                        merge_success(&mut success, before)?;
                    }
                    let Some(joined) = success else {
                        return Some(false);
                    };
                    *self = joined;
                }
                ast::Stmt::Try(block) => {
                    if block.is_star || !block.finalbody.is_empty() || block.handlers.is_empty() {
                        return None;
                    }
                    budget.saw_try = true;
                    let mut prefixes = Prefixes::new();
                    let mut normal = self.clone();
                    let normal_body = normal.exception_walk(
                        &block.body,
                        leaves,
                        depth + 1,
                        budget,
                        Some(&mut prefixes),
                    )?;
                    // 未捕获错误可沿任何已执行前缀传给外层 handler；被捕获的也保守纳入。
                    for prefix in prefixes.values() {
                        note(prefix, trace.as_deref_mut())?;
                    }
                    // else 只接正常 body 成功，else 自身失败不能回流到同一 try handler。
                    let mut success = None;
                    if normal_body
                        && normal.exception_walk(
                            &block.orelse,
                            leaves,
                            depth + 1,
                            budget,
                            trace.as_deref_mut(),
                        )?
                    {
                        merge_success(&mut success, normal)?;
                    }
                    for handler in &block.handlers {
                        let ast::ExceptHandler::ExceptHandler(h) = handler;
                        // 隐式异常绑定与清除是另一种发布机制。
                        if h.name.is_some() {
                            return None;
                        }
                        // 不假设哪一个异常类型会匹配某个前缀，保守证明每个可能路径。
                        for prefix in prefixes.values() {
                            budget.step()?;
                            let mut handled = prefix.clone();
                            if handled.exception_walk(
                                &h.body,
                                leaves,
                                depth + 1,
                                budget,
                                trace.as_deref_mut(),
                            )? {
                                merge_success(&mut success, handled)?;
                            }
                        }
                    }
                    let Some(joined) = success else {
                        return Some(false);
                    };
                    *self = joined;
                }
                // 直接 raise 只提供实际已执行前缀，不虚造正常成功出口。
                ast::Stmt::Raise(_) => return Some(false),
                // 新证明仅开放普通名字写入。类/注解/删除、处理块内定义和其它未证控制流不借权限。
                ast::Stmt::ClassDef(_) | ast::Stmt::AnnAssign(_) | ast::Stmt::Delete(_) => {
                    return None;
                }
                ast::Stmt::FunctionDef(_) if depth != 0 => return None,
                // 原 Flow 的其它安全普通语句仍调用同一传递函数；未知语句自然拒绝。
                _ => self.walk(std::slice::from_ref(stmt), Some(("", leaves)), depth, OLD)?,
            }
            note(self, trace.as_deref_mut())?;
        }
        Some(true)
    }
}

/// 仅由已实际硬选入的顶层普通源调用，成功出口同序；不改变异常执行器或值语义。
pub fn plan_exception(
    parsed: &ParsedModule,
    package: &str,
    leaves: &Leaves,
) -> Option<StarExports> {
    if !package.is_empty() {
        return None;
    }
    plan_finite_exception(parsed, leaves, None)
}

/// 新的限定叶子资格由真实 driver 包家族及本语句具名收据签发；这里不推断导入权限。
pub fn plan_qualified_exception(parsed: &ParsedModule, package: &str) -> Option<StarExports> {
    if package.is_empty() || crate::legacy_star::edges(parsed, package).next().is_some() {
        return None;
    }
    // 初切不组合任何来源图；尤其不能把已解析的相对星号当作本地发布。
    plan_finite_exception(parsed, &Leaves::new(), Some(package))
}

fn plan_finite_exception(
    parsed: &ParsedModule,
    leaves: &Leaves,
    qualified: Option<&str>,
) -> Option<StarExports> {
    if crate::annotation_stmts::has_module_annotations(&parsed.module.body)
        || crate::future_imports::annotations(&parsed.module.body)
    {
        return None;
    }
    let mut shape_budget = MAX_WORK;
    checked_shape(&parsed.module.body, 0, &mut shape_budget, qualified)?;
    let mut indirect = Indirect::default();
    indirect.visit_body(&parsed.module.body);
    if indirect.refused || indirect.hidden {
        return None;
    }
    let mut state = Flow::default();
    let mut budget = Budget {
        remaining: MAX_WORK,
        saw_try: false,
    };
    if !state.exception_walk(&parsed.module.body, leaves, 0, &mut budget, None)? {
        return None;
    }
    if !budget.saw_try || super::super::flow_alias::has_static_use(parsed, &state.keys) {
        return None;
    }
    Some(StarExports {
        instance: None,
        direct: Default::default(),
        facade: false,
        flow: true,
        hidden_flow: false,
        annotation_flow: false,
        own_eager_annotations: false,
        exception_flow: true,
        unpublished_annotations: Default::default(),
        explicit: false,
        names: state.keys,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parse(text: &str) -> ParsedModule {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("source.py", text);
        let (p, d) = ryupy_syntax::parse(file, text);
        assert!(d.is_empty(), "{d:?}");
        p
    }
    #[test]
    fn qualified_leaf_proof_is_not_a_relative_star_or_protocol_licence() {
        let good =
            parse("from . import journal as _j\ntry:\n a=_j.value\nexcept ValueError:\n a=0");
        assert!(plan_exception(&good, "a.b", &Leaves::new()).is_none());
        let proof = plan_qualified_exception(&good, "a.b").unwrap();
        assert!(proof.exception_flow && proof.names == ["a"]);
        for src in [
            "from .leaf import *\ntry:\n a=1\nexcept ValueError:\n a=2",
            "from first import *\ntry:\n a=1\nexcept ValueError:\n a=2",
            "from ... import journal as _j\ntry:\n a=1\nexcept ValueError:\n a=2",
            "__package__='other'\ntry:\n a=1\nexcept ValueError:\n a=2",
        ] {
            assert!(
                plan_qualified_exception(&parse(src), "a.b").is_none(),
                "{src}"
            );
        }
    }

    #[test]
    fn exception_prefixes_not_just_final_body_or_name_set() {
        let p = |s: &str| plan_exception(&parse(s), "", &Leaves::new());
        let proof =
            p("base=1\ntry:\n a=first()\n b=second()\nexcept ValueError:\n a=2\n b=3\nend=4")
                .unwrap();
        assert!(proof.exception_flow && proof.flow && proof.names == ["base", "a", "b", "end"]);
        assert_eq!(
            p("try:\n a=b=value()\nexcept ValueError:\n a=1\n b=2")
                .unwrap()
                .names,
            ["a", "b"]
        );
        assert_eq!(
            p("try:\n import left as a,right as b\nexcept ImportError:\n a=1\n b=2")
                .unwrap()
                .names,
            ["a", "b"]
        );
        assert_eq!(p("try:\n a=choose()\nexcept ValueError:\n a=1\n b=2\nexcept TypeError:\n a=3\n b=4\nelse:\n b=5").unwrap().names,["a","b"]);
        assert_eq!(
            p("try:\n raise ValueError()\nexcept ValueError:\n a=1")
                .unwrap()
                .names,
            ["a"]
        );
        assert_eq!(
            p("try:\n a=1\n if flag: raise ValueError()\n b=2\nexcept ValueError:\n a=3\n b=4")
                .unwrap()
                .names,
            ["a", "b"]
        );
        for bad in [
            "try:\n a=first()\n b=second()\nexcept ValueError:\n b=3\n a=2",
            "try:\n raise ValueError()\nexcept ValueError:\n raise RuntimeError()",
            "try:\n raise ValueError()\n class Hidden: pass\nexcept ValueError:\n a=1",
            "try:\n raise ValueError()\n from other import *\nexcept ValueError:\n a=1",
            "try:\n if flag: raise ValueError()\n a=1\n raise ValueError()\nexcept ValueError:\n b=2\n a=3",
            "try:\n a=1\nexcept ValueError as error:\n a=2",
            "try:\n a=1\nfinally:\n b=2",
            "try:\n a=1\nexcept ValueError:\n a=2\nclass C: pass",
            "try:\n a=1\nexcept ValueError:\n a=2\ndel a",
            "try:\n a=1\nexcept ValueError:\n a=2\nb:int",
            "try:\n from other import *\nexcept ValueError: pass",
            "if flag: a=1\nelse: a=2",
        ] {
            assert!(p(bad).is_none(), "{bad}");
        }
        let many = (0..MAX_PREFIXES + 1)
            .map(|i| format!(" k{i}=1\n"))
            .collect::<String>();
        assert!(p(&format!("try:\n{many}except ValueError:\n{many}")).is_none());
    }
    #[test]
    fn only_independent_old_leaf_receipts_are_combined() {
        let mut leaves = Leaves::from([
            (
                "first".to_owned(),
                super::super::super::plan(&parse("a=1\nshared=2")).unwrap(),
            ),
            (
                "second".to_owned(),
                super::super::super::plan(&parse("shared=3\nb=4")).unwrap(),
            ),
        ]);
        let relay = parse(
            "from first import *\ntry:\n x=value()\nexcept ValueError:\n x=2\nfrom second import *",
        );
        let proof = plan_exception(&relay, "", &leaves).unwrap();
        assert_eq!(proof.names, ["a", "shared", "x", "b"]);
        leaves.insert("relay".to_owned(), proof);
        let next = parse("from relay import *\ntry:\n y=value()\nexcept ValueError:\n y=2");
        assert!(plan_exception(&next, "", &leaves).is_none());
        assert!(
            super::super::super::plan_composed(&parse("from relay import *"), "", &leaves)
                .is_none()
        );
        assert!(plan_exception(&relay, "pkg", &leaves).is_none());
    }
}
