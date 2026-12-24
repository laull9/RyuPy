//! Cold bounded returned-owner discovery. This proves only a source selection, never
//! a callable value at runtime. Actual CIL owner/State/Env registration is unchanged.
use crate::modules::SourceModule;
use ryupy_base::FileId;
use ryupy_hir::{
    AssignTarget, Binding, Builtin, CmpOp, ExprId, ExprKind, FuncId, FunctionKind, LocalId, Module,
    ModuleVarId, StmtId, StmtKind,
};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
struct FnKey {
    module: usize,
    function: FuncId,
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct Owner {
    module: usize,
    leaves: BTreeSet<FuncId>,
    roots: BTreeSet<FuncId>,
}

#[derive(Clone, Debug, PartialEq, Eq, Default)]
enum Value {
    #[default]
    Unknown,
    Factory(FnKey),
    Owner(Owner),
}

fn join(a: Value, b: Value) -> Value {
    match (a, b) {
        (Value::Factory(a), Value::Factory(b)) if a == b => Value::Factory(a),
        (Value::Owner(mut a), Value::Owner(b)) if a.module == b.module => {
            a.leaves.extend(b.leaves);
            a.roots.extend(b.roots);
            Value::Owner(a)
        }
        _ => Value::Unknown,
    }
}

#[derive(Clone, Default)]
struct Env {
    locals: BTreeMap<LocalId, Value>,
    globals: BTreeMap<ModuleVarId, Value>,
}

fn merge_map<K: Ord + Copy>(a: BTreeMap<K, Value>, b: BTreeMap<K, Value>) -> BTreeMap<K, Value> {
    a.into_iter()
        .filter_map(|(key, value)| {
            let value = join(value, b.get(&key).cloned().unwrap_or_default());
            (value != Value::Unknown).then_some((key, value))
        })
        .collect()
}
fn merge(a: Env, b: Env) -> Env {
    Env {
        locals: merge_map(a.locals, b.locals),
        globals: merge_map(a.globals, b.globals),
    }
}
fn merge_normal(a: Option<Env>, b: Option<Env>) -> Option<Env> {
    match (a, b) {
        (Some(a), Some(b)) => Some(merge(a, b)),
        (a, b) => a.or(b),
    }
}
fn set(env: &mut Env, target: &AssignTarget, value: Value) {
    match target {
        AssignTarget::Local(id) => {
            env.locals.insert(*id, value);
        }
        AssignTarget::ModuleVar(id) => {
            env.globals.insert(*id, value);
        }
        _ => {}
    }
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
struct Site {
    start: usize,
    end: usize,
    lexical: String,
}
fn site(module: &Module, id: FuncId) -> Option<Site> {
    let f = &module.functions[id];
    Some(Site {
        start: f.range.start().to_usize(),
        end: f.range.end().to_usize(),
        lexical: f.definition.as_ref()?.lexical_qualname.clone(),
    })
}
#[derive(Clone, Debug)]
pub(crate) struct Witness {
    file: FileId,
    module_name: String,
    roots: Vec<(Site, BTreeSet<Site>)>,
}
pub(crate) struct Proof<'a> {
    index: usize,
    source: &'a SourceModule,
    pub(crate) witness: Witness,
}
impl Proof<'_> {
    pub(crate) fn index(&self) -> usize {
        self.index
    }
    pub(crate) fn matches(&self, index: usize, source: &SourceModule) -> bool {
        self.index == index && std::ptr::eq(self.source, source)
    }
}

#[derive(Default)]
struct Facts {
    exports: BTreeMap<String, FuncId>,
    // ModuleVar roots are actual import/definition slots, not names guessed at a use.
    globals: BTreeMap<ModuleVarId, Value>,
    module_objects: BTreeMap<ModuleVarId, usize>,
    named_slots: BTreeSet<ModuleVarId>,
    writes: BTreeMap<ModuleVarId, usize>,
}
fn count_write(facts: &mut Facts, id: ModuleVarId) {
    *facts.writes.entry(id).or_default() += 1;
}
fn ordinary(module: &Module, id: FuncId) -> bool {
    let f = &module.functions[id];
    f.definition.is_some()
        && matches!(f.kind, FunctionKind::User | FunctionKind::Nested)
        && !f.is_comprehension
        && !f.is_generator
        && !f.is_coroutine
        && !f.is_async_generator
        && f.closure.class_cell.is_none()
}

