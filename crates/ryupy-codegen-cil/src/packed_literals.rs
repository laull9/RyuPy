//! Explicit native directory AOT data-only plan. No MIR mutation or package-specific admission.
//! All erased values are unique unnamed private I64-literal/tuple temporaries of one real
//! ordinary module entry block. Unknown origin, EH, callbacks, or another use preserve the
//! ordinary emitter. See docs/experiments/packed-literal-trees.md.

use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_mir::{
    BlockId, Constant, FnId, Function, FunctionCore, LinkedProgram, LocalId, MirType,
    ModuleExecutionKind, Operand, RuntimeFn, Rvalue, Statement, Terminator,
};
use std::collections::BTreeMap;
use std::fmt::Write as _;

const MAX_POOL: usize = 8192;
const MAX_SHARED: usize = 4096;
const MIN_LEAVES: usize = 64;
const MAX_LEAVES: usize = 8192;
const MAX_ARITY: usize = 8192;
const MAX_TUPLES: usize = 1024;
const MAX_DEPTH: usize = 8;
const MAX_ENCODED_BYTES: usize = 256 * 1024;
const MAGIC: u16 = 0x504c;
const VERSION: u16 = 1;

#[derive(Default)]
pub(crate) struct FunctionPacking {
    pub(crate) erased_sites: FxHashSet<(BlockId, usize)>,
    pub(crate) erased_locals: FxHashSet<LocalId>,
    pub(crate) roots: FxHashMap<(BlockId, usize), Vec<u16>>,
}

pub(crate) struct PackedPlan {
    pub(crate) values: BTreeMap<i64, usize>,
    pub(crate) packed_only: FxHashSet<i64>,
    pub(crate) functions: FxHashMap<FnId, FunctionPacking>,
    pub(crate) root_count: usize,
    pub(crate) receipt: String,
}

pub(crate) enum Selection {
    Apply(PackedPlan),
    Ordinary(&'static str),
}

#[derive(Default)]
struct UseSummary {
    locals: Vec<LocalId>,
    opaque: bool,
}

fn operand(op: &Operand, usage: &mut UseSummary) {
    match op {
        Operand::Local(id) => usage.locals.push(*id),
        Operand::Array(items) => operands(items, usage),
        Operand::Const(_) | Operand::Global(_) => {}
    }
}

fn operands(items: &[Operand], usage: &mut UseSummary) {
    for item in items {
        operand(item, usage);
    }
}

fn optional(item: &Option<Operand>, usage: &mut UseSummary) {
    if let Some(item) = item {
        operand(item, usage);
    }
}

fn rvalue(value: &Rvalue, u: &mut UseSummary) {
    match value {
        Rvalue::MakeStateGenerator {
            payload, origin, ..
        } => {
            operand(payload, u);
            optional(origin, u);
        }
        Rvalue::GeneratorDelegateStep { delegate } => operand(delegate, u),
        Rvalue::MakeGenerator { frame, origin, .. } => {
            operands(frame, u);
            optional(origin, u);
        }
        Rvalue::Use(a)
        | Rvalue::Unary { operand: a, .. }
        | Rvalue::Cast { operand: a, .. }
        | Rvalue::GetField { obj: a, .. }
        | Rvalue::Box { value: a, .. }
        | Rvalue::Unbox { value: a, .. }
        | Rvalue::VectorLaneF64 { value: a, .. }
        | Rvalue::IsBoxedF64 { value: a }
        | Rvalue::UnboxExactF64 { value: a }
        | Rvalue::IsBoxedI64 { value: a }
        | Rvalue::UnboxExactI64 { value: a }
        | Rvalue::DynUnary { operand: a, .. }
        | Rvalue::DynTruthy { value: a }
        | Rvalue::MakeStockThinFunction {
            module_context: a, ..
        } => operand(a, u),
        Rvalue::Binary { lhs: a, rhs: b, .. }
        | Rvalue::VectorBinaryF64 { lhs: a, rhs: b, .. }
        | Rvalue::DynBinary { lhs: a, rhs: b, .. }
        | Rvalue::DynCompare { lhs: a, rhs: b, .. }
        | Rvalue::VectorPackF64 { low: a, high: b } => {
            operand(a, u);
            operand(b, u);
        }
        Rvalue::Call { args, .. } | Rvalue::NewObject { args, .. } => operands(args, u),
        Rvalue::CallWithArgs { prefix, args, .. } => {
            operands(prefix, u);
            operands(args, u);
        }
        Rvalue::DynCallValue { callee, args } => {
            operand(callee, u);
            operands(args, u);
        }
        Rvalue::DynCallMethod {
            captured,
            obj,
            args,
            ..
        } => {
            optional(captured, u);
            operand(obj, u);
            operands(args, u);
        }
        Rvalue::MakeFunction {
            instance_context,
            env,
            defaults,
            ..
        } => {
            optional(instance_context, u);
            operands(env, u);
            operands(defaults, u);
        }
        Rvalue::IsVector128Supported | Rvalue::CatchException => {}
        // The private frame has a different operand model, not certified by this plan.
        Rvalue::InstanceZeroCall { .. } => u.opaque = true,
    }
}

type Site = (BlockId, usize);

#[derive(Default)]
struct LocalUses {
    defs: FxHashMap<LocalId, usize>,
    reads: FxHashMap<LocalId, Vec<Site>>,
    opaque: bool,
}

impl LocalUses {
    fn build(f: &Function) -> Self {
        let mut uses = Self::default();
        for (bid, block) in f.body.blocks.iter() {
            for (i, st) in block.stmts.iter().enumerate() {
                let mut u = UseSummary::default();
                match st {
                    Statement::Assign { dest, value } => {
                        *uses.defs.entry(*dest).or_default() += 1;
                        rvalue(value, &mut u);
                    }
                    Statement::Eval(value) => rvalue(value, &mut u),
                    Statement::SetField { obj, value, .. } => {
                        operand(obj, &mut u);
                        operand(value, &mut u);
                    }
                    Statement::SetGlobal { value, .. } => operand(value, &mut u),
                    Statement::Line(_) => {}
                }
                uses.record(u, (bid, i));
            }
            let mut u = UseSummary::default();
            match &block.terminator {
                Terminator::Suspend { value, input, .. } => {
                    operand(value, &mut u);
                    u.opaque = true;
                    if let Some(id) = input {
                        *uses.defs.entry(*id).or_default() += 1;
                    }
                }
                Terminator::Branch { cond, .. } => operand(cond, &mut u),
                Terminator::Return(value) => optional(value, &mut u),
                Terminator::Raise { value, cause } => {
                    optional(value, &mut u);
                    optional(cause, &mut u);
                }
                Terminator::Goto(_) | Terminator::Unreachable => {}
            }
            uses.record(u, (bid, usize::MAX));
        }
        uses
    }

