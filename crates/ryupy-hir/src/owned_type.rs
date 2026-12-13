//! 仅签发静态模块的直接定义位置。不把拼写或候选视为类型身份。
//! 实际基值及元类引用由定义点冻结；Namespace事务仍验证原始输入和所属执行域。
use crate::hir::{ModuleVarId, Name};
use crate::scope::GlobalScope;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_syntax::ast;

fn simple_body(class: &ast::StmtClassDef, meta: bool) -> bool {
    let mut slots = false;
    for stmt in &class.body {
        match stmt {
            ast::Stmt::Pass(_) | ast::Stmt::Expr(_) => {}
            ast::Stmt::Assign(a) => {
                let [ast::Expr::Name(key)] = &a.targets[..] else {
                    return false;
                };
                if key.id.as_str() == "__slots__"
                    && !meta
                    && !slots
                    && matches!(&*a.value, ast::Expr::Tuple(t) if t.elts.is_empty())
                {
                    slots = true;
                } else if key.id.as_str().starts_with("__") {
                    return false;
                }
            }
            ast::Stmt::FunctionDef(f)
                if !f.is_async
                    && f.decorator_list.is_empty()
                    && f.type_params.is_none()
                    && f.returns.is_none()
                    && f.parameters.iter().all(|arg| arg.annotation().is_none())
                    && (!f.name.as_str().starts_with("__")
                        || matches!(f.name.as_str(), "__init__" | "__call__")) => {}
            _ => return false,
        }
    }
    meta || slots
}

pub(super) fn register(
    statements: &[ast::Stmt],
    globals: &mut GlobalScope,
    vars: &FxHashMap<Name, ModuleVarId>,
    declared: &FxHashSet<Name>,
) {
    if globals.instance_globals || globals.provider_namespace || globals.foreign_class_construction
    {
        return;
    }
    let (writes, _) = crate::exception_imports::binding_writes(statements);
    let imports = crate::imports::collect_all_imports(statements, "");
    if imports
        .iter()
        .any(|edge| matches!(edge.bind.as_str(), "type" | "object" | "*"))
        || ["type", "object"].into_iter().map(Name::from).any(|name| {
            declared.contains(&name)
                || writes.contains(&name)
                || vars.contains_key(&name)
                || globals.names.contains_key(&name)
                || globals.dynamic_names.contains(&name)
        })
    {
        return;
    }
    let mut counts = FxHashMap::<Name, usize>::default();
    for definition in crate::module_definitions::definitions(statements) {
        let key = match definition {
            ast::Stmt::ClassDef(c) => c.name.as_str(),
            ast::Stmt::FunctionDef(f) => f.name.as_str(),
            _ => continue,
        };
        *counts.entry(Name::from(key)).or_default() += 1;
    }
    let mut roots = FxHashSet::<Name>::default();
    let mut products = FxHashSet::<Name>::default();
    let mut rebuilders = FxHashSet::<Name>::default();
    for stmt in statements {
        // 未带元类的旧类必须有本模块可见的重建边；不能把所有空槽类升级为工厂类型。
        if let ast::Stmt::FunctionDef(f) = stmt
            && !f.is_async
            && f.decorator_list.is_empty()
            && let Some(ast::Stmt::Return(ret)) = f.body.last()
            && let Some(ast::Expr::Call(call)) = ret.value.as_deref()
            && let ast::Expr::Name(n) = &*call.func
            && roots.contains(&Name::from(n.id.as_str()))
            && call.arguments.args.len() == 3
            && call.arguments.keywords.is_empty()
        {
            rebuilders.insert(Name::from(f.name.as_str()));
        }
        let ast::Stmt::ClassDef(class) = stmt else {
            continue;
        };
        let name = Name::from(class.name.as_str());
        if class.type_params.is_some()
            || counts.get(&name) != Some(&1)
            || imports.iter().any(|i| i.bind.as_str() == name.as_str())
            || roots.contains(&name)
            || products.contains(&name)
        {
            continue;
        }
        let mut parent = None;
        let mut explicit = None;
        if let Some(args) = &class.arguments {
            parent = match args.args.as_ref() {
                [] => None,
                [ast::Expr::Name(n)] => Some(n.id.as_str()),
                _ => continue,
            };
            explicit = match args.keywords.as_ref() {
                [] => None,
                [kw] if kw
                    .arg
                    .as_ref()
                    .is_some_and(|key| key.as_str() == "metaclass") =>
                {
                    let ast::Expr::Name(n) = &kw.value else {
                        continue;
                    };
                    Some(n.id.as_str())
                }
                _ => continue,
            };
        }
        let meta = parent == Some("type") && explicit.is_none() && class.decorator_list.is_empty();
        let inherited = parent.is_some_and(|p| products.contains(&Name::from(p)));
        let rebuilt = parent.is_none()
            && explicit.is_none()
            && matches!(&class.decorator_list[..],[d] if matches!(&d.expression,ast::Expr::Name(n) if rebuilders.contains(&Name::from(n.id.as_str()))));
        let product = rebuilt
            || (class.decorator_list.is_empty()
                && match explicit {
                    Some(m) => {
                        roots.contains(&Name::from(m)) && matches!(parent, None | Some("object"))
                    }
                    None => inherited,
                });
        if !(meta || (product && !writes.contains(&name))) || !simple_body(class, meta) {
            continue;
        }
        globals.owned_types.insert(class.range);
        globals.dynamic_names.insert(name.clone());
        if meta {
            roots.insert(name);
        } else {
            products.insert(name);
        }
    }
}
