//! 只为确切默认跨源码构造点记录装饰器名称。原 HIR 的其他类与 JIT 不变。
use crate::modules::SourceModule;
use ryupy_base::Ranged;
use ryupy_syntax::ast;
use std::collections::{BTreeMap, BTreeSet};

pub(crate) fn mark_descriptors(
    source: &SourceModule,
    hir: &mut ryupy_hir::Module,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<()> {
    mark_setters(source, hir, family)?;
    mark_property_setters(source, hir, family)?;
    let cached = ryupy_hir::linked_cached_aliases(&source.parsed.module.body);
    for stmt in &source.parsed.module.body {
        let ast::Stmt::ClassDef(c) = stmt else {
            continue;
        };
        if !family
            .get(c.name.as_str())
            .is_some_and(|p| p.starts_with("@linked:@live:"))
        {
            continue;
        }
        let mut descriptors = c
            .body
            .iter()
            .filter_map(|stmt| match stmt {
                ast::Stmt::FunctionDef(f) if !f.decorator_list.is_empty() => Some(f),
                _ => None,
            })
            .peekable();
        // 只为确有读取点的类建立映射；已写入本类的名字保持原来的有序命名空间读取。
        let mut known = BTreeSet::new();
        let mut reads = Vec::new();
        for statement in &c.body {
            match statement {
                ast::Stmt::FunctionDef(f) => {
                    known.insert(f.name.as_str());
                }
                ast::Stmt::Assign(a) => {
                    if let [ast::Expr::Name(target)] = a.targets.as_slice() {
                        if let ast::Expr::Name(rhs) = a.value.as_ref()
                            && !known.contains(rhs.id.as_str())
                        {
                            reads.push((a.range(), target.id.as_str(), rhs.id.as_str()));
                        }
                        known.insert(target.id.as_str());
                    }
                }
                _ => {}
            }
        }
        if descriptors.peek().is_none() && reads.is_empty() {
            continue;
        }
        let (_, class) = hir
            .classes
            .iter()
            .find(|(_, class)| class.range == c.range() && class.name.as_str() == c.name.as_str())
            .ok_or_else(|| {
                anyhow::anyhow!("runtime descriptor class does not map to its source")
            })?;
        for (span, target, key) in reads {
            let mut items=class.body.iter().filter(|item| {
                if item.range!=span {return false;}
                matches!(&item.kind,ryupy_hir::ClassItemKind::Attr{name,..} if name.as_str()==target)
            });
            anyhow::ensure!(
                items.next().is_some() && items.next().is_none(),
                "ordinary class value has no unique source store"
            );
            anyhow::ensure!(
                hir.linked_class_sites
                    .values
                    .insert(span, ryupy_hir::Name::from(key))
                    .is_none(),
                "duplicate class source read"
            );
        }
        for f in descriptors {
            let [d] = f.decorator_list.as_slice() else {
                anyhow::bail!("multiple decorator captures outside strict class contract");
            };
            let item = class
                .body
                .iter()
                .find(|item| item.range == f.range())
                .ok_or_else(|| anyhow::anyhow!("missing exact descriptor method definition"))?;
            let ryupy_hir::ClassItemKind::Method {
                func, decorators, ..
            } = &item.kind
            else {
                anyhow::bail!("descriptor target is not a method");
            };
            anyhow::ensure!(
                decorators.len() == 1 && hir.functions[*func].name.as_str() == f.name.as_str(),
                "descriptor method identity mismatch"
            );
            if hir.linked_class_sites.property_setters.contains_key(func) {
                continue;
            }
            let ast::Expr::Name(n) = &d.expression else {
                anyhow::bail!("descriptor outside bare-name contract");
            };
            anyhow::ensure!(
                hir.linked_class_sites
                    .descriptors
                    .insert(
                        *func,
                        (
                            ryupy_hir::Name::from(n.id.as_str()),
                            cached.contains(n.id.as_str())
                        )
                    )
                    .is_none(),
                "duplicate descriptor capture"
            );
        }
    }
    Ok(())
}

// 独立 helper 收据仅由实际选中的原生闭图、真实源码区间及 HIR 发射。
fn mark_setters(
    source: &SourceModule,
    hir: &mut ryupy_hir::Module,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<()> {
    use ryupy_hir::{ClassItemKind, ExprKind, Literal, ParamKind};
    for site in ryupy_hir::linked_setter_sites(&source.package, &source.parsed.module.body, family)
    {
        anyhow::ensure!(
            !family.contains_key(&site.helper),
            "setter helper must not be a linked base"
        );
        let exact = |name: &str, range| -> anyhow::Result<_> {
            let mut matches = hir.classes.iter().filter(|(id, c)| {
                hir.top_classes.contains(id) && c.range == range && c.name.as_str() == name
            });
            let id = matches
                .next()
                .ok_or_else(|| anyhow::anyhow!("missing exact setter class"))?
                .0;
            anyhow::ensure!(matches.next().is_none(), "duplicate setter class");
            Ok(id)
        };
        let helper = exact(&site.helper, site.helper_range)?;
        let owner = exact(&site.class, site.class_range)?;
        let c = &hir.classes[helper];
        anyhow::ensure!(
            c.lexical.is_none()
                && c.base.is_none()
                && c.ordinary_mi_bases.is_none()
                && !c.deferred_runtime_base
                && !c.has_class_cell
                && !c.materialize_instance_dictionary
                && c.decorated_binding.is_none()
                && c.decorators.is_empty()
                && c.dataclass_template.is_none()
                && !c.is_dataclass
                && !c.runtime_dataclass
                && c.enum_members.is_none()
                && !c.is_exception
                && !c.has_annotations
                && c.declared_fields.is_empty(),
            "setter helper must be an ordinary root"
        );
        let expressions = &hir.functions[hir.main].body.exprs;
        let mut method = None;
        for item in &c.body {
            match &item.kind {
                ClassItemKind::Method {
                    func, decorators, ..
                } if decorators.is_empty() && method.is_none() => method = Some(*func),
                ClassItemKind::Expr(e)
                    if matches!(expressions[*e].kind, ExprKind::Literal(Literal::Str(_))) => {}
                ClassItemKind::Attr { name, value }
                    if name.as_str() == "__doc__"
                        && matches!(
                            expressions[*value].kind,
                            ExprKind::Literal(Literal::Str(_))
                        ) => {}
                _ => anyhow::bail!("setter helper has an unexpected namespace item"),
            }
        }
        let f =
            &hir.functions[method.ok_or_else(|| anyhow::anyhow!("setter helper has no method"))?];
        anyhow::ensure!(
            f.name.as_str() == "__set__"
                && f.params.len() == 3
                && f.ret.is_none()
                && f.annotation_values.is_empty()
                && !f.is_generator
                && !f.is_coroutine
                && f.closure.class_cell.is_none()
                && f.params.iter().all(|p| p.default.is_none()
                    && p.annotation.is_none()
                    && matches!(
                        p.kind,
                        ParamKind::PositionalOnly | ParamKind::PositionalOrKeyword
                    )),
            "setter helper method shape mismatch"
        );
        let mut stores = hir.classes[owner]
            .body
            .iter()
            .filter(|item| item.range == site.store);
        let item = stores
            .next()
            .ok_or_else(|| anyhow::anyhow!("missing setter store"))?;
        let ClassItemKind::Attr { name, value } = &item.kind else {
            anyhow::bail!("setter site is not a store");
        };
        let ExprKind::Call { callee, args } = &expressions[*value].kind else {
            anyhow::bail!("setter site is not a call");
        };
        anyhow::ensure!(
            stores.next().is_none()
                && name.as_str() == site.target
                && args.is_empty()
                && matches!(expressions[*callee].kind, ExprKind::Class(id) if id == helper),
            "setter site must use the exact earlier helper"
        );
        let binding = ryupy_hir::Name::from(site.helper.as_str());
        let token = site.token();
        if let Some(old) = hir
            .linked_class_sites
            .setter_helpers
            .insert(helper, (binding.clone(), token.clone()))
        {
            anyhow::ensure!(
                old == (binding.clone(), token.clone()),
                "inconsistent helper receipt"
            );
        }
        anyhow::ensure!(
            hir.linked_class_sites
                .setter_calls
                .insert(site.store, (owner, helper, binding, token))
                .is_none(),
            "duplicate setter receipt"
        );
    }
    Ok(())
}

// 当前普通类源码中每个确切setter位置独立对应真实方法ID与raw局部表达式。
fn mark_property_setters(
    source: &SourceModule,
    hir: &mut ryupy_hir::Module,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<()> {
    use ryupy_hir::{ClassItemKind, Decorator, ExprKind};
    for plan in
        ryupy_hir::linked_property_sites(&source.package, &source.parsed.module.body, family)
    {
        let mut ids = hir.top_classes.iter().copied().filter(|id| {
            let class = &hir.classes[*id];
            class.range == plan.class_range
                && class.name.as_str() == plan.class
                && class.lexical.is_none()
        });
        let id = ids
            .next()
            .ok_or_else(|| anyhow::anyhow!("missing exact linked property class"))?;
        anyhow::ensure!(ids.next().is_none(), "duplicate linked property class");
        let class = &hir.classes[id];
        let expressions = &hir.functions[hir.main].body.exprs;
        for site in plan.updates {
            let item = |range| -> anyhow::Result<_> {
                let mut items = class.body.iter().filter(|item| item.range == range);
                let it = items
                    .next()
                    .ok_or_else(|| anyhow::anyhow!("missing actual property method"))?;
                anyhow::ensure!(items.next().is_none(), "duplicate property method range");
                let ClassItemKind::Method {
                    func,
                    binding,
                    decorators,
                } = &it.kind
                else {
                    anyhow::bail!("property generation is not a method")
                };
                let function = &hir.functions[*func];
                anyhow::ensure!(
                    binding.as_ref().unwrap_or(&function.name).as_str() == site.key
                        && function.name.as_str() == site.key
                        && decorators.len() == 1
                        && !function.is_generator
                        && !function.is_coroutine,
                    "property method identity or ordinary signature mismatch"
                );
                Ok((*func, &decorators[0]))
            };
            let (prior, _) = item(site.previous)?;
            let (func, decorator) = item(site.range)?;
            let (initial, _) = item(site.initial)?;
            let Decorator::Expr(expression) = decorator else {
                anyhow::bail!("property updater has no actual decorator expression")
            };
            let ExprKind::Attribute { base, name } = &expressions[*expression].kind else {
                anyhow::bail!("property updater expression is not an accessor")
            };
            anyhow::ensure!(
                prior != func
                    && initial != func
                    && name.as_str() == "setter"
                    && matches!(&expressions[*base].kind,ExprKind::ClassLocal(key) if key.as_str()==site.key),
                "property updater must read its actual current raw class binding"
            );
            anyhow::ensure!(
                hir.linked_class_sites
                    .property_setters
                    .insert(func, (id, ryupy_hir::Name::from(site.key.as_str())))
                    .is_none(),
                "duplicate property setter site"
            );
        }
    }
    Ok(())
}