fn publication(module: &Module, source: usize) -> Option<Facts> {
    let mut facts = Facts::default();
    for (_, function) in module.functions.iter() {
        for (_, stmt) in function.body.stmts.iter() {
            match &stmt.kind {
                StmtKind::Assign {
                    target: AssignTarget::ModuleVar(id),
                    ..
                }
                | StmtKind::NestedDef {
                    target: AssignTarget::ModuleVar(id),
                    ..
                }
                | StmtKind::DecoratedDef {
                    target: AssignTarget::ModuleVar(id),
                    ..
                } => {
                    count_write(&mut facts, *id);
                }
                StmtKind::Import {
                    bind: Binding::ModuleVar(id),
                    ..
                } => {
                    count_write(&mut facts, *id);
                }
                StmtKind::ImportFrom { names, .. } => {
                    for (_, bind) in names {
                        if let Binding::ModuleVar(id) = bind {
                            count_write(&mut facts, *id);
                        }
                    }
                }
                StmtKind::Try { handlers, .. } => {
                    for id in handlers {
                        if let Some(Binding::ModuleVar(var)) = function.body.handlers[*id].name {
                            count_write(&mut facts, var);
                        }
                    }
                }
                _ => {}
            }
        }
    }
    for id in &module.functions[module.main].body.root {
        let (fid, dynamic_slot) = match &module.functions[module.main].body.stmts[*id].kind {
            StmtKind::FunctionDefaults(fid) => (*fid, None),
            StmtKind::NestedDef {
                func,
                target: AssignTarget::ModuleVar(slot),
            } => (*func, Some(*slot)),
            // Actual Instance HIR lowers undecorated top-level def to this
            // publication. Nonempty decorators never establish identity.
            StmtKind::DecoratedDef {
                func,
                target: AssignTarget::ModuleVar(slot),
                decorators,
            } if module.info.instance_globals
                && module.info.instance_capabilities.owned_closure_reflection
                && decorators.is_empty() =>
            {
                (*func, Some(*slot))
            }
            _ => continue,
        };
        if !module.top_functions.contains(&fid)
            || module.functions[fid].range != module.functions[module.main].body.stmts[*id].range
            || !ordinary(module, fid)
            || module.functions[fid].kind != FunctionKind::User
        {
            continue;
        }
        let name = module.functions[fid].name.as_str();
        if let Some(slot) = dynamic_slot {
            if module.vars[slot].name.as_str() != name || facts.writes.get(&slot) != Some(&1) {
                continue;
            }
            facts.globals.insert(
                slot,
                Value::Factory(FnKey {
                    module: source,
                    function: fid,
                }),
            );
        } else if module.vars.iter().any(|(_, var)| var.name.as_str() == name) {
            // Legacy static def cannot issue a receipt through an ambiguous module slot.
            continue;
        }
        if facts.exports.insert(name.to_owned(), fid).is_some() {
            return None;
        }
    }
    Some(facts)
}

struct Graph<'a> {
    modules: Vec<&'a Module>,
    facts: Vec<Facts>,
    names: BTreeMap<String, usize>,
}
impl<'a> Graph<'a> {
    fn new(modules: Vec<&'a Module>, final_source: bool) -> Option<Self> {
        let mut graph = Self {
            modules,
            facts: Vec::new(),
            names: BTreeMap::new(),
        };
        for (index, module) in graph.modules.iter().enumerate() {
            if graph
                .names
                .insert(module.info.name.clone(), index)
                .is_some()
            {
                return None;
            }
            graph.facts.push(publication(module, index)?);
        }
        if final_source {
            // Same-source final HIR reproof does not borrow external preview IDs or import slots.
            return Some(graph);
        }
        for i in 0..graph.modules.len() {
            let module = graph.modules[i];
            for (fid, function) in module.functions.iter() {
                for (sid, stmt) in function.body.stmts.iter() {
                    match &stmt.kind {
                        StmtKind::Import {
                            module: name,
                            bind: Binding::ModuleVar(slot),
                            bind_root: false,
                        } => {
                            let source = *graph.names.get(name)?;
                            if graph.facts[i].writes.get(slot) != Some(&1) {
                                return None;
                            }
                            graph.facts[i].module_objects.insert(*slot, source);
                        }
                        StmtKind::ImportFrom {
                            module: name,
                            names,
                            star_explicit: None,
                            relative: None,
                        } => {
                            let source = *graph.names.get(name)?;
                            for (member, bind) in names {
                                let Binding::ModuleVar(slot) = bind else {
                                    return None;
                                };
                                if graph.facts[i].writes.get(slot) != Some(&1) {
                                    return None;
                                }
                                graph.facts[i].named_slots.insert(*slot);
                                if fid == module.main && function.body.root.contains(&sid) {
                                    let fact = graph.imported(source, member);
                                    graph.facts[i].globals.insert(*slot, fact);
                                }
                            }
                        }
                        StmtKind::Import { .. } | StmtKind::ImportFrom { .. } => return None,
                        _ => {}
                    }
                }
            }
        }
        Some(graph)
    }
    fn imported(&self, source: usize, member: &str) -> Value {
        self.facts[source]
            .exports
            .get(member)
            .map_or(Value::Unknown, |function| {
                Value::Factory(FnKey {
                    module: source,
                    function: *function,
                })
            })
    }
}

struct Solver {
    memo: BTreeMap<FnKey, Value>,
    active: BTreeSet<FnKey>,
    budget: usize,
}
impl Solver {
    fn new() -> Self {
        Self {
            memo: BTreeMap::new(),
            active: BTreeSet::new(),
            budget: 16_384,
        }
    }
    fn tick(&mut self) -> bool {
        if self.budget == 0 {
            return false;
        }
        self.budget -= 1;
        true
    }