    fn record(&mut self, u: UseSummary, site: Site) {
        self.opaque |= u.opaque;
        for id in u.locals {
            self.reads.entry(id).or_default().push(site);
        }
    }

    fn private_once(&self, f: &Function, id: LocalId, parent: Site) -> bool {
        let local = &f.body.locals[id];
        local.ty == MirType::Dynamic
            && local.name.is_none()
            && !local.is_cell
            && !f.params.contains(&id)
            && f.env != Some(id)
            && f.module_state != Some(id)
            && self.defs.get(&id) == Some(&1)
            && self
                .reads
                .get(&id)
                .is_some_and(|sites| sites.as_slice() == [parent])
    }
}

enum NodeKind {
    Leaf(i64),
    Tuple(Vec<usize>),
}

struct Node {
    site: usize,
    dest: LocalId,
    kind: NodeKind,
}

#[derive(Clone, Copy)]
enum Token {
    Value(i64),
    Tuple(u16),
}

#[derive(Default)]
struct Tree {
    tokens: Vec<Token>,
    visited: FxHashSet<usize>,
    erased_sites: FxHashSet<Site>,
    erased_locals: FxHashSet<LocalId>,
    leaves: usize,
    tuples: usize,
    depth: usize,
    first: usize,
}

enum WalkError {
    Unknown,
    Budget,
}

struct Walk<'a> {
    f: &'a Function,
    nodes: &'a [Node],
    uses: &'a LocalUses,
    block: BlockId,
}

