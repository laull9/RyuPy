//! 从实际 HIR 对象来源反向传播实例字典需求；只影响已证选中的普通类构造，不改变属性访问。
//! 名称重绑/未知对象/闭包不提供来源；直接调用只使用 HIR FuncId 和真实位置参数。
use crate::{
    AssignTarget, Binding, Builtin, CallArg, ClassBase, ClassId, ClassItem, ClassItemKind,
    Decorator, ExprId, ExprKind, FuncId, Literal, LocalId, Module, ModuleVarId, ParamKind,
    SequenceItem, SequenceTarget, StmtKind,
};
use rustc_hash::{FxHashMap, FxHashSet};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
enum Node {
    Expr(FuncId, ExprId),
    Local(FuncId, LocalId),
    Module(ModuleVarId),
    Returned(FuncId),
    Own(ClassId),
}
use Node::{Expr, Local, Own, Returned};
type Edges = FxHashMap<Node, Vec<Node>>;
fn edge(g: &mut Edges, to: Node, from: Node) {
    g.entry(to).or_default().push(from);
}
fn binding(owner: FuncId, b: Binding) -> Option<Node> {
    match b {
        Binding::Local(id) => Some(Local(owner, id)),
        Binding::ModuleVar(id) => Some(Node::Module(id)),
        _ => None,
    }
}
fn target(owner: FuncId, t: &AssignTarget) -> Option<Node> {
    match t {
        AssignTarget::Local(id) => Some(Local(owner, *id)),
        AssignTarget::ModuleVar(id) => Some(Node::Module(*id)),
        _ => None,
    }
}
fn sequence_bindings(owner: FuncId, items: &[SequenceItem], out: &mut Vec<Node>) {
    for item in items {
        let target = match item {
            SequenceItem::One(t) | SequenceItem::Rest(t) => t,
        };
        match target {
            SequenceTarget::Sequence(v) => sequence_bindings(owner, v, out),
            SequenceTarget::Binding(b) => out.extend(binding(owner, *b)),
            _ => {}
        }
    }
}
fn attr(e: &ExprKind) -> Option<ExprId> {
    match e {
        ExprKind::Attribute { base, name } if name.as_str() == "__dict__" => Some(*base),
        _ => None,
    }
}
fn named_dict_literal(module: &Module, f: FuncId, arg: &CallArg) -> bool {
    matches!(&module.functions[f].body.exprs[arg.expr()].kind,ExprKind::Literal(Literal::Str(s)) if s.as_ref()=="__dict__")
}
fn demand(module: &Module, f: FuncId, e: &ExprKind) -> Option<ExprId> {
    if let Some(a) = attr(e) {
        return Some(a);
    }
    if let ExprKind::Call { callee, args } = e {
        match (
            &module.functions[f].body.exprs[*callee].kind,
            args.as_slice(),
        ) {
            (ExprKind::Builtin(Builtin::Dynamic("vars")), [CallArg::Positional(a)]) => Some(*a),
            (
                ExprKind::Builtin(Builtin::Dynamic("getattr" | "setattr" | "delattr")),
                [CallArg::Positional(a), key, ..],
            ) if named_dict_literal(module, f, key) => Some(*a),
            _ => None,
        }
    } else {
        None
    }
}
fn supported_items(module: &Module, items: &[ClassItem]) -> bool {
    items.iter().all(|item| match &item.kind {
        ClassItemKind::Attr { name, .. } | ClassItemKind::Annotation { name, .. } => {
            !blocked_member(name.as_str())
        }
        ClassItemKind::Method {
            binding,
            func,
            decorators,
        } => {
            !blocked_member(
                binding
                    .as_ref()
                    .map_or(module.functions[*func].name.as_str(), |n| n.as_str()),
            ) && decorators.iter().all(|d| {
                matches!(
                    d,
                    Decorator::Property | Decorator::ClassMethod | Decorator::StaticMethod
                )
            })
        }
        ClassItemKind::Expr(_) => true,
        _ => false,
    })
}
fn blocked_member(name: &str) -> bool {
    matches!(
        name,
        "__slots__"
            | "__dict__"
            | "__class__"
            | "__classcell__"
            | "__getattribute__"
            | "__getattr__"
            | "__setattr__"
            | "__delattr__"
            | "__new__"
            | "__init_subclass__"
            | "__weakref__"
    )
}
fn eligible(module: &Module, mut id: ClassId) -> bool {
    let mut seen = FxHashSet::default();
    loop {
        if !seen.insert(id) {
            return false;
        }
        let c = &module.classes[id];
        if !module.top_classes.contains(&id)
            || c.lexical.is_some()
            || c.has_class_cell
            || c.is_exception
            || c.is_dataclass
            || c.runtime_dataclass
            || c.enum_members.is_some()
            || c.ordinary_mi_bases.is_some()
            || c.deferred_runtime_base
            || c.dataclass_template.is_some()
            || c.decorated_binding.is_some()
            || !c.decorators.is_empty()
            || !supported_items(module, &c.body)
        {
            return false;
        }
        #[cfg(feature = "native-type-factory")]
        if c.owned_type {
            return false;
        }
        match c.base {
            None => return true,
            Some(ClassBase::User(parent)) => id = parent,
            _ => return false,
        }
    }
}
pub(crate) fn select(module: &mut Module) {
    // 不改变已有显式实例/外来构造/profile ABI；普通Legacy源码实际类身份才参与。
    if module.info.instance_globals
        || module.info.foreign_class_construction
        || module.info.stock_thin_functions
    {
        return;
    }
    let mut roots = Vec::new();
    // 实际源操作：不因源文本出现字面量、类名、字符串或报告而改变布局。
    for (f, fun) in module.functions.iter() {
        for (_, e) in fun.body.exprs.iter() {
            if let Some(base) = demand(module, f, &e.kind) {
                roots.push(Expr(f, base));
            }
        }
        for (_, s) in fun.body.stmts.iter() {
            if let StmtKind::Assign {
                target: AssignTarget::Attribute { base, name },
                ..
            } = &s.kind
                && name.as_str() == "__dict__"
            {
                roots.push(Expr(f, *base));
            }
        }
    }
    if roots.is_empty() {
        return;
    }
    let mut graph = Edges::default();
    let mut assigned: FxHashMap<Node, Vec<Option<Node>>> = FxHashMap::default();
    let mut note = |n: Option<Node>, v: Option<Node>| {
        if let Some(n) = n {
            assigned.entry(n).or_default().push(v);
        }
    };
    for (f, fun) in module.functions.iter() {
        let b = &fun.body;
        for (id, e) in b.exprs.iter() {
            let dest = Expr(f, id);
            match &e.kind {
                ExprKind::Local(l) => edge(&mut graph, dest, Local(f, *l)),
                ExprKind::ModuleVar(m) => edge(&mut graph, dest, Node::Module(*m)),
                ExprKind::NamedLocal { target, value } => {
                    note(Some(Local(f, *target)), Some(Expr(f, *value)))
                }
                ExprKind::NamedModule { slot, value } => {
                    note(Some(Node::Module(*slot)), Some(Expr(f, *value)))
                }
                ExprKind::Call { callee, args } => match b.exprs[*callee].kind {
                    ExprKind::Class(cls) => edge(&mut graph, dest, Own(cls)),
                    ExprKind::Func(called) if module.top_functions.contains(&called) => {
                        let def = &module.functions[called];
                        if def.params.len() == args.len()
                            && def.params.iter().all(|p| {
                                matches!(
                                    p.kind,
                                    ParamKind::PositionalOnly | ParamKind::PositionalOrKeyword
                                )
                            })
                            && args.iter().all(|a| matches!(a, CallArg::Positional(_)))
                        {
                            for (p, arg) in def.params.iter().zip(args) {
                                edge(&mut graph, Local(called, p.local), Expr(f, arg.expr()));
                            }
                            edge(&mut graph, dest, Returned(called));
                        }
                    }
                    _ => {}
                },
                _ => {}
            }
        }
        for (_, handler) in b.handlers.iter() {
            if let Some(name) = handler.name {
                note(binding(f, name), None);
            }
        }
        for (_, s) in b.stmts.iter() {
            match &s.kind {
                StmtKind::Assign {
                    target: AssignTarget::Sequence(items),
                    ..
                } => {
                    let mut nodes = Vec::new();
                    sequence_bindings(f, items, &mut nodes);
                    for n in nodes {
                        note(Some(n), None);
                    }
                }
                StmtKind::Assign { target: t, value } => note(target(f, t), Some(Expr(f, *value))),
                StmtKind::NestedDef { target: t, .. }
                | StmtKind::DecoratedDef { target: t, .. } => note(target(f, t), None),
                StmtKind::Import { bind, .. }
                | StmtKind::ForEach { var: bind, .. }
                | StmtKind::ForRange { var: bind, .. } => note(binding(f, *bind), None),
                StmtKind::ImportFrom { names, .. } => {
                    for (_, bind) in names {
                        note(binding(f, *bind), None);
                    }
                }
                StmtKind::Return(Some(v)) => edge(&mut graph, Returned(f), Expr(f, *v)),
                StmtKind::Delete(targets) => {
                    for t in targets {
                        match b.exprs[*t].kind {
                            ExprKind::Local(l) => note(Some(Local(f, l)), None),
                            ExprKind::ModuleVar(m) => note(Some(Node::Module(m)), None),
                            _ => {}
                        }
                    }
                }
                _ => {}
            }
        }
    }
    // 方法 receiver 的真实词法类；仅普通实例方法/属性，不借staticmethod/classmethod或 __new__。
    for (c, cls) in module.classes.iter() {
        for item in &cls.body {
            if let ClassItemKind::Method {
                func,
                binding,
                decorators,
            } = &item.kind
                && binding
                    .as_ref()
                    .map_or(module.functions[*func].name.as_str(), |n| n.as_str())
                    != "__new__"
                && decorators.iter().all(|d| matches!(d, Decorator::Property))
                && let Some(p) = module.functions[*func].params.first()
            {
                edge(&mut graph, Local(*func, p.local), Own(c));
            }
        }
    }
    for (n, origins) in assigned {
        // 已重绑变量/参数不再沿旧直接调用来源证明；未知 RHS 没有 Own 终点。
        if origins.len() == 1
            && let Some(source) = origins[0]
        {
            graph.insert(n, vec![source]);
        } else {
            graph.remove(&n);
        }
    }
    let mut seen = FxHashSet::default();
    let mut selected = Vec::new();
    while let Some(n) = roots.pop() {
        if !seen.insert(n) {
            continue;
        }
        if let Own(c) = n {
            if eligible(module, c) {
                selected.push(c);
            }
        } else if let Some(sources) = graph.get(&n) {
            roots.extend(sources.iter().copied());
        }
    }
    for c in selected {
        module.classes[c].materialize_instance_dictionary = true;
    }
}