    fn summary(&mut self, graph: &Graph<'_>, key: FnKey) -> Value {
        if let Some(value) = self.memo.get(&key) {
            return value.clone();
        }
        if self.active.len() >= 12 || !self.tick() || !self.active.insert(key) {
            return Value::Unknown;
        }
        let module = graph.modules[key.module];
        let f = &module.functions[key.function];
        let result = if ordinary(module, key.function)
            && f.kind == FunctionKind::User
            && f.closure.free.is_empty()
        {
            let env = Env {
                globals: graph.facts[key.module].globals.clone(),
                ..Default::default()
            };
            let mut returned = Vec::new();
            let normal = self.factory_block(graph, key, &f.body.root, env, &mut returned);
            if normal.is_some() || returned.is_empty() || self.budget == 0 {
                Value::Unknown
            } else {
                let mut iter = returned.into_iter();
                let value = iter.next().unwrap_or_default();
                let mut value = iter.fold(value, join);
                if let Value::Owner(owner) = &mut value
                    && owner.module == key.module
                {
                    owner.roots.insert(key.function);
                }
                value
            }
        } else {
            Value::Unknown
        };
        self.active.remove(&key);
        self.memo.insert(key, result.clone());
        result
    }

    fn factory_block(
        &mut self,
        graph: &Graph<'_>,
        key: FnKey,
        ids: &[StmtId],
        mut env: Env,
        returned: &mut Vec<Value>,
    ) -> Option<Env> {
        let module = graph.modules[key.module];
        let body = &module.functions[key.function].body;
        for id in ids {
            if !self.tick() {
                returned.push(Value::Unknown);
                return None;
            }
            match &body.stmts[*id].kind {
                StmtKind::NestedDef {
                    func,
                    target: AssignTarget::Local(slot),
                } if ordinary(module, *func)
                    && module.functions[*func].kind == FunctionKind::Nested =>
                {
                    env.locals.insert(
                        *slot,
                        Value::Owner(Owner {
                            module: key.module,
                            leaves: BTreeSet::from([*func]),
                            roots: BTreeSet::from([key.function]),
                        }),
                    );
                }
                StmtKind::Assign {
                    target: AssignTarget::Local(slot),
                    value,
                } => {
                    let value = self.eval(graph, key.module, body, *value, &env, &mut Vec::new());
                    env.locals.insert(*slot, value);
                }
                StmtKind::If { then_, else_, .. } => {
                    let a = self.factory_block(graph, key, then_, env.clone(), returned);
                    let b = self.factory_block(graph, key, else_, env, returned);
                    env = merge_normal(a, b)?;
                }
                StmtKind::Return(value) => {
                    returned.push(value.map_or(Value::Unknown, |id| {
                        self.eval(graph, key.module, body, id, &env, &mut Vec::new())
                    }));
                    return None;
                }
                StmtKind::Pass => {}
                _ => {
                    returned.push(Value::Unknown);
                    return None;
                }
            }
        }
        Some(env)
    }

    fn eval(
        &mut self,
        graph: &Graph<'_>,
        module: usize,
        body: &ryupy_hir::Body,
        id: ExprId,
        env: &Env,
        demands: &mut Vec<Owner>,
    ) -> Value {
        if !self.tick() {
            return Value::Unknown;
        }
        match &body.exprs[id].kind {
            ExprKind::Local(id) => env.locals.get(id).cloned().unwrap_or_default(),
            ExprKind::ModuleVar(id) => env.globals.get(id).cloned().unwrap_or_default(),
            ExprKind::Func(function)
                if graph.facts[module].exports.values().any(|f| f == function) =>
            {
                Value::Factory(FnKey {
                    module,
                    function: *function,
                })
            }
            ExprKind::Call { callee, args } => {
                let callee = self.eval(graph, module, body, *callee, env, demands);
                for arg in args {
                    self.eval(graph, module, body, arg.expr(), env, demands);
                }
                if let Value::Factory(key) = callee {
                    self.summary(graph, key)
                } else {
                    Value::Unknown
                }
            }
            ExprKind::Attribute { base, name } => {
                let value = self.eval(graph, module, body, *base, env, demands);
                if name.as_str() == "__globals__"
                    && let Value::Owner(owner) = value
                {
                    demands.push(owner);
                }
                Value::Unknown
            }
            ExprKind::IfExp { cond, then_, else_ } => {
                self.eval(graph, module, body, *cond, env, demands);
                let a = self.eval(graph, module, body, *then_, env, demands);
                let b = self.eval(graph, module, body, *else_, env, demands);
                join(a, b)
            }
            ExprKind::Unary { operand, .. } => {
                self.eval(graph, module, body, *operand, env, demands);
                Value::Unknown
            }
            ExprKind::Binary { lhs, rhs, .. }
            | ExprKind::Compare { lhs, rhs, .. }
            | ExprKind::BoolOp { lhs, rhs, .. } => {
                self.eval(graph, module, body, *lhs, env, demands);
                self.eval(graph, module, body, *rhs, env, demands);
                Value::Unknown
            }
            ExprKind::Subscript { base, index } => {
                self.eval(graph, module, body, *base, env, demands);
                self.eval(graph, module, body, *index, env, demands);
                Value::Unknown
            }
            ExprKind::Tuple(items)
            | ExprKind::CompareChain {
                operands: items, ..
            } => {
                for item in items {
                    self.eval(graph, module, body, *item, env, demands);
                }
                Value::Unknown
            }
            _ => Value::Unknown,
        }
    }

