//! 遍历函数作用域并登记嵌套函数。默认值属于定义位置，函数体属于新作用域。
//!
//! def 与 lambda 共用登记流程；递归时只携带直接父作用域，随后由闭包分析
//! 沿父链解析 free / cell。收集器不进入类体，类方法由模块入口单独处理。

use la_arena::Arena;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_base::TextRange;
use ryupy_syntax::ast;
use ryupy_syntax::ast::visitor::{Visitor, walk_expr, walk_stmt};

use crate::closures::ScopeData;
use crate::hir::{ClassId, ClosureInfo, FuncId, Function, FunctionKind, Name};

#[derive(Default)]
pub(crate) struct ScopeCollector {
    postponed_annotations: bool,
    class_annotations: bool,
    /// 实例类的用户 body 另以特殊定义作用域收集，decorator/base 仍归外层。
    skip_class_body: bool,
    assigned: Vec<Name>,
    globals: FxHashSet<Name>,
    nonlocals: Vec<(Name, TextRange)>,
    reads: Vec<(Name, TextRange)>,
    nested: Vec<Nested>,
}

/// 保持发现顺序，避免按函数种类重排后改变环境槽位和诊断顺序。
enum Nested {
    Def(ast::StmtFunctionDef),
    Class(ast::StmtClassDef),
    Lambda(ast::ExprLambda),
    Comprehension(ast::Expr),
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn collect_module_nested(
    body: &[ast::Stmt],
    parent: usize,
    instance_class_cells: bool,
    owned: &FxHashMap<TextRange, ClassId>,
    functions: &mut Arena<Function>,
    scopes: &mut Vec<ScopeData>,
    nested_funcs: &mut FxHashMap<TextRange, FuncId>,
    nested_def_names: &mut FxHashMap<TextRange, Name>,
    lexical_classes: &FxHashMap<TextRange, ClassId>,
) {
    let mut collector = ScopeCollector {
        postponed_annotations: scopes[parent].postponed_annotations,
        skip_class_body: instance_class_cells,
        ..ScopeCollector::default()
    };
    for stmt in body {
        match stmt {
            ast::Stmt::FunctionDef(def) => {
                for decorator in &def.decorator_list {
                    collector.visit_expr(&decorator.expression);
                }
                collector.visit_defaults(&def.parameters);
                if !collector.postponed_annotations
                    && let Some(annotation) = &def.returns
                {
                    collector.visit_expr(annotation);
                }
            }
            ast::Stmt::ClassDef(class) if owned.contains_key(&class.range) => {
                collector.visit_class_header(class);
            }
            ast::Stmt::ClassDef(class) => {
                collector.visit_class_expressions(class);
            }
            _ => {
                let start = collector.nested.len();
                collector.visit_stmt(stmt);
                if !instance_class_cells {
                    // 模块控制流不产生新作用域。其类定义经过通用 visitor，只登记了
                    // header 和类本身；在模块父级补登记获准的字典 RHS，不重扫方法。
                    let mut dicts = Vec::new();
                    for node in &collector.nested[start..] {
                        if let Nested::Class(class) = node
                            && !owned.contains_key(&class.range)
                            && !lexical_classes.contains_key(&class.range)
                        {
                            collect_class_dicts(&class.body, &mut dicts);
                        }
                    }
                    collector.nested.extend(dicts);
                }
            }
        }
    }
    register_discovered(
        collector,
        parent,
        functions,
        scopes,
        nested_funcs,
        nested_def_names,
        lexical_classes,
    );
}

fn collect_class_dicts(items: &[ast::Stmt], out: &mut Vec<Nested>) {
    for item in items {
        match item {
            ast::Stmt::If(branch) => {
                collect_class_dicts(&branch.body, out);
                for clause in &branch.elif_else_clauses {
                    collect_class_dicts(&clause.body, out);
                }
            }
            ast::Stmt::Assign(a) if crate::class_scope::dict_rhs(item).is_some() => {
                out.push(Nested::Comprehension((*a.value).clone()));
            }
            ast::Stmt::AnnAssign(a) if crate::class_scope::dict_rhs(item).is_some() => {
                if let Some(value) = &a.value {
                    out.push(Nested::Comprehension((**value).clone()));
                }
            }
            _ => {}
        }
    }
}

/// 类体只提供特殊 __class__ 绑定；普通属性和类体裸名不能成为方法的 enclosing locals。
/// 方法默认值/装饰表达式中的 lambda 与类体 lambda 在此登记，class decorator/base 不在此。
#[allow(clippy::too_many_arguments)]
pub(crate) fn walk_class_scope(
    class: &ast::StmtClassDef,
    class_id: ClassId,
    parent: usize,
    functions: &mut Arena<Function>,
    scopes: &mut Vec<ScopeData>,
    nested_funcs: &mut FxHashMap<TextRange, FuncId>,
    nested_def_names: &mut FxHashMap<TextRange, Name>,
    lexical_classes: &FxHashMap<TextRange, ClassId>,
) -> usize {
    let mut collector = ScopeCollector {
        postponed_annotations: scopes[parent].postponed_annotations,
        skip_class_body: true,
        ..ScopeCollector::default()
    };
    collector.visit_class_items(&class.body);
    let scope = scopes.len();
    scopes.push(ScopeData {
        postponed_annotations: collector.postponed_annotations,
        func_id: scopes[parent].func_id,
        is_module: false,
        class: Some(class_id),
        class_cell: None,
        range: class.range,
        parent: Some(parent),
        assigned: vec![Name::from("__class__")],
        globals: FxHashSet::default(),
        nonlocals: Vec::new(),
        reads: Vec::new(),
        nested: Vec::new(),
        free: Vec::new(),
        cells: Vec::new(),
    });
    register_discovered(
        collector,
        scope,
        functions,
        scopes,
        nested_funcs,
        nested_def_names,
        lexical_classes,
    );
    scope
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn walk_function_scope(
    body: &[ast::Stmt],
    parameters: &ast::Parameters,
    func_id: FuncId,
    range: TextRange,
    parent: usize,
    functions: &mut Arena<Function>,
    scopes: &mut Vec<ScopeData>,
    nested_funcs: &mut FxHashMap<TextRange, FuncId>,
    nested_def_names: &mut FxHashMap<TextRange, Name>,
    lexical_classes: &FxHashMap<TextRange, ClassId>,
) {
    let mut collector = ScopeCollector {
        postponed_annotations: scopes[parent].postponed_annotations,
        ..ScopeCollector::default()
    };
    for parameter in parameters.iter() {
        collector.push_assigned(Name::from(parameter.name().as_str()));
    }
    // except 的绑定名不以 Expr::Name 出现，复用已有的局部变量扫描补齐。
    for (name, _) in crate::scope::collect_function_bindings(body) {
        collector.push_assigned(name);
    }
    for target in crate::named_local::candidates(body) {
        if target.comprehension.is_some() {
            collector.push_assigned(target.name);
        }
    }
    for stmt in body {
        collector.visit_stmt(stmt);
    }
    let scope = push_scope(&mut collector, func_id, range, parent, scopes);
    register_discovered(
        collector,
        scope,
        functions,
        scopes,
        nested_funcs,
        nested_def_names,
        lexical_classes,
    );
}

fn push_scope(
    collector: &mut ScopeCollector,
    func_id: FuncId,
    range: TextRange,
    parent: usize,
    scopes: &mut Vec<ScopeData>,
) -> usize {
    // 声明为 global / nonlocal 的赋值不创建当前函数的局部绑定。
    collector.assigned.retain(|name| {
        !collector.globals.contains(name) && !collector.nonlocals.iter().any(|(n, _)| n == name)
    });
    let index = scopes.len();
    scopes.push(ScopeData {
        postponed_annotations: collector.postponed_annotations,
        func_id,
        is_module: false,
        class: None,
        class_cell: None,
        range,
        parent: Some(parent),
        assigned: std::mem::take(&mut collector.assigned),
        globals: std::mem::take(&mut collector.globals),
        nonlocals: std::mem::take(&mut collector.nonlocals),
        reads: std::mem::take(&mut collector.reads),
        nested: Vec::new(),
        free: Vec::new(),
        cells: Vec::new(),
    });
    index
}

#[allow(clippy::too_many_arguments)]
fn register_discovered(
    collector: ScopeCollector,
    parent: usize,
    functions: &mut Arena<Function>,
    scopes: &mut Vec<ScopeData>,
    nested_funcs: &mut FxHashMap<TextRange, FuncId>,
    nested_def_names: &mut FxHashMap<TextRange, Name>,
    lexical_classes: &FxHashMap<TextRange, ClassId>,
) {
    for node in collector.nested {
        if let Nested::Class(class) = &node {
            if let Some(&class_id) = lexical_classes.get(&class.range) {
                walk_lexical_class_scope(
                    class,
                    class_id,
                    parent,
                    functions,
                    scopes,
                    nested_funcs,
                    nested_def_names,
                    lexical_classes,
                );
            }
            continue;
        }
        let (name, range) = match &node {
            Nested::Def(def) => (Name::from(def.name.as_str()), def.range),
            Nested::Class(_) => continue,
            Nested::Lambda(lambda) => (Name::from("<lambda>"), lambda.range),
            Nested::Comprehension(expr) => {
                let Some(comp) = crate::comprehension_ast::Comprehension::from_expr(expr) else {
                    continue;
                };
                (Name::from(comp.name()), comp.range)
            }
        };
        scopes[parent].nested.push(range);
        if matches!(node, Nested::Def(_)) {
            nested_def_names.insert(range, name.clone());
        }
        let child = functions.alloc(Function {
            is_comprehension: false,
            definition: None,
            name,
            kind: FunctionKind::Nested,
            params: Vec::new(),
            ret: None,
            body: Default::default(),
            range,
            closure: ClosureInfo::default(),
            is_generator: false,
            is_coroutine: false,
            is_async_generator: false,
            docstring: None,
            annotation_values: Vec::new(),
        });
        nested_funcs.insert(range, child);
        match node {
            Nested::Class(_) => {}
            Nested::Comprehension(expr) => {
                let Some(comp) = crate::comprehension_ast::Comprehension::from_expr(&expr) else {
                    continue;
                };
                let mut collector = ScopeCollector {
                    postponed_annotations: scopes[parent].postponed_annotations,
                    ..ScopeCollector::default()
                };
                // 首个 iterable 在外层读取，其迭代器通过隐藏参数传入。
                for (index, generator) in comp.generators.iter().enumerate() {
                    collector.visit_expr(&generator.target);
                    if index > 0 {
                        collector.visit_expr(&generator.iter);
                    }
                    for condition in &generator.ifs {
                        collector.visit_expr(condition);
                    }
                }
                if let Some(key) = comp.key {
                    collector.visit_expr(key);
                }
                collector.visit_expr(comp.elt);
                // 推导中 := 写真实外层；即使没有显式读也必须捕获该槽。
                for target in crate::named_local::comp_writes(comp) {
                    collector.assigned.retain(|name| name != &target.name);
                    collector.reads.push((target.name, target.range));
                }
                let scope = push_scope(&mut collector, child, range, parent, scopes);
                register_discovered(
                    collector,
                    scope,
                    functions,
                    scopes,
                    nested_funcs,
                    nested_def_names,
                    lexical_classes,
                );
            }
            Nested::Def(def) => walk_function_scope(
                &def.body,
                &def.parameters,
                child,
                range,
                parent,
                functions,
                scopes,
                nested_funcs,
                nested_def_names,
                lexical_classes,
            ),
            Nested::Lambda(lambda) => {
                let mut collector = ScopeCollector {
                    postponed_annotations: scopes[parent].postponed_annotations,
                    ..ScopeCollector::default()
                };
                if let Some(parameters) = &lambda.parameters {
                    for parameter in parameters.iter() {
                        collector.push_assigned(Name::from(parameter.name().as_str()));
                    }
                }
                collector.visit_expr(&lambda.body);
                let scope = push_scope(&mut collector, child, range, parent, scopes);
                register_discovered(
                    collector,
                    scope,
                    functions,
                    scopes,
                    nested_funcs,
                    nested_def_names,
                    lexical_classes,
                );
            }
        }
    }
}

impl ScopeCollector {
    fn visit_class_header(&mut self, class: &ast::StmtClassDef) {
        for decorator in &class.decorator_list {
            self.visit_expr(&decorator.expression);
        }
        if let Some(arguments) = &class.arguments {
            for base in &arguments.args {
                self.visit_expr(base);
            }
        }
    }

    fn visit_class_expressions(&mut self, class: &ast::StmtClassDef) {
        self.visit_class_header(class);
        if !self.skip_class_body {
            self.visit_class_items(&class.body);
        }
    }

    // 条件内的方法依旧是已登记的类方法，不再当模块嵌套函数重复分配。
    fn visit_class_items(&mut self, items: &[ast::Stmt]) {
        for item in items {
            if let ast::Stmt::If(branch) = item {
                self.visit_expr(&branch.test);
                self.visit_class_items(&branch.body);
                for clause in &branch.elif_else_clauses {
                    if let Some(test) = &clause.test {
                        self.visit_expr(test);
                    }
                    self.visit_class_items(&clause.body);
                }
            } else if let ast::Stmt::FunctionDef(def) = item {
                for decorator in &def.decorator_list {
                    self.visit_expr(&decorator.expression);
                }
                self.visit_defaults(&def.parameters);
                if !self.postponed_annotations
                    && let Some(annotation) = &def.returns
                {
                    self.visit_expr(annotation);
                }
            } else {
                self.visit_stmt(item);
                if !self.postponed_annotations
                    && let ast::Stmt::AnnAssign(annotation) = item
                {
                    self.visit_expr(&annotation.annotation);
                }
            }
        }
    }

    fn push_assigned(&mut self, name: Name) {
        if !self.assigned.contains(&name) {
            self.assigned.push(name);
        }
    }

    /// 默认值在外层求值：读到的变量和内含的 lambda 都归入当前收集器。
    fn visit_defaults(&mut self, parameters: &ast::Parameters) {
        for parameter in parameters.iter() {
            if !self.postponed_annotations
                && let Some(annotation) = parameter.annotation()
            {
                self.visit_expr(annotation);
            }
        }
        for parameter in parameters.iter_non_variadic_params() {
            if let Some(default) = &parameter.default {
                self.visit_expr(default);
            }
        }
    }
}

impl<'a> Visitor<'a> for ScopeCollector {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::FunctionDef(def) => {
                self.push_assigned(Name::from(def.name.as_str()));
                for decorator in &def.decorator_list {
                    self.visit_expr(&decorator.expression);
                }
                self.visit_defaults(&def.parameters);
                if !self.postponed_annotations
                    && let Some(annotation) = &def.returns
                {
                    self.visit_expr(annotation);
                }
                self.nested.push(Nested::Def(def.clone()));
            }
            ast::Stmt::ClassDef(class) => {
                self.push_assigned(Name::from(class.name.as_str()));
                self.visit_class_header(class);
                self.nested.push(Nested::Class(class.clone()));
            }
            // 函数局部注解从不执行；类体需执行的旧模式注解由visit_class_expressions单独处理。
            ast::Stmt::AnnAssign(assign) => {
                if self.class_annotations && !self.postponed_annotations {
                    self.visit_expr(&assign.annotation);
                }
                self.visit_expr(&assign.target);
                if let Some(value) = &assign.value {
                    self.visit_expr(value);
                }
            }
            ast::Stmt::Global(global) => {
                self.globals
                    .extend(global.names.iter().map(|n| Name::from(n.as_str())));
            }
            ast::Stmt::Nonlocal(nonlocal) => {
                self.nonlocals.extend(
                    nonlocal
                        .names
                        .iter()
                        .map(|n| (Name::from(n.as_str()), n.range)),
                );
            }
            // 增量赋值的 Name 带 Store 上下文，但旧值仍然会被读取。
            ast::Stmt::AugAssign(assign) => {
                if let ast::Expr::Name(name) = assign.target.as_ref() {
                    self.reads.push((Name::from(name.id.as_str()), name.range));
                }
                walk_stmt(self, stmt);
            }
            _ => walk_stmt(self, stmt),
        }
    }

    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Name(name) => match name.ctx {
                ast::ExprContext::Load => {
                    self.reads.push((Name::from(name.id.as_str()), name.range))
                }
                ast::ExprContext::Store | ast::ExprContext::Del => {
                    self.push_assigned(Name::from(name.id.as_str()))
                }
                ast::ExprContext::Invalid => {}
            },
            ast::Expr::ListComp(_)
            | ast::Expr::DictComp(_)
            | ast::Expr::SetComp(_)
            | ast::Expr::Generator(_) => {
                if let Some(comp) = crate::comprehension_ast::Comprehension::from_expr(expr) {
                    if let Some(first) = comp.generators.first() {
                        self.visit_expr(&first.iter);
                    }
                    self.nested.push(Nested::Comprehension(expr.clone()));
                }
            }
            ast::Expr::Lambda(lambda) => {
                if let Some(parameters) = &lambda.parameters {
                    self.visit_defaults(parameters);
                }
                self.nested.push(Nested::Lambda(lambda.clone()));
            }
            _ => walk_expr(self, expr),
        }
    }
}

