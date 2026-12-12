//! Legacy 模块上的赋值表达式复用真实 getter/setter 动态槽，不把未执行的写作已绑定发布。
use crate::scope::GlobalScope;
use crate::{ModuleInfo, ModuleVar, ModuleVarId, Name};
use la_arena::Arena;
use rustc_hash::FxHashMap;
use ryupy_syntax::ParsedModule;

pub(crate) fn register(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    globals: &mut GlobalScope,
    vars: &mut Arena<ModuleVar>,
    slots: &mut FxHashMap<Name, ModuleVarId>,
) {
    if info.instance_globals
        || info.foreign_class_construction
        || globals.provider_namespace
        || info.stock_thin_functions
        || !globals.star_imports.is_empty()
        || crate::legacy_star::edges(parsed, &info.package)
            .next()
            .is_some()
    {
        return;
    }
    let body = &parsed.module.body;
    let targets = crate::named_local::candidates(body);
    if targets.is_empty() {
        return;
    }
    let defs = crate::closures_find::collect_def_names(body);
    let imports = crate::imports::collect_imports(body, &info.package);
    // Legacy 的模块重试会复用静态槽，拒绝显式自导入，避免把逃逸的旧模块当新代。
    // 不由此声称能证明任意间接循环或外部观察者的多代隔离。
    if crate::imports::collect_all_imports(body, &info.package)
        .iter()
        .any(|req| {
            req.module == info.name
                || req
                    .name
                    .as_ref()
                    .is_some_and(|name| format!("{}.{}", req.module, name) == info.name)
        })
    {
        return;
    }
    for target in targets {
        if target.delayed {
            continue;
        }
        let name = target.name;
        // 不绕过内建回退、定义直接调用或导入身份（尤其 typed catch）的专用机制。
        if name.as_str().starts_with("__")
            || crate::scope::resolve_builtin(name.as_str()).is_some()
            || crate::unresolved_globals::unsupported_builtin(name.as_str())
            || defs.contains(&name)
            || imports.iter().any(|req| req.bind == name.as_str())
        {
            continue;
        }
        let slot = *slots.entry(name.clone()).or_insert_with(|| {
            vars.alloc(ModuleVar {
                name: name.clone(),
                range: target.range,
                annotation: None,
                is_global: true,
                may_delete: globals.deleted_names.contains(&name),
                star_builtin_fallback: false,
            })
        });
        vars[slot].is_global = true;
        globals.named_module.insert(target.range, slot);
    }
}

#[cfg(test)]
mod tests {
    use crate::ModuleInfo;
    fn lower(source: &str, info: &ModuleInfo) -> (crate::Module, Vec<ryupy_base::Diagnostic>) {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("sample.py", source);
        let (parsed, errors) = ryupy_syntax::parse(file, source);
        assert!(errors.is_empty(), "{errors:?}");
        crate::lower_module(&parsed, info, source)
    }
    #[test]
    fn statement_and_eager_owner_share_a_single_dynamic_slot() {
        let (module, errors) = lower(
            "(x := 1)\n[(x := i) for i in range(3)]\n",
            &ModuleInfo::default(),
        );
        assert!(errors.is_empty(), "{errors:?}");
        let slots: Vec<_> = module
            .functions
            .iter()
            .flat_map(|(_, f)| {
                f.body.exprs.iter().filter_map(|(_, expr)| {
                    if let crate::ExprKind::NamedModule { slot, .. } = expr.kind {
                        Some(slot)
                    } else {
                        None
                    }
                })
            })
            .collect();
        assert_eq!(slots.len(), 2);
        assert_eq!(slots[0], slots[1]);
        assert!(module.vars[slots[0]].is_global);
    }
    #[test]
    fn rejects_statically_protected_or_different_authority() {
        let info = ModuleInfo {
            name: "sample".into(),
            ..Default::default()
        };
        for source in [
            "import sample\n(x := 1)\n",
            "import math as x\n(x := 2)\n",
            "from z import *\n(x := 3)\n",
            "def x(): pass\n(x := 4)\n",
            "class x: pass\n(x := 5)\n",
            "((x := i) for i in r)\n",
        ] {
            let (_, errors) = lower(source, &info);
            assert!(
                errors.iter().any(|e| e.code == Some("E0100")),
                "{source}: {errors:?}"
            );
        }
        for info in [
            ModuleInfo {
                instance_globals: true,
                ..Default::default()
            },
            ModuleInfo {
                foreign_class_construction: true,
                ..Default::default()
            },
            ModuleInfo {
                instance_capabilities: crate::provider_namespace_capabilities(),
                ..Default::default()
            },
        ] {
            let (_, errors) = lower("(x := 1)\n", &info);
            assert!(errors.iter().any(|e| e.code == Some("E0100")), "{errors:?}");
        }
    }
}