    fn entry_block(
        &mut self,
        graph: &Graph<'_>,
        entry: usize,
        ids: &[StmtId],
        mut env: Env,
        demands: &mut Vec<Owner>,
    ) -> Option<Env> {
        let module = graph.modules[entry];
        let body = &module.functions[module.main].body;
        for id in ids {
            if !self.tick() {
                return None;
            }
            match &body.stmts[*id].kind {
                StmtKind::Assign { target, value } => {
                    let value = self.eval(graph, entry, body, *value, &env, demands);
                    set(&mut env, target, value);
                }
                StmtKind::ImportFrom { module, names, .. } => {
                    let source = *graph.names.get(module)?;
                    for (name, bind) in names {
                        if let Binding::ModuleVar(slot) = bind {
                            env.globals.insert(*slot, graph.imported(source, name));
                        }
                    }
                }
                StmtKind::Expr(value) => {
                    self.eval(graph, entry, body, *value, &env, demands);
                }
                StmtKind::If { cond, then_, else_ } => {
                    self.eval(graph, entry, body, *cond, &env, demands);
                    let a = self.entry_block(graph, entry, then_, env.clone(), demands);
                    let b = self.entry_block(graph, entry, else_, env, demands);
                    env = merge_normal(a, b)?;
                }
                StmtKind::Try {
                    body: try_body,
                    handlers,
                    orelse,
                    finalbody,
                } => {
                    let normal = self.entry_block(graph, entry, try_body, env.clone(), demands);
                    let mut normal = normal
                        .and_then(|state| self.entry_block(graph, entry, orelse, state, demands));
                    // Exception can occur before any guarded statement completed. No
                    // handler may infer a saved owner from partially initialized slots.
                    for id in handlers {
                        let handler = &body.handlers[*id];
                        let branch =
                            self.entry_block(graph, entry, &handler.body, Env::default(), demands);
                        normal = merge_normal(normal, branch);
                    }
                    env = self.entry_block(graph, entry, finalbody, normal?, demands)?;
                }
                StmtKind::Raise { .. } | StmtKind::Return(_) => return None,
                _ => {}
            }
        }
        Some(env)
    }
}

fn literal_scalar(body: &ryupy_hir::Body, id: ExprId) -> bool {
    matches!(body.exprs[id].kind, ExprKind::Literal(_))
}
fn scalar_initial(body: &ryupy_hir::Body, id: ExprId) -> bool {
    match &body.exprs[id].kind {
        ExprKind::Literal(_) => true,
        ExprKind::IfExp { then_, else_, .. } => {
            literal_scalar(body, *then_) && literal_scalar(body, *else_)
        }
        _ => false,
    }
}
fn scalar_keys(graph: &Graph<'_>, source: usize) -> BTreeSet<String> {
    let module = graph.modules[source];
    let main = &module.functions[module.main].body;
    main.root
        .iter()
        .filter_map(|id| {
            if let StmtKind::Assign {
                target: AssignTarget::ModuleVar(slot),
                value,
            } = &main.stmts[*id].kind
                && graph.facts[source].writes.get(slot) == Some(&1)
                && scalar_initial(main, *value)
                && !graph.facts[source].globals.contains_key(slot)
                && !module.vars[*slot].is_global
            {
                Some(module.vars[*slot].name.as_str().to_owned())
            } else {
                None
            }
        })
        .collect()
}
fn literal_key(body: &ryupy_hir::Body, id: ExprId) -> Option<&str> {
    match &body.exprs[id].kind {
        ExprKind::Literal(ryupy_hir::Literal::Str(key)) => Some(key),
        _ => None,
    }
}
fn module_ref(facts: &Facts, body: &ryupy_hir::Body, id: ExprId) -> Option<usize> {
    match body.exprs[id].kind {
        ExprKind::ModuleVar(slot) => facts.module_objects.get(&slot).copied(),
        _ => None,
    }
}
fn view_expr(body: &ryupy_hir::Body, id: ExprId, views: &BTreeSet<ModuleVarId>) -> bool {
    match &body.exprs[id].kind {
        ExprKind::ModuleVar(slot) => views.contains(slot),
        ExprKind::Attribute { name, .. } => matches!(name.as_str(), "__globals__" | "__dict__"),
        _ => false,
    }
}
fn view_slots(body: &ryupy_hir::Body) -> BTreeSet<ModuleVarId> {
    let mut slots = BTreeSet::new();
    loop {
        let size = slots.len();
        for (_, stmt) in body.stmts.iter() {
            if let StmtKind::Assign {
                target: AssignTarget::ModuleVar(slot),
                value,
            } = &stmt.kind
                && view_expr(body, *value, &slots)
            {
                slots.insert(*slot);
            }
        }
        if size == slots.len() {
            return slots;
        }
    }
}

fn cell_slots(body: &ryupy_hir::Body) -> BTreeSet<ModuleVarId> {
    let mut slots = BTreeSet::new();
    loop {
        let size = slots.len();
        for (_, stmt) in body.stmts.iter() {
            if let StmtKind::Assign {
                target: AssignTarget::ModuleVar(slot),
                value,
            } = &stmt.kind
            {
                let known = match &body.exprs[*value].kind {
                    ExprKind::Attribute { name, .. } => name.as_str() == "__closure__",
                    ExprKind::ModuleVar(var) => slots.contains(var),
                    _ => false,
                };
                if known {
                    slots.insert(*slot);
                }
            }
        }
        if size == slots.len() {
            return slots;
        }
    }
}
fn known_cell(body: &ryupy_hir::Body, base: ExprId, slots: &BTreeSet<ModuleVarId>) -> bool {
    matches!(body.exprs[base].kind, ExprKind::Subscript { base, index }
        if matches!(body.exprs[base].kind, ExprKind::ModuleVar(var) if slots.contains(&var))
            && matches!(body.exprs[index].kind, ExprKind::Literal(ryupy_hir::Literal::Int(_))))
}