#[cfg(test)]
mod tests {
    fn classes(src: &str) -> Vec<String> {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("dict.py", src);
        let (p, d) = ryupy_syntax::parse(file, src);
        assert!(d.is_empty());
        let (m, d) = crate::lower_module(&p, &crate::ModuleInfo::default(), src);
        assert!(d.is_empty(), "{d:?}");
        m.classes
            .iter()
            .filter(|(_, c)| c.materialize_instance_dictionary)
            .map(|(_, c)| c.name.as_str().into())
            .collect()
    }
    #[test]
    fn reflects_actual_constructed_or_method_owned_class_not_names() {
        let prefix = "class A:\n pass\nclass B:\n pass\n";
        for (tail, expected) in [
            ("x=A()\ny=B()\nprint(x.__dict__)\n", vec!["A"]),
            (
                "x=A()\ny=B()\ndef inspect(obj): return obj.__dict__\nprint(inspect(y))\n",
                vec!["B"],
            ),
            (
                "def create(): return A()\nx=create()\nprint(vars(x))\n",
                vec!["A"],
            ),
            ("print(A.__dict__)\n", vec![]),
            ("x=A()\nx=42\nprint(x.__dict__)\n", vec![]),
            ("x=A()\ny=B()\nprint(getattr(y,'__dict__'))\n", vec!["B"]),
        ] {
            assert_eq!(classes(&format!("{prefix}{tail}")), expected, "{tail}");
        }
        assert_eq!(
            classes("class A:\n def inspect(self): return self.__dict__\nclass B:\n pass\n"),
            ["A"]
        );
        assert!(classes("class S:\n __slots__=()\nx=S()\nprint(x.__dict__)\n").is_empty());
        assert!(
            classes("class A:\n def __getattr__(self,k): return 1\nx=A()\nprint(x.__dict__)\n")
                .is_empty()
        );
    }
}
