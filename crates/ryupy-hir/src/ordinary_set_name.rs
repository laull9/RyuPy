//! 仅预登记可能持有真正命名描述符的普通根类公开槽；不是对 descriptor 来源的静态授权。

use crate::hir::Name;
use crate::scope::GlobalScope;
use rustc_hash::FxHashMap;
use ryupy_base::TextRange;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr};

pub(crate) fn roots(definitions: &[&ast::Stmt], globals: &GlobalScope) -> Vec<(TextRange, Name)> {
    if globals.instance_globals || globals.provider_namespace || globals.foreign_class_construction
    {
        return Vec::new();
    }
    let mut counts = FxHashMap::<Name, usize>::default();
    for &statement in definitions {
        let name = match statement {
            ast::Stmt::ClassDef(class) => Name::from(class.name.as_str()),
            ast::Stmt::FunctionDef(function) => Name::from(function.name.as_str()),
            _ => continue,
        };
        *counts.entry(name).or_default() += 1;
    }
    definitions
        .iter()
        .filter_map(|statement| {
            let ast::Stmt::ClassDef(class) = statement else {
                return None;
            };
            let name = Name::from(class.name.as_str());
            (counts[&name] == 1
                && !globals.deleted_names.contains(&name)
                && !name.as_str().starts_with("__")
                && crate::scope::resolve_builtin(name.as_str()).is_none()
                && !crate::unresolved_globals::unsupported_builtin(name.as_str())
                && class.decorator_list.is_empty()
                && class.type_params.is_none()
                && class
                    .arguments
                    .as_ref()
                    .is_none_or(|args| args.args.is_empty() && args.keywords.is_empty())
                && safe_body(&class.body) == Some(true))
            .then_some((class.range, name))
        })
        .collect()
}

// 只选具有未知值来源的普通赋值；类体仍按真实原表达式求值，不证明 factory 的返回类型。
// 只含普通字面量和方法的绝大多数静态类不因此动态化。保留注解、专用元数据、嵌套类禁域。
fn safe_body(statements: &[ast::Stmt]) -> Option<bool> {
    let mut potential = false;
    for statement in statements {
        let mut lexical = LexicalUse(false);
        lexical.visit_stmt(statement);
        if lexical.0 {
            return None;
        }
        match statement {
            ast::Stmt::Assign(assign) => {
                if !assign.targets.iter().all(|target| {
                    matches!(target, ast::Expr::Name(name) if !(name.id.as_str().starts_with("__") && name.id.as_str().ends_with("__")))
                }) {
                    return None;
                }
                potential |= matches!(
                    assign.value.as_ref(),
                    ast::Expr::Name(_)
                        | ast::Expr::Call(_)
                        | ast::Expr::Attribute(_)
                        | ast::Expr::If(_)
                        | ast::Expr::Subscript(_)
                );
            }
            ast::Stmt::If(branch) => {
                potential |= safe_body(&branch.body)?;
                for clause in &branch.elif_else_clauses {
                    potential |= safe_body(&clause.body)?;
                }
            }
            ast::Stmt::FunctionDef(method) => {
                if matches!(
                    method.name.as_str(),
                    "__new__"
                        | "__init_subclass__"
                        | "__getattribute__"
                        | "__getattr__"
                        | "__setattr__"
                        | "__delattr__"
                        | "__set_name__"
                        | "__set__"
                        | "__delete__"
                ) {
                    return None;
                }
            }
            ast::Stmt::Expr(_) | ast::Stmt::Pass(_) => {}
            _ => return None,
        }
    }
    Some(potential)
}

// Legacy 模式也不以缺少 cell 标记冒充已证明的无 cell 类；保守排除所有词法需求。
struct LexicalUse(bool);
impl<'a> Visitor<'a> for LexicalUse {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if matches!(expr, ast::Expr::Name(name) if matches!(name.id.as_str(), "__class__" | "super"))
        {
            self.0 = true;
        }
        walk_expr(self, expr);
    }
}