/// Initial discovery does not let arbitrary module objects, dictionary views or
/// writable callable references escape through a new route. This scans actual HIR
/// uses, including unreachable branches. Unsupported shapes do not select an owner.
fn graph_safe(graph: &Graph<'_>, owner: usize, entry: usize, solver: &mut Solver) -> bool {
    let keys = scalar_keys(graph, owner);
    for (i, module) in graph.modules.iter().enumerate() {
        if !module.classes.is_empty() || (i == entry && !module.top_functions.is_empty()) {
            return false;
        }
        let main = &module.functions[module.main].body;
        for (fid, f) in module.functions.iter() {
            if f.is_generator
                || f.is_coroutine
                || f.is_async_generator
                || f.is_comprehension
                || f.closure.class_cell.is_some()
                || f.params.iter().any(|p| p.default.is_some())
            {
                return false;
            }
            if f.annotation_values.iter().any(|(_, value)| {
                f.kind != FunctionKind::User
                    || main
                        .exprs
                        .iter()
                        .find(|(id, _)| id == value)
                        .is_none_or(|(_, expr)| {
                            !matches!(
                                expr.kind,
                                ExprKind::Builtin(Builtin::Int | Builtin::Float | Builtin::Str)
                            )
                        })
            }) {
                return false;
            }
            let body = &f.body;
            let views = view_slots(body);
            let cells = cell_slots(body);
            let facts = &graph.facts[i];
            let view = |id| view_expr(body, id, &views);
            let module_value = |id| module_ref(facts, body, id).is_some();
            let tainted = |id| view(id) || module_value(id);
            // Every direct expression use has a role; only the identity/subscript
            // readers and simple aliases below may handle a namespace view.
            for (_, expr) in body.exprs.iter() {
                let ok = match &expr.kind {
                    ExprKind::Literal(_)
                    | ExprKind::Local(_)
                    | ExprKind::ModuleVar(_)
                    | ExprKind::Free(_)
                    | ExprKind::Func(_)
                    | ExprKind::ModuleFile(_)
                    | ExprKind::ModuleMetadata(_, _)
                    | ExprKind::Builtin(
                        Builtin::Print
                        | Builtin::Int
                        | Builtin::Float
                        | Builtin::Str
                        | Builtin::Exception(_),
                    ) => true,
                    ExprKind::Attribute { base, name } => {
                        !view(*base)
                            && (!matches!(
                                name.as_str(),
                                "__globals__" | "__dict__" | "__closure__"
                            ) || (i == entry && fid == module.main))
                    }
                    ExprKind::Call { callee, args } => {
                        !tainted(*callee)
                            && matches!(
                                body.exprs[*callee].kind,
                                ExprKind::Func(_)
                                    | ExprKind::ModuleVar(_)
                                    | ExprKind::Local(_)
                                    | ExprKind::Builtin(_)
                            )
                            && args.iter().all(|arg| {
                                matches!(
                                    arg,
                                    ryupy_hir::CallArg::Positional(_)
                                        | ryupy_hir::CallArg::Keyword(_, _)
                                ) && !tainted(arg.expr())
                            })
                    }
                    ExprKind::IfExp { cond, then_, else_ } => {
                        [*cond, *then_, *else_].into_iter().all(|id| !tainted(id))
                    }
                    ExprKind::Unary { operand, .. } => !tainted(*operand),
                    ExprKind::Binary { lhs, rhs, .. } | ExprKind::BoolOp { lhs, rhs, .. } => {
                        !tainted(*lhs) && !tainted(*rhs)
                    }
                    ExprKind::Compare { op, lhs, rhs } => {
                        (!tainted(*lhs) && !tainted(*rhs)) || matches!(op, CmpOp::Is | CmpOp::IsNot)
                    }
                    ExprKind::CompareChain { operands, ops } => {
                        operands.iter().all(|id| !tainted(*id))
                            || ops.iter().all(|op| matches!(op, CmpOp::Is | CmpOp::IsNot))
                    }
                    ExprKind::Tuple(items) => items.iter().all(|id| !tainted(*id)),
                    ExprKind::Subscript { base, index } => {
                        !module_value(*base)
                            && !tainted(*index)
                            && (!view(*base) || literal_key(body, *index).is_some())
                    }
                    _ => false,
                };
                if !ok {
                    return false;
                }
            }
            for (_, stmt) in body.stmts.iter() {
                let ok = match &stmt.kind {
                    StmtKind::Assign { target, value } => match target {
                        AssignTarget::ModuleVar(_) => !module_value(*value),
                        AssignTarget::Local(_) | AssignTarget::Free(_) => !tainted(*value),
                        AssignTarget::Attribute { base, name } => {
                            if tainted(*value) || view(*base) {
                                false
                            } else if let Some(target) = module_ref(facts, body, *base) {
                                let target_module = graph.modules[target];
                                let target_facts = &graph.facts[target];
                                let ordinary_slot = target_module
                                    .vars
                                    .iter()
                                    .find(|(_, var)| var.name.as_str() == name.as_str())
                                    .is_some_and(|(slot, _)| {
                                        !target_facts.module_objects.contains_key(&slot)
                                            && !target_facts.globals.contains_key(&slot)
                                            && !target_facts.named_slots.contains(&slot)
                                            && !target_facts.exports.contains_key(name.as_str())
                                    });
                                // Existing failure-generation publication may store a
                                // genuinely returned function in an ordinary other-module
                                // slot. It never proves a consumer from that slot.
                                ordinary_slot
                                    && (literal_scalar(body, *value)
                                        || (i == owner
                                            && fid == module.main
                                            && matches!(solver.eval(graph, i, body, *value,
                                            &Env { globals: facts.globals.clone(), ..Default::default() },
                                            &mut Vec::new()), Value::Owner(found) if found.module == owner)))
                            } else {
                                name.as_str() == "cell_contents"
                                    && known_cell(body, *base, &cells)
                                    && literal_scalar(body, *value)
                            }
                        }
                        AssignTarget::Subscript { base, index } => {
                            !module_value(*base)
                                && !tainted(*value)
                                && literal_key(body, *index).is_some_and(|key| keys.contains(key))
                                && literal_scalar(body, *value)
                        }
                        AssignTarget::Sequence(_) => false,
                    },
                    StmtKind::Delete(targets) => targets.iter().all(|id| {
                        matches!(&body.exprs[*id].kind, ExprKind::Subscript { base, index }
                            if !module_value(*base)
                                && literal_key(body, *index).is_some_and(|key| keys.contains(key)))
                    }),
                    StmtKind::Expr(id) => !module_value(*id),
                    StmtKind::Return(id) => id.is_none_or(|id| !tainted(id)),
                    StmtKind::Raise { value, cause } => {
                        value.is_none_or(|id| !tainted(id)) && cause.is_none_or(|id| !tainted(id))
                    }
                    StmtKind::If { cond, .. } => !tainted(*cond),
                    StmtKind::Try { .. }
                    | StmtKind::Pass
                    | StmtKind::Import { .. }
                    | StmtKind::ImportFrom { .. }
                    | StmtKind::FunctionDefaults(_)
                    | StmtKind::NestedDef { .. } => true,
                    _ => false,
                };
                if !ok {
                    return false;
                }
            }
        }
    }
    solver.budget != 0
}