impl Walk<'_> {
    fn visit(
        &self,
        id: usize,
        parent: Option<usize>,
        depth: usize,
        tree: &mut Tree,
    ) -> Result<(), WalkError> {
        let node = &self.nodes[id];
        if !tree.visited.insert(id) {
            return Err(WalkError::Unknown);
        }
        tree.first = tree.first.min(node.site);
        if let Some(parent) = parent {
            if !self
                .uses
                .private_once(self.f, node.dest, (self.block, parent))
            {
                return Err(WalkError::Unknown);
            }
            tree.erased_sites.insert((self.block, node.site));
            tree.erased_locals.insert(node.dest);
        }
        match &node.kind {
            NodeKind::Leaf(v) => {
                if parent.is_none() {
                    return Err(WalkError::Unknown);
                }
                tree.leaves += 1;
                if tree.leaves > MAX_LEAVES {
                    return Err(WalkError::Budget);
                }
                tree.tokens.push(Token::Value(*v));
            }
            NodeKind::Tuple(children) => {
                tree.tuples += 1;
                tree.depth = tree.depth.max(depth);
                if tree.tuples > MAX_TUPLES || depth > MAX_DEPTH || children.len() > MAX_ARITY {
                    return Err(WalkError::Budget);
                }
                if children.is_empty() {
                    return Err(WalkError::Unknown);
                }
                tree.tokens.push(Token::Tuple(children.len() as u16));
                for child in children {
                    self.visit(*child, Some(node.site), depth + 1, tree)?;
                }
            }
        }
        Ok(())
    }
}

struct Root {
    function: FnId,
    module: usize,
    block: BlockId,
    site: usize,
    tree: Tree,
}

fn module_roots(program: &LinkedProgram, module: usize, fid: FnId) -> Result<Vec<Root>, WalkError> {
    let f = &program.functions[fid];
    if f.core != FunctionCore::Ordinary
        || !f.params.is_empty()
        || !f.param_meta.is_empty()
        || f.env.is_some()
        || f.module_state.is_some()
        || f.dynamic_origin.is_some()
        || !f.body.regions.is_empty()
        || !program
            .source_fn_ranges
            .get(module)
            .is_some_and(|r| r.contains(&(fid.into_raw().into_u32() as usize)))
    {
        return Ok(Vec::new());
    }
    let uses = LocalUses::build(f);
    if uses.opaque {
        return Ok(Vec::new());
    }
    let block = f.body.entry;
    let mut current = FxHashMap::<LocalId, usize>::default();
    let mut nodes = Vec::<Node>::new();
    let mut has_parent = FxHashSet::<usize>::default();
    for (site, st) in f.body.blocks[block].stmts.iter().enumerate() {
        let Statement::Assign { dest, value } = st else {
            continue;
        };
        current.remove(dest);
        let kind = match value {
            Rvalue::Box {
                value: Operand::Const(Constant::I64(v)),
                from: MirType::I64,
            } => NodeKind::Leaf(*v),
            Rvalue::CallWithArgs {
                callee: RuntimeFn::MakeTuple,
                prefix,
                args,
            } if prefix.is_empty() && !args.is_empty() => {
                let children: Option<Vec<_>> = args
                    .iter()
                    .map(|a| match a {
                        Operand::Local(id) => current.get(id).copied(),
                        _ => None,
                    })
                    .collect();
                let Some(children) = children else {
                    continue;
                };
                has_parent.extend(children.iter().copied());
                NodeKind::Tuple(children)
            }
            _ => continue,
        };
        let id = nodes.len();
        nodes.push(Node {
            site,
            dest: *dest,
            kind,
        });
        current.insert(*dest, id);
    }

    let walk = Walk {
        f,
        nodes: &nodes,
        uses: &uses,
        block,
    };
    let mut result = Vec::new();
    for (id, node) in nodes.iter().enumerate() {
        if has_parent.contains(&id)
            || !matches!(&node.kind, NodeKind::Tuple(_))
            || f.body.locals[node.dest].ty != MirType::Dynamic
        {
            continue;
        }
        let mut tree = Tree {
            first: usize::MAX,
            ..Tree::default()
        };
        match walk.visit(id, None, 1, &mut tree) {
            Ok(()) => {}
            Err(WalkError::Unknown) => continue,
            Err(WalkError::Budget) => return Err(WalkError::Budget),
        }
        // No other statement (even a Line event) may be interleaved with the actual private tree.
        if tree.leaves < MIN_LEAVES || node.site - tree.first + 1 != tree.visited.len() {
            continue;
        }
        result.push(Root {
            function: fid,
            module,
            block,
            site: node.site,
            tree,
        });
    }
    Ok(result)
}

fn literal_key(v: &Rvalue) -> Option<i64> {
    match v {
        Rvalue::Box {
            value: Operand::Const(Constant::I64(n)),
            from: MirType::I64,
        } => Some(*n),
        _ => None,
    }
}

