//! 新定义位置类的静态模板登记。ClassId只标识源码模板，owner在闭包发现后解析成真实FuncId。
//! 这里不降级表达式，也不开放语法；运行时namespace与类身份不得存在这张表中。
use crate::hir::{Class, ClassId, FuncId, Function, Name};
use la_arena::Arena;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::TextRange;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_stmt};

#[derive(Debug)]
pub struct LexicalClassDefinition {
    /// 只选择独立的真实 typing.NamedTuple 单根校验；不是普通类布局证明。
    pub named_tuple: bool,
    pub qualname: String,
    pub owner_range: TextRange,
    pub owner: Option<FuncId>,
    pub target: Option<crate::lexical_class_lower::LexicalBinding>,
}

pub(crate) fn register(
    body: &[ast::Stmt],
    module_range: TextRange,
    classes: &mut Arena<Class>,
) -> FxHashMap<TextRange, ClassId> {
    let mut scan = Registry {
        classes,
        found: FxHashMap::default(),
        prefix: String::new(),
        globals: FxHashSet::default(),
        owner: module_range,
        lexical_depth: 0,
    };
    for statement in body {
        scan.visit_stmt(statement);
    }
    scan.found
}

pub(crate) fn resolve_owners(classes: &mut Arena<Class>, functions: &Arena<Function>) {
    for (_, class) in classes.iter_mut() {
        if let Some(definition) = &mut class.lexical {
            definition.owner = functions.iter().find_map(|(id, function)| {
                (function.range == definition.owner_range).then_some(id)
            });
        }
    }
}

struct Registry<'a> {
    classes: &'a mut Arena<Class>,
    found: FxHashMap<TextRange, ClassId>,
    prefix: String,
    globals: FxHashSet<Name>,
    owner: TextRange,
    lexical_depth: usize,
}
impl Registry<'_> {
    fn qualified(&self, name: &str) -> String {
        if self.prefix.is_empty() || self.globals.contains(&Name::from(name)) {
            name.to_owned()
        } else {
            format!("{}.{name}", self.prefix)
        }
    }
}
impl<'a> Visitor<'a> for Registry<'_> {
    fn visit_stmt(&mut self, statement: &'a ast::Stmt) {
        match statement {
            ast::Stmt::FunctionDef(function) => {
                // 头表达式属于外层，但它们不能含class语句，不需要额外发现。
                let prefix = self.prefix.clone();
                let owner = self.owner;
                self.prefix = format!("{}.<locals>", self.qualified(function.name.as_str()));
                self.owner = function.range;
                let globals = std::mem::replace(
                    &mut self.globals,
                    crate::scope::collect_global_names(&function.body)
                        .into_iter()
                        .collect(),
                );
                self.lexical_depth += 1;
                for item in &function.body {
                    self.visit_stmt(item);
                }
                self.lexical_depth -= 1;
                self.globals = globals;
                self.owner = owner;
                self.prefix = prefix;
            }
            ast::Stmt::ClassDef(class) => {
                let qualname = self.qualified(class.name.as_str());
                if self.lexical_depth > 0 {
                    let id = self.classes.alloc(Class {
                        lexical: Some(LexicalClassDefinition {
                            qualname: qualname.clone(),
                            named_tuple: false,
                            owner_range: self.owner,
                            owner: None,
                            target: None,
                        }),
                        has_class_cell: false,
                        legacy_super_cell: false,
                        name: Name::from(class.name.as_str()),
                        base: None,
                        ordinary_mi_bases: None,
                        #[cfg(feature = "native-type-factory")]
                        owned_type: false,
                        #[cfg(feature = "native-type-factory")]
                        factory_meta: None,
                        deferred_runtime_base: false,
                        #[cfg(feature = "native-int-subclass")]
                        int_subclass: false,
                        dataclass_template: None,
                        fields: Vec::new(),
                        declared_fields: Vec::new(),
                        enum_members: None,
                        body: Vec::new(),
                        has_annotations: false,
                        frozen: false,
                        is_dataclass: false,
                        runtime_dataclass: false,
                        is_exception: false,
                        range: class.range,
                        decorators: Vec::new(),
                        decorated_binding: None,
                    });
                    self.found.insert(class.range, id);
                }
                let prefix = std::mem::replace(&mut self.prefix, qualname);
                let globals = std::mem::take(&mut self.globals);
                self.lexical_depth += 1;
                for item in &class.body {
                    self.visit_stmt(item);
                }
                self.lexical_depth -= 1;
                self.globals = globals;
                self.prefix = prefix;
            }
            _ => walk_stmt(self, statement),
        }
    }
}

