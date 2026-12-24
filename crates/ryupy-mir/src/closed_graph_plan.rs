//! 显式闭图试点：所选原生registrar与实际硬源图；不授权运行期动态导入或省略SDK资产。
use crate::{ClosedNativeRoots, LinkedProgram, ModuleExecutionKind, ModuleLocation};
use std::collections::BTreeSet;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ClosedGraphTarget {
    Source(u32),
    Math,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClosedGraphEdge {
    pub binding: String,
    pub target: ClosedGraphTarget,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClosedGraphNode {
    pub name: String,
    pub file: String,
    pub logical: String,
    pub source_sha256: String,
    pub functions: BTreeSet<String>,
    pub imports: Vec<ClosedGraphEdge>,
}

pub fn closed_graph_builtin(name: &str) -> bool {
    // 运行时Core字典已实际注册；仅本试点无自定义值/回调的闭图域使用。
    matches!(name, "min" | "max")
}

fn fail(message: &str) -> String {
    format!("静态原生注册根：{message}")
}

/// 纯结构：每个绑定唯一、全部硬源由真实入口可达且无初始化环。
/// 真实owner、字节和MIR行为仍由driver和链接/发射边界核验。
pub fn validate_closed_graph_structure(
    roots: ClosedNativeRoots,
    nodes: &[ClosedGraphNode],
) -> Result<(), String> {
    let good_name = |s: &str| {
        !s.is_empty()
            && s.bytes().enumerate().all(|(i, b)| {
                if i == 0 {
                    b.is_ascii_alphabetic() || b == b'_'
                } else {
                    b.is_ascii_alphanumeric() || b == b'_'
                }
            })
    };
    let valid = (2..=256).contains(&nodes.len())
        && nodes[0].name == "__main__"
        && nodes.iter().map(|n| &n.name).collect::<BTreeSet<_>>().len() == nodes.len();
    if !valid {
        return Err(fail("多硬源图身份、入口或容量不符"));
    }
    let mut math = false;
    for (i, node) in nodes.iter().enumerate() {
        if !good_name(&node.name)
            || node.file.is_empty()
            || node.logical
                != if i == 0 {
                    format!("entry/{}", node.file)
                } else {
                    format!("modules/{}.py", node.name)
                }
            || node.source_sha256.len() != 64
            || !node
                .source_sha256
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
            || node
                .functions
                .iter()
                .any(|name| !good_name(name) || name.starts_with("__"))
        {
            return Err(fail("多硬源图声明身份或源摘要不符"));
        }
        let mut names = BTreeSet::new();
        for e in &node.imports {
            if !names.insert(&e.binding) || node.functions.contains(&e.binding) {
                return Err(fail("多硬源图导入绑定重复或覆盖函数"));
            }
            match e.target {
                ClosedGraphTarget::Math => {
                    math = true;
                    if e.binding != "math" || nodes.iter().any(|n| n.name == "math") {
                        return Err(fail("多硬源图math身份不符"));
                    }
                }
                ClosedGraphTarget::Source(t) => {
                    let j = t as usize;
                    if j == 0
                        || j == i
                        || nodes.get(j).is_none_or(|target| target.name != e.binding)
                    {
                        return Err(fail("多硬源图源码目标owner不符"));
                    }
                }
            }
        }
    }
    if math != (roots == ClosedNativeRoots::CoreMath) {
        return Err(fail("多硬源图native registrar闭包不符"));
    }
    fn visit(i: usize, nodes: &[ClosedGraphNode], state: &mut [u8]) -> Result<(), String> {
        match state[i] {
            1 => return Err(fail("多硬源图初始化环未证")),
            2 => return Ok(()),
            _ => {}
        }
        state[i] = 1;
        for e in &nodes[i].imports {
            if let ClosedGraphTarget::Source(t) = e.target {
                visit(t as usize, nodes, state)?;
            }
        }
        state[i] = 2;
        Ok(())
    }
    let mut state = vec![0; nodes.len()];
    visit(0, nodes, &mut state)?;
    if state.iter().any(|s| *s != 2) {
        return Err(fail("多硬源图含不可达或未选来源"));
    }
    Ok(())
}

pub(crate) fn validate_linked_graph_structure(
    roots: ClosedNativeRoots,
    nodes: &[ClosedGraphNode],
    program: &LinkedProgram,
) -> Result<(), String> {
    validate_closed_graph_structure(roots, nodes)?;
    if program.entry.into_raw().into_u32() != 0
        || program.modules.len() != nodes.len()
        || program.source_fn_ranges.len() != nodes.len()
        || !program.warm_source_pairs.is_empty()
        || !program.hard_named_sources.is_empty()
        || program.ordered_parent_read.is_some()
        || program.external_provider.is_some()
        || program.optional_sources.is_some()
        || !program.candidate_modules.is_empty()
        || program.native_locales.is_some()
        || program.distribution_metadata.is_some()
        || program.metadata_unavailable.is_some()
        || program.trace_product.is_some()
        || !program.classes.is_empty()
        || program.native_modules.interfaces.is_some()
        || program.native_modules.inspect
    {
        return Err(fail("实际链接图不符合多硬源原生合同"));
    }
    crate::source_provenance::require_linked(program).map_err(|e| fail(&e.join("; ")))?;
    let mut next = 0usize;
    for (i, ((id, m), node)) in program.modules.iter().zip(nodes).enumerate() {
        let range = &program.source_fn_ranges[i];
        if id.into_raw().into_u32() as usize != i
            || m.name != node.name
            || m.file != node.file
            || !m.package.is_empty()
            || m.is_package
            || m.execution != ModuleExecutionKind::LegacySingleton
            || m.location != ModuleLocation::LegacyDiagnostic
            || range.start != next
            || !range.contains(&(m.init.into_raw().into_u32() as usize))
        {
            return Err(fail("多硬源链接owner、注册位置或函数分区不符"));
        }
        let owner = crate::source_provenance::for_function(&program.globals, m.init);
        if owner.is_none() {
            return Err(fail("多硬源实际入口来源缺失"));
        }
        for (fid, _) in program
            .functions
            .iter()
            .filter(|(id, _)| range.contains(&(id.into_raw().into_u32() as usize)))
        {
            if crate::source_provenance::for_function(&program.globals, fid)
                .is_some_and(|origin| Some(origin) != owner)
            {
                return Err(fail("多硬源函数实际所属与链接分区不符"));
            }
        }
        next = range.end;
    }
    if next != program.functions.len() {
        return Err(fail("多硬源函数分区未完整覆盖"));
    }
    Ok(())
}

use crate::{
    Callee, ClosedNativeRegistrationPlan, Constant, FnId, Function, GlobalId, GlobalStorage,
    LocalId, Operand, RuntimeFn, Rvalue, Statement, Terminator,
};
use std::collections::{HashMap, HashSet};

#[derive(Debug, Clone, PartialEq, Eq)]
enum Callable {
    Source(FnId),
    Builtin(String),
    Math(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Fresh {
    Module(ClosedGraphTarget),
    Function(FnId),
}
#[derive(Debug, Clone, PartialEq, Eq)]
enum Identity {
    Fresh(Fresh),
    Module(ClosedGraphTarget),
    Callable(Callable),
    Flag(ClosedGraphTarget),
    Capture(ClosedGraphTarget, String, Callable),
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Flow {
    Unseen,
    Plain,
    Exact(Identity),
    Conflict,
}
impl Flow {
    fn join(&mut self, next: Self) -> bool {
        let joined = if *self == Self::Unseen {
            next
        } else if next == Self::Unseen || *self == next {
            self.clone()
        } else {
            Self::Conflict
        };
        if joined == *self {
            false
        } else {
            *self = joined;
            true
        }
    }
    fn is_plain(&self) -> bool {
        matches!(self, Self::Plain)
    }
}

#[derive(Debug)]
struct Binding {
    owner: usize,
    name: String,
    identity: Identity,
}
impl Binding {
    fn fresh(&self) -> Option<Fresh> {
        match &self.identity {
            Identity::Module(m) => Some(Fresh::Module(*m)),
            Identity::Callable(Callable::Source(id)) => Some(Fresh::Function(*id)),
            _ => None,
        }
    }
}
struct ConsumeContext<'a> {
    plan: &'a ClosedNativeRegistrationPlan,
    owner: usize,
    fid: FnId,
    locals: &'a [Flow],
    imports: &'a mut BTreeSet<(usize, String)>,
    definitions: &'a mut HashSet<FnId>,
}
struct ActualGraph<'a> {
    nodes: &'a [ClosedGraphNode],
    program: &'a LinkedProgram,
    bindings: HashMap<GlobalId, Binding>,
    functions: HashMap<(usize, String), FnId>,
    declared: HashMap<FnId, usize>,
}
impl<'a> ActualGraph<'a> {
    fn new(nodes: &'a [ClosedGraphNode], program: &'a LinkedProgram) -> Result<Self, String> {
        let mut graph = Self {
            nodes,
            program,
            bindings: HashMap::new(),
            functions: HashMap::new(),
            declared: HashMap::new(),
        };
        for (owner, ((_, m), node)) in program.modules.iter().zip(nodes).enumerate() {
            for e in &node.imports {
                let mut exports = m.exports.iter().filter(|x| x.name == e.binding);
                let global = exports
                    .next()
                    .ok_or_else(|| fail("实际导入绑定无链接export"))?
                    .value;
                if exports.next().is_some() {
                    return Err(fail("实际导入绑定export不唯一"));
                }
                graph.insert(global, owner, e.binding.clone(), Identity::Module(e.target))?;
            }
            for name in &node.functions {
                let mut exports = m.exports.iter().filter(|x| x.name == *name);
                let slot = exports
                    .next()
                    .ok_or_else(|| fail("实际源码函数无链接export"))?
                    .value;
                if exports.next().is_some() {
                    return Err(fail("实际源码函数export不唯一"));
                }
                let (fid, func) = {
                    let mut matches = program.functions.iter().filter(|(id, f)| {
                        graph.owner(*id) == Some(owner)
                            && f.function_global == Some(slot)
                            && f.definition
                                .as_ref()
                                .is_some_and(|d| d.lexical_qualname == *name)
                    });
                    let pair = matches
                        .next()
                        .ok_or_else(|| fail("实际源码函数export与声明owner不符"))?;
                    if matches.next().is_some() {
                        return Err(fail("实际源码函数export对应多目标"));
                    }
                    pair
                };
                if graph.declared.insert(fid, owner).is_some() {
                    return Err(fail("多硬源实际声明函数重复"));
                }
                graph.functions.insert((owner, name.clone()), fid);
                graph.insert(
                    slot,
                    owner,
                    name.clone(),
                    Identity::Callable(Callable::Source(fid)),
                )?;
                if let Some(alias) = func.dynamic_origin.as_ref().and_then(|d| d.source_global)
                    && alias != slot
                {
                    graph.insert(
                        alias,
                        owner,
                        name.clone(),
                        Identity::Callable(Callable::Source(fid)),
                    )?;
                }
            }
        }
        Ok(graph)
    }
    fn insert(
        &mut self,
        slot: GlobalId,
        owner: usize,
        name: String,
        identity: Identity,
    ) -> Result<(), String> {
        if !matches!(
            self.program.globals[slot].storage,
            GlobalStorage::LegacyStatic
        ) || self
            .bindings
            .insert(
                slot,
                Binding {
                    owner,
                    name,
                    identity,
                },
            )
            .is_some()
        {
            return Err(fail("多硬源实际导入/函数槽身份冲突"));
        }
        Ok(())
    }
    fn owner(&self, fid: FnId) -> Option<usize> {
        let i = fid.into_raw().into_u32() as usize;
        self.program
            .source_fn_ranges
            .iter()
            .position(|r| r.contains(&i))
    }
    fn import(&self, owner: usize, name: &str) -> Option<ClosedGraphTarget> {
        self.nodes[owner]
            .imports
            .iter()
            .find(|x| x.binding == name)
            .map(|x| x.target)
    }
    fn member(&self, target: ClosedGraphTarget, name: &str) -> Option<Callable> {
        match target {
            ClosedGraphTarget::Source(n) => self
                .functions
                .get(&(n as usize, name.to_owned()))
                .map(|id| Callable::Source(*id)),
            ClosedGraphTarget::Math => {
                crate::closed_math_function(name).then(|| Callable::Math(name.to_owned()))
            }
        }
    }
    fn is_init(&self, owner: usize, fid: FnId) -> bool {
        self.program
            .modules
            .iter()
            .nth(owner)
            .is_some_and(|(_, m)| m.init == fid)
    }
    fn value(&self, locals: &[Flow], operand: &Operand) -> Flow {
        match operand {
            Operand::Local(id) => locals[id.into_raw().into_u32() as usize].clone(),
            Operand::Global(id) => self
                .bindings
                .get(id)
                .map_or(Flow::Plain, |binding| Flow::Exact(binding.identity.clone())),
            Operand::Const(_) => Flow::Plain,
            Operand::Array(args) => {
                let vals = args
                    .iter()
                    .map(|a| self.value(locals, a))
                    .collect::<Vec<_>>();
                if vals
                    .iter()
                    .any(|v| matches!(v, Flow::Exact(_) | Flow::Conflict))
                {
                    Flow::Conflict
                } else if vals.contains(&Flow::Unseen) {
                    Flow::Unseen
                } else {
                    Flow::Plain
                }
            }
        }
    }
    fn plain(&self, locals: &[Flow], args: &[Operand]) -> bool {
        args.iter().all(|a| self.value(locals, a).is_plain())
    }
    fn flow_runtime(&self, owner: usize, locals: &[Flow], op: RuntimeFn, args: &[Operand]) -> Flow {
        use RuntimeFn::*;
        let value = |n: usize| {
            args.get(n)
                .map_or(Flow::Conflict, |a| self.value(locals, a))
        };
        let string = |n: usize| match args.get(n) {
            Some(Operand::Const(Constant::Str(s))) => Some(s.as_str()),
            _ => None,
        };
        match op {
            ImportModule => string(0)
                .and_then(|name| self.import(owner, name))
                .map_or(Flow::Conflict, |target| {
                    Flow::Exact(Identity::Fresh(Fresh::Module(target)))
                }),
            LoadName | LoadChecked => value(0),
            IsModule => match value(0) {
                Flow::Exact(Identity::Module(m)) => Flow::Exact(Identity::Flag(m)),
                Flow::Unseen => Flow::Unseen,
                _ => Flow::Conflict,
            },
            CaptureModuleTarget => match value(0) {
                Flow::Exact(Identity::Module(m)) => string(1)
                    .and_then(|name| self.member(m, name).map(|c| (name, c)))
                    .map_or(Flow::Conflict, |(name, c)| {
                        Flow::Exact(Identity::Capture(m, name.to_owned(), c))
                    }),
                Flow::Unseen => Flow::Unseen,
                _ => Flow::Conflict,
            },
            DynGetAttr | PrepareMethod => match value(0) {
                Flow::Exact(Identity::Module(m)) => {
                    if let Some(name) = string(1) {
                        if m == ClosedGraphTarget::Math
                            && crate::closed_math_constant(name)
                            && op == DynGetAttr
                        {
                            return Flow::Plain;
                        }
                        self.member(m, name)
                            .map_or(Flow::Conflict, |c| Flow::Exact(Identity::Callable(c)))
                    } else {
                        Flow::Conflict
                    }
                }
                Flow::Unseen => Flow::Unseen,
                _ => Flow::Conflict,
            },
            BuiltinFunction | LoadDefaultBuiltin | TypeObject => string(0)
                .filter(|name| crate::closed_numeric_builtin(name) || closed_graph_builtin(name))
                .map_or(Flow::Conflict, |name| {
                    Flow::Exact(Identity::Callable(Callable::Builtin(name.to_owned())))
                }),
            _ => Flow::Plain,
        }
    }
    fn flow(&self, owner: usize, locals: &[Flow], r: &Rvalue) -> Flow {
        match r {
            Rvalue::Use(a) => self.value(locals, a),
            Rvalue::Call {
                callee: Callee::Runtime(op),
                args,
            } => self.flow_runtime(owner, locals, *op, args),
            Rvalue::CallWithArgs { callee, prefix, .. } => {
                self.flow_runtime(owner, locals, *callee, prefix)
            }
            Rvalue::MakeFunction { func, .. } => {
                Flow::Exact(Identity::Fresh(Fresh::Function(*func)))
            }
            _ => Flow::Plain,
        }
    }

    /// 发布证据只在同一实际基本块、真实语句顺序内传播；稳定全局槽绝不签发新对象。
    fn fresh_assignment(
        &self,
        owner: usize,
        value: &Rvalue,
        live: &HashMap<LocalId, Fresh>,
    ) -> Option<Fresh> {
        match value {
            Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::ImportModule),
                args,
            } => match args.as_slice() {
                [Operand::Const(Constant::Str(name))] => {
                    self.import(owner, name).map(Fresh::Module)
                }
                _ => None,
            },
            Rvalue::MakeFunction { func, .. } => Some(Fresh::Function(*func)),
            Rvalue::Use(Operand::Local(id)) => live.get(id).copied(),
            _ => None,
        }
    }

    fn local_flow(&self, owner: usize, fid: FnId, f: &Function) -> Vec<Flow> {
        let mut locals = vec![Flow::Unseen; f.body.locals.len()];
        for p in &f.params {
            locals[p.into_raw().into_u32() as usize] = Flow::Plain;
        }
        if self.declared.contains_key(&fid)
            && let Some(origin) = &f.dynamic_origin
        {
            locals[origin.owner.into_raw().into_u32() as usize] =
                Flow::Exact(Identity::Callable(Callable::Source(fid)));
        }
        // 仅追踪可能持有模块/可调用目标的身份。每个槽至多从未见到精确或普通，再到冲突。
        // 不选择控制流分支或删除未调用函数；冲突在消费点拒绝。
        loop {
            let mut changed = false;
            for (_, block) in f.body.blocks.iter() {
                for stmt in &block.stmts {
                    if let Statement::Assign { dest, value } = stmt {
                        let next = self.flow(owner, &locals, value);
                        changed |= locals[dest.into_raw().into_u32() as usize].join(next);
                    }
                }
            }
            if !changed {
                return locals;
            }
        }
    }
    fn consume_runtime(
        &self,
        context: &mut ConsumeContext<'_>,
        op: RuntimeFn,
        args: &[Operand],
        tail: &[Operand],
    ) -> Result<(), String> {
        use RuntimeFn::*;
        let (plan, owner, fid, locals) = (context.plan, context.owner, context.fid, context.locals);
        let value = |n: usize| {
            args.get(n)
                .map_or(Flow::Conflict, |a| self.value(locals, a))
        };
        let string = |n: usize| match args.get(n) {
            Some(Operand::Const(Constant::Str(s))) => Some(s.as_str()),
            _ => None,
        };
        let precise_receiver = |n: usize| match value(n) {
            Flow::Exact(Identity::Module(m)) => Some(m),
            _ => None,
        };
        let callable = |n: usize| matches!(value(n), Flow::Exact(Identity::Callable(_)));
        let fresh_function = |n: usize| matches!(value(n),Flow::Exact(Identity::Fresh(Fresh::Function(id))) if self.declared.get(&id)==Some(&owner));
        let plain_after = |n: usize| self.plain(locals, args.get(n..).unwrap_or_default());
        let allowed = match op {
            ImportModule => {
                let name = string(0);
                args.len() == 1
                    && self.is_init(owner, fid)
                    && name.is_some_and(|n| {
                        self.import(owner, n).is_some()
                            && context.imports.insert((owner, n.to_owned()))
                    })
            }
            DynBuiltin | LoadDefaultBuiltin | BuiltinFunction | TypeObject => {
                string(0)
                    .is_some_and(|n| crate::closed_numeric_builtin(n) || closed_graph_builtin(n))
                    && plain_after(1)
            }
            LoadName | LoadChecked => {
                // 实际源导入/公开函数及内部直调origin槽，须保持相同绑定名；未知/普通值继续旧机械ABI。
                let exact = matches!(value(0), Flow::Exact(_));
                args.len() == 2
                    && !matches!(value(0), Flow::Conflict)
                    && (!exact
                        || !matches!(args.first(), Some(Operand::Global(_)))
                        || matches!(args.first(),Some(Operand::Global(g)) if self.bindings.get(g).is_some_and(|b| string(1)==Some(b.name.as_str()))))
            }
            IsModule => args.len() == 1 && precise_receiver(0).is_some(),
            CaptureModuleTarget | PrepareMethod | DynGetAttr | CallMethod => {
                precise_receiver(0).is_some_and(|m| {
                    string(1).is_some_and(|name| {
                        self.member(m, name).is_some()
                            || (m == ClosedGraphTarget::Math
                                && op == DynGetAttr
                                && crate::closed_math_constant(name))
                    })
                }) && plain_after(2)
            }
            CallCapturedMethod => {
                matches!((value(0),value(1),string(2)),
                    (Flow::Exact(Identity::Flag(a)),Flow::Exact(Identity::Capture(b,name,_)),Some(n)) if a==b && name==n)
                    && plain_after(3)
            }
            CallValue => callable(0) && plain_after(1),
            // 通用伴生体具有独立冷调用协议，首切未知；不把任意runtime方法当普通函数。
            CallValueGeneric => false,
            FunctionModule | FunctionDefaults | FunctionMetadata => {
                self.is_init(owner, fid) && fresh_function(0) && plain_after(1)
            }
            FunctionDefaultsUnobserved => {
                matches!((value(0),value(1)),(Flow::Exact(Identity::Callable(Callable::Source(a))),Flow::Exact(Identity::Callable(Callable::Source(b)))) if a==b)
                    && plain_after(2)
            }
            TracePushWithOrigin => {
                args.len() == 3
                    && self.plain(locals, &args[..2])
                    && (value(2).is_plain()
                        || matches!(value(2),Flow::Exact(Identity::Callable(Callable::Source(a))) if a==fid))
            }
            _ => self.plain(locals, args) && plan.check_runtime(op, args, &mut 0usize).is_ok(),
        };
        if allowed && self.plain(locals, tail) {
            Ok(())
        } else {
            Err(fail(&format!(
                "多硬源未证运行时ABI/身份 {op:?}, owner={owner}"
            )))
        }
    }
    fn consume_value(&self, context: &mut ConsumeContext<'_>, r: &Rvalue) -> Result<(), String> {
        let (owner, fid, locals) = (context.owner, context.fid, context.locals);
        let value = |x: &Operand| self.value(locals, x);
        let plain = |x: &Operand| value(x).is_plain();
        let allowed = match r {
            Rvalue::Call {
                callee: Callee::Runtime(op),
                args,
            } => return self.consume_runtime(context, *op, args, &[]),
            Rvalue::CallWithArgs {
                callee,
                prefix,
                args,
            } => {
                return self.consume_runtime(context, *callee, prefix, args);
            }
            Rvalue::Call {
                callee: Callee::Fn(target),
                args,
            } => {
                let target_owner = self.owner(*target);
                let valid_target = target_owner.is_some_and(|other| {
                    !self.is_init(other, *target)
                        && (other == owner
                            || (self.declared.get(target) == Some(&other)
                                && self.nodes[owner]
                                    .imports
                                    .iter()
                                    .any(|e| e.target == ClosedGraphTarget::Source(other as u32))))
                });
                let target_fn = &self.program.functions[*target];
                let origin = target_fn
                    .dynamic_origin
                    .as_ref()
                    .and_then(|origin| target_fn.params.iter().position(|p| *p == origin.owner));
                valid_target && (target_fn.dynamic_origin.is_none() || origin.is_some())
                    && args.iter().enumerate().all(|(i,a)| if Some(i)==origin {
                        matches!(value(a),Flow::Exact(Identity::Callable(Callable::Source(id))) if id==*target)
                    } else {plain(a)})
                    && origin.is_none_or(|i|i<args.len())
            }
            Rvalue::DynCallValue { callee, args } => {
                matches!(value(callee), Flow::Exact(Identity::Callable(_)))
                    && self.plain(locals, args)
            }
            Rvalue::DynCallMethod {
                captured,
                obj,
                name,
                args,
            } => {
                self.plain(locals, args)
                    && if let Some(flag) = captured {
                        matches!((value(flag),value(obj)),(Flow::Exact(Identity::Flag(a)),Flow::Exact(Identity::Capture(b,member,_))) if a==b && member==*name)
                    } else {
                        matches!(value(obj),Flow::Exact(Identity::Module(m)) if self.member(m,name).is_some())
                    }
            }
            Rvalue::MakeFunction {
                instance_context: None,
                func,
                env,
                defaults,
            } => {
                self.is_init(owner, fid)
                    && self.declared.get(func) == Some(&owner)
                    && context.definitions.insert(*func)
                    && env.is_empty()
                    && self
                        .program
                        .functions
                        .iter()
                        .find(|(id, _)| id == func)
                        .is_some_and(|(_, f)| {
                            f.env.is_none()
                                && f.module_state.is_none()
                                && f.param_meta.len() == defaults.len()
                                && f.param_meta.iter().all(|p| !p.has_default)
                                && defaults
                                    .iter()
                                    .all(|x| matches!(x, Operand::Const(Constant::Null)))
                        })
            }
            Rvalue::Use(a) => !matches!(value(a), Flow::Conflict),
            Rvalue::Binary { lhs, rhs, .. }
            | Rvalue::DynBinary { lhs, rhs, .. }
            | Rvalue::DynCompare { lhs, rhs, .. } => plain(lhs) && plain(rhs),
            Rvalue::Unary { operand, .. }
            | Rvalue::Cast { operand, .. }
            | Rvalue::DynUnary { operand, .. } => plain(operand),
            Rvalue::Box { value, .. }
            | Rvalue::Unbox { value, .. }
            | Rvalue::IsBoxedF64 { value }
            | Rvalue::UnboxExactF64 { value }
            | Rvalue::IsBoxedI64 { value }
            | Rvalue::UnboxExactI64 { value }
            | Rvalue::DynTruthy { value } => plain(value),
            Rvalue::CatchException => true,
            _ => false,
        };
        if allowed {
            Ok(())
        } else {
            Err(fail(&format!("多硬源未证MIR值/身份 owner={owner} {r:?}")))
        }
    }
}

/// 真实Legacy模块初始化的唯一连续CLR Null前言；不是用户删除或通用未绑定值。
fn module_reset_prefix(
    graph: &ActualGraph<'_>,
    owner: usize,
    fid: FnId,
    stmts: &[Statement],
) -> usize {
    if !graph.is_init(owner, fid) {
        return 0;
    }
    let Some((_, module)) = graph.program.modules.iter().nth(owner) else {
        return 0;
    };
    let count = stmts
        .iter()
        .take_while(|stmt| {
            matches!(
                stmt,
                Statement::SetGlobal {
                    value: Operand::Const(Constant::Null),
                    ..
                }
            )
        })
        .count();
    if count == 0 {
        return 0;
    }
    let mut slots = BTreeSet::new();
    for stmt in &stmts[..count] {
        let Statement::SetGlobal { dest, .. } = stmt else {
            return 0;
        };
        if !module.exports.iter().any(|export| export.value == *dest)
            || !slots.insert(dest.into_raw().into_u32())
        {
            return 0;
        }
    }
    let source = crate::source_provenance::for_function(&graph.program.globals, module.init);
    let Some(Statement::Assign {
        dest: source_local,
        value:
            Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),
                args,
            },
    }) = stmts.get(count)
    else {
        return 0;
    };
    if !matches!(args.as_slice(),[Operand::Global(g),Operand::Const(Constant::Null)] if Some(*g)==source)
    {
        return 0;
    }
    if !matches!(stmts.get(count+1),Some(Statement::Assign{value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::TracePushWithOrigin),args},..})
        if matches!(args.as_slice(),[Operand::Const(Constant::Str(file)),Operand::Const(Constant::Str(name)),Operand::Local(origin)]
            if file==&module.file && name=="<module>" && origin==source_local))
    {
        return 0;
    }
    count
}

