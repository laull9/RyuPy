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
            let ast::Expr::Name(n) = &d.expression else {
                anyhow::bail!("descriptor outside bare-name contract");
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