/// 保留旧类登记顺序，在函数发现后才把词法owner范围解析为实际函数身份。
#[allow(clippy::too_many_arguments)]
pub(crate) fn analyze(
    parsed: &ryupy_syntax::ParsedModule,
    functions: &mut Arena<Function>,
    classes: &mut Arena<Class>,
    main: FuncId,
    instance_classes: Option<&FxHashMap<TextRange, ClassId>>,
    definitions: &FxHashMap<TextRange, ClassId>,
    globals: &crate::scope::GlobalScope,
    lines: &[usize],
    diagnostics: &mut Vec<ryupy_base::Diagnostic>,
) -> crate::closures::ClosureAnalysis {
    let lexical = register(&parsed.module.body, parsed.module.range, classes);
    // 静态模块中只有直接签发的具体声明有定义作用域，不借用整个实例命名空间。
    #[cfg(feature = "native-type-factory")]
    let owned: FxHashMap<_, _> = definitions
        .iter()
        .filter_map(|(r, id)| globals.owned_types.contains(r).then_some((*r, *id)))
        .collect();
    #[cfg(not(feature = "native-type-factory"))]
    let owned = {
        let _ = (definitions, globals);
        FxHashMap::default()
    };
    #[cfg(feature = "native-legacy-lexical-super")]
    let owned = {
        let mut signed = owned;
        if instance_classes.is_none() && !globals.foreign_class_construction {
            let mut ordinary = FxHashMap::default();
            legacy_super_classes(&parsed.module.body, definitions, globals, &mut ordinary);
            for (range, id) in ordinary {
                if let std::collections::hash_map::Entry::Vacant(slot) = signed.entry(range) {
                    classes[id].legacy_super_cell = true;
                    slot.insert(id);
                }
            }
        }
        signed
    };
    let analysis = crate::closures::analyze_closures(
        parsed,
        functions,
        main,
        instance_classes,
        &owned,
        &lexical,
        diagnostics,
    );
    resolve_owners(classes, functions);
    for (id, class) in classes.iter_mut() {
        if class.lexical.is_some() {
            class.has_class_cell = analysis
                .infos
                .values()
                .any(|info| info.class_cell == Some(id));
        }
    }
    crate::function_definition::attach(
        &parsed.module.body,
        lines,
        functions,
        parsed.file,
        diagnostics,
    );
    analysis
}

/// 仅顶层、单一先前普通基、无元类/装饰器/活动类体的类可取静态定义点 cell。
/// 非普通根不向后传递许可；只为含直接 super() 的类增加捕获。
#[cfg(feature = "native-legacy-lexical-super")]
fn legacy_super_classes(
    body: &[ast::Stmt],
    definitions: &FxHashMap<TextRange, ClassId>,
    globals: &crate::scope::GlobalScope,
    signed: &mut FxHashMap<TextRange, ClassId>,
) {
    use ryupy_syntax::ast::visitor::walk_expr;
    #[derive(Default)]
    struct Use {
        direct: bool,
        unsupported: bool,
    }
    impl<'a> Visitor<'a> for Use {
        fn visit_expr(&mut self, e: &'a ast::Expr) {
            match e {
                ast::Expr::Call(c)
                    if matches!(c.func.as_ref(),ast::Expr::Name(n) if n.id.as_str()=="super")
                        && c.arguments.args.is_empty()
                        && c.arguments.keywords.is_empty() =>
                {
                    self.direct = true
                }
                ast::Expr::Yield(_) | ast::Expr::YieldFrom(_) | ast::Expr::Lambda(_) => {
                    self.unsupported = true
                }
                _ => {}
            }
            walk_expr(self, e);
        }
        fn visit_stmt(&mut self, s: &'a ast::Stmt) {
            if matches!(
                s,
                ast::Stmt::ClassDef(_) | ast::Stmt::FunctionDef(_) | ast::Stmt::Delete(_)
            ) {
                self.unsupported = true;
            } else {
                walk_stmt(self, s);
            }
        }
    }
    let mut plain = FxHashSet::default();
    for s in body {
        let ast::Stmt::ClassDef(c) = s else { continue };
        let base = c.arguments.as_ref();
        let parent = base.and_then(|a| match a.args.as_ref() {
            [ast::Expr::Name(n)] if a.keywords.is_empty() => Some(n.id.as_str()),
            _ => None,
        });
        let bare = base.is_none_or(|a| a.args.is_empty() && a.keywords.is_empty());
        let mut used = Use::default();
        let n = Name::from(c.name.as_str());
        let stable = !globals.dynamic_names.contains(&n)
            && !globals.deleted_names.contains(&n)
            && !globals.ordinary_mi.contains(&c.range)
            && matches!(globals.names.get(&n),Some(crate::scope::Resolution::Class(id)) if Some(id)==definitions.get(&c.range));
        let ok = stable
            && c.decorator_list.is_empty()
            && c.type_params.is_none()
            && (bare || parent.is_some_and(|n| plain.contains(n)))
            && c.body.iter().all(|s| match s {
                ast::Stmt::Pass(_) => true,
                ast::Stmt::FunctionDef(f)
                    if !f.is_async
                        && f.decorator_list.is_empty()
                        && f.type_params.is_none()
                        && f.returns.is_none()
                        && f.parameters.iter().all(|p| p.annotation().is_none())
                        && f.parameters
                            .args
                            .iter()
                            .chain(&f.parameters.posonlyargs)
                            .chain(&f.parameters.kwonlyargs)
                            .all(|p| p.default.is_none())
                        && !f.name.as_str().starts_with("__") =>
                {
                    for s in &f.body {
                        used.visit_stmt(s);
                    }
                    true
                }
                _ => false,
            });
        plain.remove(c.name.as_str());
        if ok && !used.unsupported {
            plain.insert(c.name.as_str());
            if parent.is_some()
                && used.direct
                && let Some(id) = definitions.get(&c.range)
            {
                signed.insert(c.range, *id);
            }
        }
    }
}