fn witness(graph: &Graph<'_>, owner: &Owner, solver: &mut Solver) -> Option<Witness> {
    let module = graph.modules[owner.module];
    let mut roots = Vec::new();
    for &function in &owner.roots {
        let Value::Owner(result) = solver.summary(
            graph,
            FnKey {
                module: owner.module,
                function,
            },
        ) else {
            return None;
        };
        if result.module != owner.module {
            return None;
        }
        let leaves = result
            .leaves
            .into_iter()
            .map(|f| site(module, f))
            .collect::<Option<BTreeSet<_>>>()?;
        roots.push((site(module, function)?, leaves));
    }
    (!roots.is_empty()).then_some(Witness {
        file: module.file,
        module_name: module.info.name.clone(),
        roots,
    })
}

pub(super) fn discover<'a>(
    sess: &crate::Session,
    sources: &'a [SourceModule],
    entry: usize,
) -> Option<Proof<'a>> {
    // The proof does not yet cover an eager annotation's arbitrary expression
    // side effects in any producer, relay, consumer, or unrelated loaded source.
    // Preserve the existing file-role lowering and Legacy execution in that graph.
    if sources.len() > 16
        || sources
            .iter()
            .any(|source| ryupy_hir::has_eager_module_annotations(&source.parsed))
    {
        return None;
    }
    // The enclosing explicit closed-graph selection already excludes real star,
    // provider and forward routes. These leaves cannot issue star authority.
    let leaves = ryupy_hir::legacy_star::Leaves::default();
    let modules = sources
        .iter()
        .map(|source| {
            let info = ryupy_hir::ModuleInfo {
                name: source.name.clone(),
                package: source.package.clone(),
                file: source.file.clone(),
                resolve_file_at_runtime: true,
                ..Default::default()
            };
            let (native_script, annotation_role, flow_alias_role) =
                crate::ordinary_file_roles(sess, source, &leaves);
            if annotation_role || flow_alias_role {
                return None;
            }
            let (module, diagnostics) = ryupy_hir::lower::lower_with_file_role(
                None,
                #[cfg(feature = "native-forward")]
                None,
                &source.parsed,
                &info,
                &source.text,
                &[],
                &leaves,
                false,
                native_script,
                annotation_role,
                flow_alias_role,
            );
            (diagnostics.is_empty()
                && module.functions.len() <= 64
                && module
                    .functions
                    .iter()
                    .all(|(_, f)| f.body.stmts.len() <= 256 && f.body.exprs.len() <= 1024))
            .then_some(module)
        })
        .collect::<Option<Vec<_>>>()?;
    let graph = Graph::new(modules.iter().collect(), false)?;
    let mut solver = Solver::new();
    let mut demands = Vec::new();
    let body = &modules[entry].functions[modules[entry].main].body;
    solver.entry_block(&graph, entry, &body.root, Env::default(), &mut demands);
    let mut demands = demands.into_iter().map(Value::Owner);
    let first = demands.next()?;
    let Value::Owner(owner) = demands.fold(first, join) else {
        return None;
    };
    if owner.module == entry
        || solver.budget == 0
        || !ryupy_hir::validate_instance_aot_owned_closures(&sources[owner.module].parsed)
            .is_empty()
        || !graph_safe(&graph, owner.module, entry, &mut solver)
    {
        return None;
    }
    let witness = witness(&graph, &owner, &mut solver)?;
    Some(Proof {
        index: owner.module,
        source: &sources[owner.module],
        witness,
    })
}

