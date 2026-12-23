//! 定义预登记前统一公开动态槽：保留装饰/运行时类路径，区分可重绑的公开名字与内部定义身份。
//! FuncId/ClassId是内部身份；公开名称只有源码定义成功后才写入对应模块槽。

use la_arena::Arena;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::Ranged;
use ryupy_syntax::{ParsedModule, ast};

use crate::hir::{ModuleVar, ModuleVarId, Name};
use crate::scope::GlobalScope;

pub(crate) fn register(
    parsed: &ParsedModule,
    package: &str,
    globals: &mut GlobalScope,
    vars: &mut Arena<ModuleVar>,
    slots: &mut FxHashMap<Name, ModuleVarId>,
) {
    // 同名定义若包含装饰链，全部定义位置共用公开动态槽；失败时保留此前绑定。
    let definitions = crate::module_definitions::definitions(&parsed.module.body);
    globals.ordinary_mi = crate::ordinary_mi::definitions(&parsed.module.body, globals);
    for statement in &definitions {
        if let ast::Stmt::ClassDef(class) = statement
            && globals.ordinary_mi.contains(&class.range)
        {
            let name = Name::from(class.name.as_str());
            globals.dynamic_names.insert(name.clone());
            ensure_slot(name, class.range, vars, slots);
        }
    }
    // 普通根类局部import/已认证RHS生成器会抛错；只为这些新的真实冷定义位置预留公开动态槽。
    if !globals.instance_globals
        && !globals.provider_namespace
        && !globals.foreign_class_construction
    {
        let mut counts = FxHashMap::<Name, usize>::default();
        for name in crate::closures_find::collect_def_names(&parsed.module.body) {
            *counts.entry(name).or_default() += 1;
        }
        let direct_classes: FxHashSet<_> = parsed
            .module
            .body
            .iter()
            .filter_map(|stmt| match stmt {
                ast::Stmt::ClassDef(class) => Some(class.range),
                _ => None,
            })
            .collect();
        for stmt in &definitions {
            let ast::Stmt::ClassDef(class) = stmt else {
                continue;
            };
            let name = Name::from(class.name.as_str());
            if counts.get(&name) == Some(&1)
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
            {
                let imports = crate::class_body::has_namespace_import(&class.body);
                let generator_plan = direct_classes
                    .contains(&class.range)
                    .then(|| crate::class_generator::plan(&class.body))
                    .filter(|plan| !plan.is_empty());
                if imports {
                    globals.class_import_roots.insert(class.range);
                }
                let has_generator = generator_plan.is_some();
                if let Some(plan) = generator_plan {
                    globals.class_generator_roots.insert(class.range, plan);
                }
                if imports || has_generator {
                    globals.dynamic_names.insert(name.clone());
                    ensure_slot(name, class.range, vars, slots);
                }
            }
        }
    }
    for stmt in &definitions {
        if globals.instance_globals {
            let name = match stmt {
                ast::Stmt::FunctionDef(def) => Some(Name::from(def.name.as_str())),
                ast::Stmt::ClassDef(class) => Some(Name::from(class.name.as_str())),
                _ => None,
            };
            if let Some(name) = name {
                globals.dynamic_names.insert(name.clone());
                ensure_slot(name, stmt.range(), vars, slots);
            }
        }
        match stmt {
            ast::Stmt::FunctionDef(def) if !def.decorator_list.is_empty() => {
                globals.dynamic_names.insert(Name::from(def.name.as_str()));
            }
            ast::Stmt::ClassDef(class)
                if crate::class_body::has_doc_store(&class.body)
                    || crate::decorators::has_runtime_class_decorators(
                        class,
                        &globals.dataclass_markers,
                    )
                    || matches!(
                        crate::native_bases::resolve(class, globals),
                        Some((
                            crate::hir::NativeBase::Enum | crate::hir::NativeBase::Flag,
                            _
                        ))
                    ) =>
            {
                globals
                    .dynamic_names
                    .insert(Name::from(class.name.as_str()));
            }
            _ => {}
        }
    }
    // 单模块闭包先补齐运行时基类及全部后代的公开绑定，再统一分配槽。
    crate::runtime_bases::register(&parsed.module.body, globals, slots);
    // 原生Enum即使没有装饰器，也只在完成成员转换之后发布到动态公开槽。
    let mut class_names = FxHashSet::default();
    for stmt in &definitions {
        if let ast::Stmt::ClassDef(class) = stmt {
            let name = Name::from(class.name.as_str());
            class_names.insert(name.clone());
            if globals.dynamic_names.contains(&name) {
                ensure_slot(name, class.range(), vars, slots);
            }
        }
    }

    // 只选直接顶层def与已有模块槽相交，或多个直接同名def；局部绑定不参与。
    // 涉及class的名字完全沿旧dynamic_names准入，既不绕过旧诊断也不收紧旧成功域。
    let mut counts = FxHashMap::<Name, usize>::default();
    for stmt in &parsed.module.body {
        if let ast::Stmt::FunctionDef(def) = stmt {
            *counts.entry(Name::from(def.name.as_str())).or_default() += 1;
        }
    }
    for stmt in &parsed.module.body {
        let ast::Stmt::FunctionDef(def) = stmt else {
            continue;
        };
        let name = Name::from(def.name.as_str());
        if !class_names.contains(&name) && (slots.contains_key(&name) || counts[&name] > 1) {
            globals.dynamic_names.insert(name.clone());
            ensure_slot(name, def.range(), vars, slots);
        }
    }
    // 基类/MI 探测完成后才登记普通根类的赋值碰撞，不改变基类族的准入。
    if !class_names.is_empty()
        && !globals.instance_globals
        && !globals.provider_namespace
        && !globals.foreign_class_construction
    {
        for name in rebound_roots(&parsed.module.body, package) {
            if !globals.deleted_names.contains(&name)
                && let Some(&slot) = slots.get(&name)
            {
                globals.dynamic_names.insert(name);
                vars[slot].is_global = true;
            }
        }
    }
    // 删除class名称同样必须公开真实槽；内部ClassId仅保留编译器身份。
    // 放在原准入登记之后，区分旧已支持的装饰类与仅因删除扩出的绑定。
    for stmt in &definitions {
        let name = match stmt {
            ast::Stmt::FunctionDef(def) => Name::from(def.name.as_str()),
            ast::Stmt::ClassDef(class) => Name::from(class.name.as_str()),
            _ => continue,
        };
        if globals.deleted_names.contains(&name) {
            if globals.dynamic_names.insert(name.clone()) {
                globals.delete_only_definitions.insert(name.clone());
            }
            ensure_slot(name, stmt.range(), vars, slots);
        }
    }
}