pub(crate) fn validate_linked_graph_values(
    plan: &ClosedNativeRegistrationPlan,
    nodes: &[ClosedGraphNode],
    program: &LinkedProgram,
) -> Result<(), String> {
    let graph = ActualGraph::new(nodes, program)?;
    let mut imports = BTreeSet::new();
    let mut definitions = HashSet::new();
    let mut writes = HashMap::<GlobalId, usize>::new();
    let mut initial_resets = HashMap::<GlobalId, usize>::new();
    for (fid, f) in program.functions.iter() {
        let owner = graph.owner(fid).ok_or_else(|| fail("多硬源函数缺分区"))?;
        if f.env.is_some() || f.module_state.is_some() {
            return Err(fail("多硬源函数捕获或外部模块状态未证"));
        }
        let locals = graph.local_flow(owner, fid, f);
        let mut context = ConsumeContext {
            plan,
            owner,
            fid,
            locals: &locals,
            imports: &mut imports,
            definitions: &mut definitions,
        };
        for (block_id, block) in f.body.blocks.iter() {
            let prefix = if block_id == f.body.entry {
                module_reset_prefix(&graph, owner, fid, &block.stmts)
            } else {
                0
            };
            let mut fresh = HashMap::<LocalId, Fresh>::new();
            for (index, stmt) in block.stmts.iter().enumerate() {
                match stmt {
                    Statement::Assign { dest, value } => {
                        graph.consume_value(&mut context, value)?;
                        if let Some(origin) = graph.fresh_assignment(owner, value, &fresh) {
                            fresh.insert(*dest, origin);
                        } else {
                            fresh.remove(dest);
                        }
                    }
                    Statement::Eval(value) => graph.consume_value(&mut context, value)?,
                    Statement::SetGlobal { dest, value } => {
                        let flow = graph.value(&locals, value);
                        if let Some(binding) = graph.bindings.get(dest) {
                            if index < prefix
                                && binding.owner == owner
                                && matches!(binding.identity, Identity::Module(_))
                                && matches!(value, Operand::Const(Constant::Null))
                            {
                                *initial_resets.entry(*dest).or_default() += 1;
                                continue;
                            }
                            if binding.owner != owner
                                || !graph.is_init(owner, fid)
                                || binding.fresh().is_none_or(|want| flow!=Flow::Exact(Identity::Fresh(want))
                                    || !matches!(value,Operand::Local(id) if fresh.get(id)==Some(&want)))
                            {
                                return Err(fail(&format!(
                                    "多硬源绑定发布/owner不符: {}",
                                    binding.name
                                )));
                            }
                            *writes.entry(*dest).or_default() += 1;
                        } else if !flow.is_plain() {
                            return Err(fail("多硬源模块/可调用对象逃逸至未证全局槽"));
                        }
                    }
                    Statement::SetField { .. } => return Err(fail("多硬源未知对象成员写入")),
                    Statement::Line(_) => {}
                }
            }
            let plain = |a: &Operand| graph.value(&locals, a).is_plain();
            let valid = match &block.terminator {
                Terminator::Suspend { .. } => false,
                Terminator::Branch { cond, .. } => plain(cond),
                Terminator::Return(v) => v.as_ref().is_none_or(plain),
                Terminator::Raise { value, cause } => {
                    value.as_ref().is_none_or(plain) && cause.as_ref().is_none_or(plain)
                }
                Terminator::Goto(_) | Terminator::Unreachable => true,
            };
            if !valid {
                return Err(fail("多硬源模块/可调用对象逃逸或暂停"));
            }
        }
    }
    let expected = nodes
        .iter()
        .enumerate()
        .flat_map(|(i, node)| node.imports.iter().map(move |e| (i, e.binding.clone())))
        .collect::<BTreeSet<_>>();
    if imports != expected
        || definitions.len() != graph.declared.len()
        || !graph.declared.keys().all(|id| definitions.contains(id))
        || graph.bindings.iter().any(|(slot, binding)| {
            writes.get(slot) != Some(&1)
                || (matches!(binding.identity, Identity::Module(_))
                    && initial_resets.get(slot) != Some(&1))
        })
    {
        return Err(fail("多硬源实际导入边或真实绑定发布不完整"));
    }
    Ok(())
}