/// Recompute actual same-source factory joins with the final Instance HIR's IDs.
/// Preview IDs are not accepted as final definitions.
pub(crate) fn verify_final(module: &Module, witness: &Witness) -> bool {
    if module.file != witness.file
        || module.info.name != witness.module_name
        || !module.info.instance_globals
        || !module.info.instance_capabilities.owned_closure_reflection
        || module.info.instance_capabilities.direct_globals
    {
        return false;
    }
    let Some(graph) = Graph::new(vec![module], true) else {
        return false;
    };
    let mut solver = Solver::new();
    witness.roots.iter().all(|(root, leaves)| {
        let mut matching = module
            .top_functions
            .iter()
            .copied()
            .filter(|id| site(module, *id).as_ref() == Some(root));
        let Some(function) = matching.next() else {
            return false;
        };
        if matching.next().is_some() || !graph.facts[0].exports.values().any(|id| *id == function) {
            return false;
        }
        let Value::Owner(actual) = solver.summary(
            &graph,
            FnKey {
                module: 0,
                function,
            },
        ) else {
            return false;
        };
        actual.module == 0
            && actual
                .leaves
                .into_iter()
                .map(|id| site(module, id))
                .collect::<Option<BTreeSet<_>>>()
                .as_ref()
                == Some(leaves)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Session;

    fn fixture(entry: &str, files: &[&str], extra: Option<&str>) -> bool {
        let root = crate::test_temp::Root::new("returned-owner-proof");
        let fixture = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_discovered_owner_flow");
        let script = root.join("entry.py");
        let mut text = std::fs::read_to_string(fixture.join(entry)).unwrap();
        if let Some(extra) = extra {
            text.push_str(extra);
        }
        std::fs::write(&script, text).unwrap();
        for name in files {
            std::fs::copy(fixture.join(name), root.join(name)).unwrap();
        }
        let mut sess = Session::default();
        let (sources, index) = crate::modules::load_program(&mut sess, &script, &[]).unwrap();
        let Some(proof) = discover(&sess, &sources, index) else {
            return false;
        };
        assert!(proof.matches(proof.index(), &sources[proof.index()]));
        let (decoy_index, decoy) = sources
            .iter()
            .enumerate()
            .find(|(other, _)| *other != proof.index())
            .unwrap();
        assert!(!proof.matches(decoy_index, decoy));
        let source = &sources[proof.index()];
        assert_eq!(source.name, "origin");
        let info = ryupy_hir::ModuleInfo {
            name: source.name.clone(),
            package: source.package.clone(),
            file: source.file.clone(),
            resolve_file_at_runtime: true,
            instance_globals: true,
            instance_capabilities: ryupy_base::InstanceCapabilities {
                owned_closure_reflection: true,
                ordinary_name_handlers: true,
                relative_from_import: true,
                aot_class_guards: true,
                ..Default::default()
            },
            ..Default::default()
        };
        let (mut actual, errors) = ryupy_hir::lower_module(&source.parsed, &info, &source.text);
        assert!(errors.is_empty(), "{errors:?}");
        assert!(
            verify_final(&actual, &proof.witness),
            "final source reproof failed: {:?}",
            proof.witness
        );
        println!("ACTUAL_RETURNED_OWNER_WITNESS {entry} {:?}", proof.witness);
        let file = actual.file;
        actual.file = decoy.parsed.file;
        assert!(!verify_final(&actual, &proof.witness));
        actual.file = file;
        let name = std::mem::replace(&mut actual.info.name, decoy.name.clone());
        assert!(!verify_final(&actual, &proof.witness));
        actual.info.name = name;
        assert!(verify_final(&actual, &proof.witness));
        let main = actual.main;
        let expr = actual.functions[main].body.exprs.iter().next().unwrap().0;
        let (site, slot) = actual.functions[main]
            .body
            .stmts
            .iter()
            .find_map(|(id, stmt)| match &stmt.kind {
                StmtKind::DecoratedDef {
                    target: AssignTarget::ModuleVar(slot),
                    decorators,
                    ..
                } if decorators.is_empty() => Some((id, *slot)),
                _ => None,
            })
            .unwrap();
        let StmtKind::DecoratedDef { decorators, .. } =
            &mut actual.functions[main].body.stmts[site].kind
        else {
            panic!("actual top publication")
        };
        decorators.push(expr);
        assert!(!verify_final(&actual, &proof.witness));
        let StmtKind::DecoratedDef { decorators, .. } =
            &mut actual.functions[main].body.stmts[site].kind
        else {
            panic!("actual top publication")
        };
        decorators.clear();
        assert!(verify_final(&actual, &proof.witness));
        let leaf = actual
            .functions
            .iter()
            .find(|(_, f)| f.kind == FunctionKind::Nested)
            .unwrap()
            .0;
        let old_range = actual.functions[leaf].range;
        actual.functions[leaf].range = ryupy_base::TextRange::default();
        assert!(!verify_final(&actual, &proof.witness));
        actual.functions[leaf].range = old_range;
        assert!(verify_final(&actual, &proof.witness));
        actual.functions[main].body.stmts.alloc(ryupy_hir::Stmt {
            kind: StmtKind::Assign {
                target: AssignTarget::ModuleVar(slot),
                value: expr,
            },
            range: ryupy_base::TextRange::default(),
            line: 0,
        });
        assert!(!verify_final(&actual, &proof.witness));
        println!("FINAL_MUTATIONS_REJECTED {entry}");
        true
    }
    #[test]
    fn eager_side_effect_is_missing_from_old_role_but_not_real_lowering() {
        let root = crate::test_temp::Root::new("returned-owner-annotation-role");
        let fixture = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/native_discovered_owner_flow");
        let entry = root.join("entry.py");
        std::fs::copy(fixture.join("annotation_hidden_consumer.py"), &entry).unwrap();
        for name in [
            "origin.py",
            "relay.py",
            "ledger.py",
            "typed.py",
            "annotation_hidden.py",
        ] {
            std::fs::copy(fixture.join(name), root.join(name)).unwrap();
        }
        let mut sess = Session::default();
        let (sources, index) = crate::modules::load_program(&mut sess, &entry, &[]).unwrap();
        let leaves = ryupy_hir::legacy_star::Leaves::default();
        let mut old_modules = Vec::new();
        for source in &sources {
            let info = ryupy_hir::ModuleInfo {
                name: source.name.clone(),
                package: source.package.clone(),
                file: source.file.clone(),
                resolve_file_at_runtime: true,
                ..Default::default()
            };
            let (old_hir, old_errors) =
                ryupy_hir::lower_module(&source.parsed, &info, &source.text);
            assert!(old_errors.is_empty(), "{old_errors:?}");
            if source.name == "annotation_hidden" {
                let (native_script, annotation_role, flow_alias_role) =
                    crate::ordinary_file_roles(&sess, source, &leaves);
                assert!(annotation_role && !native_script && !flow_alias_role);
                let (real_hir, errors) = ryupy_hir::lower::lower_with_file_role(
                    None,
                    #[cfg(feature = "native-forward")]
                    None,
                    &source.parsed,
                    &info,
                    &source.text,
                    &[],
                    &leaves,
                    false,
                    native_script,
                    annotation_role,
                    flow_alias_role,
                );
                assert!(errors.is_empty(), "{errors:?}");
                let calls = |module: &Module| {
                    let body = &module.functions[module.main].body;
                    body.exprs
                        .iter()
                        .filter_map(|(_, expr)| match expr.kind {
                            ExprKind::Call { callee, .. } => Some(callee),
                            _ => None,
                        })
                        .collect::<Vec<_>>()
                };
                assert!(calls(&old_hir).is_empty());
                let callee = calls(&real_hir);
                assert_eq!(callee.len(), 1);
                let body = &real_hir.functions[real_hir.main].body;
                assert!(matches!(body.exprs[callee[0]].kind, ExprKind::Func(id)
                    if real_hir.functions[id].name.as_str() == "tag"));
                println!("ANNOTATION_ACTUAL_CALL_PRESENT_ONLY_WITH_FILE_ROLE");
            }
            old_modules.push(old_hir);
        }
        // Counterfactual: the old unqualified preview really would have selected
        // the factory source, rather than failing due to an unrelated diagnostic.
        let graph = Graph::new(old_modules.iter().collect(), false).unwrap();
        let mut solver = Solver::new();
        let mut demands = Vec::new();
        let body = &old_modules[index].functions[old_modules[index].main].body;
        solver.entry_block(&graph, index, &body.root, Env::default(), &mut demands);
        let mut demands = demands.into_iter().map(Value::Owner);
        let first = demands.next().unwrap();
        let Value::Owner(owner) = demands.fold(first, join) else {
            panic!("missing old counterfactual owner");
        };
        assert_ne!(owner.module, index);
        assert_eq!(sources[owner.module].name, "origin");
        assert!(
            ryupy_hir::validate_instance_aot_owned_closures(&sources[owner.module].parsed)
                .is_empty()
        );
        assert!(graph_safe(&graph, owner.module, index, &mut solver));
        assert!(witness(&graph, &owner, &mut solver).is_some());
        assert!(discover(&sess, &sources, index).is_none());
        println!("OLD_ROLE_WOULD_SELECT_REAL_EAGER_GRAPH_NOW_UNSELECTED");
    }
    #[test]
    fn actual_factory_returns_and_aliases_are_bounded() {
        let common = ["origin.py", "relay.py", "ledger.py", "typed.py"];
        assert!(fixture("success.py", &common, None));
        assert!(fixture("retry.py", &common, None));
        assert!(!fixture("closure_only.py", &common, None));
        assert!(!fixture(
            "annotation_consumer.py",
            &[
                "origin.py",
                "relay.py",
                "ledger.py",
                "typed.py",
                "annotation_side.py"
            ],
            None
        ));
        assert!(!fixture(
            "opaque_case.py",
            &["origin.py", "relay.py", "ledger.py", "opaque.py"],
            None
        ));
        assert!(!fixture(
            "ambiguous.py",
            &["origin.py", "relay.py", "ledger.py", "typed.py", "other.py"],
            None
        ));
        for suffix in [
            "\nmapping['open_ticket']=first\n",
            "\nprint(mapping)\n",
            "\norigin.open_ticket=first\n",
            "\nprint(origin)\n",
            "\nfrom relay import acquire as acquire\n",
        ] {
            assert!(!fixture("success.py", &common, Some(suffix)), "{suffix}");
        }
    }
}