/// 新类的body在定义者CFG展开；方法与lambda经特殊类scope捕获fresh __class__。
#[allow(clippy::too_many_arguments)]
fn walk_lexical_class_scope(
    class: &ast::StmtClassDef,
    class_id: ClassId,
    parent: usize,
    functions: &mut Arena<Function>,
    scopes: &mut Vec<ScopeData>,
    nested_funcs: &mut FxHashMap<TextRange, FuncId>,
    nested_def_names: &mut FxHashMap<TextRange, Name>,
    lexical_classes: &FxHashMap<TextRange, ClassId>,
) {
    let mut collector = ScopeCollector {
        postponed_annotations: scopes[parent].postponed_annotations,
        skip_class_body: true,
        class_annotations: true,
        ..ScopeCollector::default()
    };
    for item in &class.body {
        collector.visit_stmt(item);
    }
    // 绑定名按整个class suite判定，不让x=x读取外函数cell。
    let reads: Vec<_> = collector
        .reads
        .iter()
        .filter(|(name, _)| !collector.assigned.contains(name) && !collector.globals.contains(name))
        .cloned()
        .collect();
    // 类体读取不是定义者的LOAD_FAST：本函数局部也必须形成cell，
    // 才能在未绑定时遵循free读取的NameError，并保持后来赋值可见。
    for (name, range) in reads {
        if name.as_str() == "__class__" && scopes[parent].class.is_some() {
            continue;
        }
        let mut owner = parent;
        while scopes[owner].class.is_some() {
            let Some(next) = scopes[owner].parent else {
                break;
            };
            owner = next;
        }
        if !scopes[owner].is_module
            && scopes[owner].assigned_contains(&name)
            && !scopes[owner].globals.contains(&name)
        {
            if !scopes[owner].cells_contains(&name) {
                scopes[owner].cells.push(name);
            }
        } else {
            scopes[owner].reads.push((name, range));
        }
    }
    scopes[parent].nested.push(class.range);
    let scope = scopes.len();
    scopes.push(ScopeData {
        postponed_annotations: collector.postponed_annotations,
        func_id: scopes[parent].func_id,
        is_module: false,
        class: Some(class_id),
        class_cell: None,
        range: class.range,
        parent: Some(parent),
        assigned: vec![Name::from("__class__")],
        globals: FxHashSet::default(),
        nonlocals: Vec::new(),
        reads: Vec::new(),
        nested: Vec::new(),
        free: Vec::new(),
        cells: Vec::new(),
    });
    register_discovered(
        collector,
        scope,
        functions,
        scopes,
        nested_funcs,
        nested_def_names,
        lexical_classes,
    );
}