pub(crate) fn select(program: &LinkedProgram) -> Selection {
    // Every active compilation path is native source-only, with no generated CLR field
    // export/reflection/binding/provider authority. Python module getters only access GlobalId
    // slots. Private literal fields are never members of the module's public export map.
    if program.external_provider.is_some()
        || program.native_modules.inspect
        || program.trace_product.is_some()
        || program
            .modules
            .iter()
            .any(|(_, m)| m.execution != ModuleExecutionKind::LegacySingleton)
    {
        return Selection::Ordinary("profile-source-or-reflection-unknown");
    }
    let mut roots = Vec::new();
    for (mid, m) in program.modules.iter() {
        match module_roots(program, mid.into_raw().into_u32() as usize, m.init) {
            Ok(mut r) => roots.append(&mut r),
            Err(_) => return Selection::Ordinary("root-budget"),
        }
    }
    if roots.is_empty() {
        return Selection::Ordinary("no-proven-root");
    }

    // Include *all* literal Box uses, including Eval and unselected/unreachable bodies. The
    // original literal_fields map is used only by lower_rvalue's Box case. Never delete a key
    // if any ordinary Box of it was not among these exact erased assignments.
    let mut counts = BTreeMap::<i64, usize>::new();
    for (_, f) in program.functions.iter() {
        for (_, b) in f.body.blocks.iter() {
            for st in &b.stmts {
                let v = match st {
                    Statement::Assign { value, .. } | Statement::Eval(value) => value,
                    _ => continue,
                };
                if let Some(n) = literal_key(v) {
                    *counts.entry(n).or_default() += 1;
                }
            }
        }
    }
    let mut selected = BTreeMap::<i64, usize>::new();
    for root in &roots {
        for token in &root.tree.tokens {
            if let Token::Value(v) = token {
                *selected.entry(*v).or_default() += 1;
            }
        }
    }
    if selected.len() > MAX_POOL {
        return Selection::Ordinary("pool-budget");
    }
    let packed_only: FxHashSet<i64> = selected
        .iter()
        .filter_map(|(v, n)| (counts.get(v) == Some(n)).then_some(*v))
        .collect();
    let shared = selected.len() - packed_only.len();
    if shared > MAX_SHARED {
        return Selection::Ordinary("shared-budget");
    }
    let values: BTreeMap<i64, usize> = selected.keys().enumerate().map(|(i, v)| (*v, i)).collect();

    let mut functions = FxHashMap::<FnId, FunctionPacking>::default();
    let mut encoded_bytes = 0usize;
    let mut receipt = String::new();
    writeln!(
        receipt,
        "schema=1 status=applied roots={} pool={} packed_only={} shared={}",
        roots.len(),
        values.len(),
        packed_only.len(),
        shared
    )
    .unwrap();
    for (value, index) in &values {
        writeln!(
            receipt,
            "KEY {index} {value} {}",
            if packed_only.contains(value) {
                "packed-only"
            } else {
                "shared"
            }
        )
        .unwrap();
    }
    let root_count = roots.len();
    for root in roots {
        let Root {
            function,
            module,
            block,
            site,
            tree,
        } = root;
        let mut encoded = vec![
            MAGIC,
            VERSION,
            tree.leaves as u16,
            tree.tuples as u16,
            tree.depth as u16,
        ];
        for token in tree.tokens {
            match token {
                Token::Value(n) => encoded.push((values[&n] + 1) as u16),
                Token::Tuple(arity) => encoded.extend([0, arity]),
            }
        }
        let Some(total) = encoded_bytes.checked_add(2 * encoded.len()) else {
            return Selection::Ordinary("encoded-budget");
        };
        if total > MAX_ENCODED_BYTES {
            return Selection::Ordinary("encoded-budget");
        }
        encoded_bytes = total;
        let f = functions.entry(function).or_default();
        if f.erased_sites.iter().any(|s| tree.erased_sites.contains(s))
            || f.erased_locals
                .iter()
                .any(|v| tree.erased_locals.contains(v))
            || f.roots.contains_key(&(block, site))
        {
            return Selection::Ordinary("overlapping-tree");
        }
        f.erased_sites.extend(tree.erased_sites);
        f.erased_locals.extend(tree.erased_locals);
        writeln!(receipt,"ROOT module={module} function={} block={} site={site} codegen={} leaves={} tuples={} depth={} data={:?}",
            function.into_raw().into_u32(),block.into_raw().into_u32(),program.functions[function].codegen_name,tree.leaves,tree.tuples,tree.depth,encoded).unwrap();
        f.roots.insert((block, site), encoded);
    }
    writeln!(receipt, "encoded_utf16_bytes={encoded_bytes}").unwrap();
    Selection::Apply(PackedPlan {
        values,
        packed_only,
        functions,
        root_count,
        receipt,
    })
}