fn ensure_slot(
    name: Name,
    range: ryupy_base::TextRange,
    vars: &mut Arena<ModuleVar>,
    slots: &mut FxHashMap<Name, ModuleVarId>,
) {
    let binding = *slots.entry(name.clone()).or_insert_with(|| {
        vars.alloc(ModuleVar {
            name,
            range,
            annotation: None,
            is_global: true,
            may_delete: false,
            star_builtin_fallback: false,
        })
    });
    // 既有赋值/for槽也必须装箱，不能依第一次整数写入把未来函数对象槽推成I64。
    vars[binding].is_global = true;
}

// 仅模块直属、唯一、无基且未装饰的普通类与同作用域写入。
// 模块语句块中的显式导入与赋值共享公开槽；不放宽独立作用域或复杂类的准入。
fn rebound_roots(body: &[ast::Stmt], package: &str) -> Vec<Name> {
    let mut assigned: FxHashSet<_> = crate::scope::collect_assigned_names(body)
        .into_iter()
        .map(|(name, _)| name)
        .collect();
    // 与模块槽位分配共用导入扫描：只收集绑定名，不提前执行语句。
    assigned.extend(
        crate::imports::collect_imports(body, package)
            .into_iter()
            .filter(|request| request.module != "__future__" || request.name.is_none())
            .map(|request| Name::from(request.bind.as_str())),
    );
    // 函数声明 global 只会预留模块槽，不等于写入。只认模块直属同步普通函数
    // 自身的裸名赋值，不合并其它函数、类、解包目标或默认值中的同名绑定。
    for stmt in body {
        let ast::Stmt::FunctionDef(def) = stmt else {
            continue;
        };
        if def.is_async || !def.decorator_list.is_empty() || def.type_params.is_some() {
            continue;
        }
        let globals = crate::scope::collect_global_names(&def.body);
        if globals.is_empty() || crate::generator_scan::contains_yield(&def.body) {
            continue;
        }
        for stmt in &def.body {
            if let ast::Stmt::Assign(assign) = stmt
                && let [ast::Expr::Name(target)] = assign.targets.as_slice()
                && globals
                    .iter()
                    .any(|name| name.as_str() == target.id.as_str())
            {
                assigned.insert(Name::from(target.id.as_str()));
            }
        }
    }
    let mut unique = FxHashSet::default();
    let mut repeated = FxHashSet::default();
    for name in crate::closures_find::collect_def_names(body) {
        if !unique.insert(name.clone()) {
            repeated.insert(name);
        }
    }
    body.iter()
        .filter_map(|stmt| {
            let ast::Stmt::ClassDef(class) = stmt else {
                return None;
            };
            let name = Name::from(class.name.as_str());
            (assigned.contains(&name)
                && !repeated.contains(&name)
                && class.decorator_list.is_empty()
                && class.type_params.is_none()
                && class
                    .arguments
                    .as_ref()
                    .is_none_or(|args| args.args.is_empty() && args.keywords.is_empty())
                && !name.as_str().starts_with("__")
                && crate::scope::resolve_builtin(name.as_str()).is_none()
                && !crate::unresolved_globals::unsupported_builtin(name.as_str()))
            .then_some(name)
        })
        .collect()
}
