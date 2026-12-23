//! 只为确切默认跨源码构造点记录装饰器名称。原 HIR 的其他类与 JIT 不变。
use crate::modules::SourceModule;
use ryupy_base::Ranged;
use ryupy_syntax::ast;
use std::collections::BTreeMap;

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
        if descriptors.peek().is_none() {
            continue;
        }
        let (_, class) = hir
            .classes
            .iter()
            .find(|(_, class)| class.range == c.range() && class.name.as_str() == c.name.as_str())
            .ok_or_else(|| {
                anyhow::anyhow!("runtime descriptor class does not map to its source")
            })?;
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
                hir.linked_descriptor_names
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
