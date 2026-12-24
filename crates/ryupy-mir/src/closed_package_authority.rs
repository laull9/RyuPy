//! Explicit closed hard-source package registrar capability ABI v1. Not a sandbox or native asset retention proof.
use crate::{
    Callee, ClosedRegistrarId, ClosedRegistrarSet, Constant, GlobalId, GlobalStorage,
    LinkedProgram, ModuleExecutionKind, ModuleLocation, Operand, RuntimeFn, Rvalue, Statement,
};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

type Result<T> = std::result::Result<T, String>;
macro_rules! ensure { ($ok:expr,$($arg:tt)*) => { if !$ok { return Err(format!($($arg)*)); } }; }
macro_rules! bail { ($($arg:tt)*) => { return Err(format!($($arg)*)) }; }

pub const CLOSED_PACKAGE_RUNTIME_SOURCE_SHA256: &str =
    "4189b948d8f4f22930b70d9377c0cb900a9ed61dcd60d4388ab85d8524247c47";
pub const CLOSED_PACKAGE_SDK: &str = "10.0.403";
pub const CLOSED_PACKAGE_NATIVE_NAMES: &[&str] = &[
    "__future__",
    "_thread",
    "argparse",
    "atexit",
    "base64",
    "binascii",
    "bisect",
    "builtins",
    "codecs",
    "collections",
    "collections.abc",
    "contextlib",
    "copy",
    "dataclasses",
    "datetime",
    "decimal",
    "enum",
    "errno",
    "functools",
    "getopt",
    "gettext",
    "gzip",
    "hashlib",
    "hmac",
    "html",
    "http",
    "http.client",
    "importlib",
    "importlib.machinery",
    "importlib.metadata",
    "importlib.resources",
    "importlib.util",
    "inspect",
    "io",
    "itertools",
    "json",
    "logging",
    "math",
    "operator",
    "optparse",
    "os",
    "os.path",
    "pathlib",
    "random",
    "re",
    "shutil",
    "sqlite3",
    "ssl",
    "stat",
    "string",
    "sys",
    "textwrap",
    "threading",
    "time",
    "traceback",
    "types",
    "typing",
    "unicodedata",
    "unittest",
    "urllib",
    "urllib.error",
    "urllib.parse",
    "urllib.request",
    "warnings",
    "weakref",
    "xml",
    "xml.etree",
    "xml.etree.ElementTree",
    "zipfile",
    "zlib",
];
pub const CLOSED_PACKAGE_BUILTIN_NAMES: &[&str] = &[
    "ArithmeticError",
    "AssertionError",
    "AttributeError",
    "BaseException",
    "BufferError",
    "BytesWarning",
    "DeprecationWarning",
    "EOFError",
    "Ellipsis",
    "EnvironmentError",
    "Exception",
    "FileExistsError",
    "FileNotFoundError",
    "FutureWarning",
    "GeneratorExit",
    "IOError",
    "ImportError",
    "ImportWarning",
    "IndexError",
    "IsADirectoryError",
    "KeyError",
    "KeyboardInterrupt",
    "LookupError",
    "MemoryError",
    "ModuleNotFoundError",
    "NameError",
    "NotADirectoryError",
    "NotImplemented",
    "NotImplementedError",
    "OSError",
    "OverflowError",
    "PendingDeprecationWarning",
    "PermissionError",
    "RecursionError",
    "ResourceWarning",
    "RuntimeError",
    "RuntimeWarning",
    "StopAsyncIteration",
    "StopIteration",
    "SyntaxError",
    "SyntaxWarning",
    "SystemExit",
    "TypeError",
    "UnboundLocalError",
    "UnicodeDecodeError",
    "UnicodeEncodeError",
    "UnicodeError",
    "UnicodeWarning",
    "UserWarning",
    "ValueError",
    "Warning",
    "ZeroDivisionError",
    "__build_class__",
    "__import__",
    "__name__",
    "__package__",
    "abs",
    "all",
    "any",
    "ascii",
    "bool",
    "bytearray",
    "bytes",
    "callable",
    "chr",
    "classmethod",
    "complex",
    "delattr",
    "dict",
    "dir",
    "divmod",
    "enumerate",
    "exit",
    "filter",
    "float",
    "format",
    "frozenset",
    "getattr",
    "globals",
    "hasattr",
    "hash",
    "hex",
    "id",
    "input",
    "int",
    "isinstance",
    "issubclass",
    "iter",
    "len",
    "list",
    "locals",
    "map",
    "max",
    "memoryview",
    "min",
    "next",
    "object",
    "oct",
    "open",
    "ord",
    "pow",
    "print",
    "property",
    "quit",
    "range",
    "repr",
    "reversed",
    "round",
    "set",
    "setattr",
    "slice",
    "sorted",
    "staticmethod",
    "str",
    "sum",
    "super",
    "tuple",
    "type",
    "vars",
    "zip",
];

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClosedPackageOwner {
    pub name: String,
    pub file: String,
    pub package: String,
    pub is_package: bool,
    pub logical_source: String,
    pub source_sha256: String,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClosedNativePackagePlan {
    owners: Vec<ClosedPackageOwner>,
    absent: BTreeSet<String>,
    runtime_sha256: String,
    registrars: ClosedRegistrarSet,
    sites: Vec<Site>,
    source_ranges: Vec<std::ops::Range<usize>>,
    init_functions: Vec<u32>,
    warm_pairs: Vec<(crate::ModuleId, crate::ModuleId)>,
}
impl ClosedNativePackagePlan {
    pub fn check_linked(
        owners: Vec<ClosedPackageOwner>,
        absent: BTreeSet<String>,
        runtime_sha256: String,
        p: &LinkedProgram,
    ) -> Result<Self> {
        ensure!(
            valid_sha(&runtime_sha256),
            "closed package actual Runtime SHA invalid"
        );
        let report = actual_graph(&owners, &absent, p)?;
        let registrars = ClosedRegistrarSet::from_required(report.candidate_roots.iter().copied());
        ensure!(
            registrars.grouped(),
            "closed package group profile needs a non-core registrar"
        );
        let plan = Self {
            owners,
            absent,
            runtime_sha256,
            registrars,
            sites: report.sites.clone(),
            source_ranges: p.source_fn_ranges.clone(),
            init_functions: p
                .modules
                .iter()
                .map(|(_, m)| m.init.into_raw().into_u32())
                .collect(),
            warm_pairs: p.warm_source_pairs.clone(),
        };
        plan.validate(p)?;
        Ok(plan)
    }
    pub fn owners(&self) -> &[ClosedPackageOwner] {
        &self.owners
    }
    pub fn absent(&self) -> &BTreeSet<String> {
        &self.absent
    }
    pub fn runtime_sha256(&self) -> &str {
        &self.runtime_sha256
    }
    pub fn registrars(&self) -> ClosedRegistrarSet {
        self.registrars
    }
    pub fn validate(&self, p: &LinkedProgram) -> Result<()> {
        ensure!(
            valid_sha(&self.runtime_sha256),
            "closed package invalid runtime digest"
        );
        let report = actual_graph(&self.owners, &self.absent, p)?;
        ensure!(
            ClosedRegistrarSet::from_required(report.candidate_roots.iter().copied())
                == self.registrars
                && report.sites == self.sites
                && p.source_fn_ranges == self.source_ranges
                && p.warm_source_pairs == self.warm_pairs
                && p.modules
                    .iter()
                    .map(|(_, m)| m.init.into_raw().into_u32())
                    .eq(self.init_functions.iter().copied()),
            "closed package actual import/registrar/source identity changed"
        );
        let graph = explicit_graph(&report)?;
        let builtin_names = CLOSED_PACKAGE_BUILTIN_NAMES
            .iter()
            .map(|n| n.to_string())
            .collect();
        let mut proof = AuthorityUniverse::new(p, &report, &graph, &self.absent, &builtin_names);
        proof.converged()?;
        let rejected = proof.findings();
        ensure!(
            rejected.is_empty(),
            "closed package authority not proven ({} sites): {}",
            rejected.len(),
            rejected
                .iter()
                .take(6)
                .map(|s| s.chars().take(220).collect::<String>())
                .collect::<Vec<_>>()
                .join("; ")
        );
        Ok(())
    }
}
fn valid_sha(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
}
fn module_name_ok(name: &str) -> bool {
    !name.is_empty()
        && name.split('.').all(|p| {
            !p.is_empty()
                && p.bytes().enumerate().all(|(i, b)| {
                    if i == 0 {
                        b.is_ascii_alphabetic() || b == b'_'
                    } else {
                        b.is_ascii_alphanumeric() || b == b'_'
                    }
                })
        })
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Target {
    HardOwner(usize),
    NativeCandidate(ClosedRegistrarId),
    Unknown,
}
#[derive(Debug)]
struct Owner {
    id: usize,
    name: String,
    parent: Option<usize>,
    init: u32,
}
#[derive(Debug, Clone, PartialEq, Eq)]
struct Site {
    owner: usize,
    function: u32,
    block: u32,
    statement: usize,
    module: String,
    member: Option<String>,
    target: Target,
    export_slot: Option<GlobalId>,
    attribute_child: Option<Target>,
}
#[derive(Debug)]
struct Analysis {
    owners: Vec<Owner>,
    sites: Vec<Site>,
    candidate_roots: BTreeSet<ClosedRegistrarId>,
}
fn native_group(n: &str) -> Option<ClosedRegistrarId> {
    // Only native ABI groups whose ordinary member/callback authority contracts
    // are implemented in v1; the remaining registered groups remain unknown.
    [
        ClosedRegistrarId::Core,
        ClosedRegistrarId::Functools,
        ClosedRegistrarId::Future,
        ClosedRegistrarId::Warnings,
        ClosedRegistrarId::Os,
    ]
    .into_iter()
    .find(|id| id.modules().contains(&n))
}
fn actual_graph(
    owners: &[ClosedPackageOwner],
    absent: &BTreeSet<String>,
    p: &LinkedProgram,
) -> Result<Analysis> {
    ensure!(
        (2..=256).contains(&owners.len())
            && p.entry.into_raw().into_u32() == 0
            && p.modules.len() == owners.len()
            && p.source_fn_ranges.len() == owners.len()
            && p.external_provider.is_none()
            && p.optional_sources.is_none()
            && p.candidate_modules.is_empty()
            && p.metadata_unavailable.is_none()
            && p.native_locales.is_none()
            && p.distribution_metadata.is_none()
            && p.trace_product.is_none()
            && p.native_modules.interfaces.is_none()
            && !p.native_modules.inspect
            && p.hard_named_sources.is_empty()
            && p.ordered_parent_read.is_none()
            && p.classes.is_empty(),
        "closed package actual resolver, provider, class or runtime authority unknown"
    );
    crate::source_provenance::require_linked(p).map_err(|errors| errors.join("; "))?;
    let mut by_name = BTreeMap::new();
    let mut export_owner = HashMap::<GlobalId, usize>::new();
    let mut export_names = Vec::<BTreeMap<String, GlobalId>>::new();
    let mut report = Analysis {
        owners: vec![],
        sites: vec![],
        candidate_roots: BTreeSet::from([ClosedRegistrarId::Core]),
    };
    let mut next = 0;
    for (i, ((id, m), src)) in p.modules.iter().zip(owners).enumerate() {
        let range = &p.source_fn_ranges[i];
        ensure!(
            id.into_raw().into_u32() as usize == i
                && m.name == src.name
                && m.file == src.file
                && m.package == src.package
                && m.is_package == src.is_package
                && module_name_ok(&m.name)
                && valid_sha(&src.source_sha256)
                && range.start == next
                && range.contains(&(m.init.into_raw().into_u32() as usize))
                && m.execution == ModuleExecutionKind::LegacySingleton
                && m.location == ModuleLocation::LegacyDiagnostic,
            "closed package actual owner or source range changed"
        );
        if i == 0 {
            ensure!(
                m.name == "__main__" && m.package.is_empty() && !m.is_package,
                "closed package root identity"
            );
        } else {
            ensure!(
                !CLOSED_PACKAGE_NATIVE_NAMES.contains(&m.name.as_str()),
                "closed package native source shadow"
            );
            let package = if m.is_package {
                m.name.as_str()
            } else {
                m.name.rsplit_once('.').map_or("", |(a, _)| a)
            };
            ensure!(m.package == package, "closed package actual parent context");
        }
        let origin = crate::source_provenance::for_function(&p.globals, m.init);
        ensure!(
            origin.is_some(),
            "closed package actual source provenance missing"
        );
        for (fid, _) in p
            .functions
            .iter()
            .filter(|(f, _)| range.contains(&(f.into_raw().into_u32() as usize)))
        {
            ensure!(
                crate::source_provenance::for_function(&p.globals, fid)
                    .is_none_or(|v| Some(v) == origin),
                "closed package source function owner changed"
            );
        }
        let mut names = BTreeMap::new();
        for e in &m.exports {
            ensure!(
                names.insert(e.name.clone(), e.value).is_none()
                    && matches!(p.globals[e.value].storage, GlobalStorage::LegacyStatic)
                    && export_owner.insert(e.value, i).is_none_or(|old| old == i),
                "closed package duplicate, cross-owner or nonlegacy export"
            );
        }
        export_names.push(names);
        ensure!(
            by_name.insert(src.name.clone(), i).is_none(),
            "closed package duplicate actual module"
        );
        report.owners.push(Owner {
            id: i,
            name: src.name.clone(),
            parent: None,
            init: m.init.into_raw().into_u32(),
        });
        next = range.end;
    }
    ensure!(
        next == p.functions.len(),
        "closed package source range incomplete"
    );
    for owner in &mut report.owners {
        if let Some((parent, _)) = owner.name.rsplit_once('.') {
            let i = *by_name
                .get(parent)
                .ok_or_else(|| "closed package missing hard parent".to_owned())?;
            ensure!(
                owners[i].is_package,
                "closed package hard parent not a package"
            );
            owner.parent = Some(i);
        }
    }
    let mut warm = HashSet::new();
    for (parent, child) in &p.warm_source_pairs {
        let a = parent.into_raw().into_u32() as usize;
        let b = child.into_raw().into_u32() as usize;
        ensure!(
            warm.insert((a, b)) && report.owners.get(b).is_some_and(|o| o.parent == Some(a)),
            "closed package actual warm parent identity"
        );
    }
    let resolve = |n: &str| {
        if let Some(&i) = by_name.get(n) {
            Target::HardOwner(i)
        } else if let Some(id) = native_group(n) {
            Target::NativeCandidate(id)
        } else {
            Target::Unknown
        }
    };
    let mut checked_absent = BTreeSet::new();
    let mut demand = |n: &str, t: &Target, roots: &mut BTreeSet<ClosedRegistrarId>| -> Result<()> {
        match t {
            Target::NativeCandidate(id) => {
                roots.insert(*id);
            }
            Target::HardOwner(_) => {}
            Target::Unknown => {
                let root = n.split('.').next().unwrap_or("");
                ensure!(
                    module_name_ok(root)
                        && !CLOSED_PACKAGE_NATIVE_NAMES
                            .iter()
                            .any(|x| *x == root || x.starts_with(&format!("{root}.")))
                        && !by_name.contains_key(root)
                        && absent.contains(root),
                    "closed package native/absent authority unknown: {n}"
                );
                checked_absent.insert(root.to_owned());
            }
        }
        Ok(())
    };
    for (fid, f) in p.functions.iter() {
        let owner = p
            .source_fn_ranges
            .iter()
            .position(|r| r.contains(&(fid.into_raw().into_u32() as usize)))
            .ok_or_else(|| "closed package function unmapped".to_owned())?;
        for (bid, b) in f.body.blocks.iter() {
            for (i, s) in b.stmts.iter().enumerate() {
                if let Statement::SetGlobal { dest, .. } = s {
                    ensure!(
                        export_owner.get(dest).is_none_or(|v| *v == owner),
                        "closed package cross-owner export write"
                    );
                }
                let r = match s {
                    Statement::Assign { value, .. } | Statement::Eval(value) => value,
                    _ => continue,
                };
                let (op, args) = match r {
                    Rvalue::Call {
                        callee:
                            Callee::Runtime(op @ (RuntimeFn::ImportModule | RuntimeFn::ImportAttr)),
                        args,
                    } => (*op, args.as_slice()),
                    Rvalue::CallWithArgs {
                        callee: RuntimeFn::ImportModule | RuntimeFn::ImportAttr,
                        ..
                    } => bail!("closed package nonliteral import ABI"),
                    _ => continue,
                };
                let (module, member) = match (op, args) {
                    (RuntimeFn::ImportModule, [Operand::Const(Constant::Str(m))]) => (m, None),
                    (
                        RuntimeFn::ImportAttr,
                        [
                            Operand::Const(Constant::Str(m)),
                            Operand::Const(Constant::Str(a)),
                        ],
                    ) => (m, Some(a)),
                    _ => bail!("closed package actual import not literal"),
                };
                ensure!(
                    module_name_ok(module)
                        && member.is_none_or(|a| module_name_ok(a) && !a.contains('.')),
                    "closed package invalid literal module name"
                );
                let target = resolve(module);
                demand(module, &target, &mut report.candidate_roots)?;
                for (j, _) in module.match_indices('.') {
                    let p = &module[..j];
                    demand(p, &resolve(p), &mut report.candidate_roots)?;
                }
                let export_slot = if let Target::HardOwner(n) = target {
                    member.and_then(|a| export_names[n].get(a).copied())
                } else {
                    None
                };
                let attribute_child = member.and_then(|a| {
                    let name = format!("{module}.{a}");
                    (by_name.contains_key(&name)
                        || CLOSED_PACKAGE_NATIVE_NAMES.contains(&name.as_str()))
                    .then(|| resolve(&name))
                });
                if let (Some(a), Some(t)) = (member, &attribute_child) {
                    demand(&format!("{module}.{a}"), t, &mut report.candidate_roots)?;
                }
                report.sites.push(Site {
                    owner,
                    function: fid.into_raw().into_u32(),
                    block: bid.into_raw().into_u32(),
                    statement: i,
                    module: module.clone(),
                    member: member.cloned(),
                    target,
                    export_slot,
                    attribute_child,
                });
            }
        }
    }
    ensure!(
        &checked_absent == absent,
        "closed package stale or incomplete absence proof"
    );
    let g = explicit_graph(&report)?;
    let mut reached = HashSet::new();
    let mut stack = vec![0usize];
    while let Some(i) = stack.pop() {
        if !reached.insert(i) {
            continue;
        }
        stack.extend(g[i].iter().copied());
        if let Some(parent) = report.owners[i].parent {
            stack.push(parent);
        }
    }
    ensure!(
        reached.len() == owners.len(),
        "closed package unreferenced hard owner"
    );
    Ok(report)
}
// Structural definite publication only, conditional on whole-program module-attribute/
// registry authority proof, not a replacement for ordinary ImportAttr semantics.
#[derive(Debug, Clone, PartialEq, Eq)]
enum Producer {
    Import(String),
    Other,
}
#[derive(Debug)]
struct Publication {
    slot: GlobalId,
}
fn producer_before(b: &crate::BasicBlock, site: usize, value: &Operand) -> Producer {
    if let Operand::Local(l) = value {
        if let Some(r) = b.stmts[..site].iter().rev().find_map(|s| match s {
            Statement::Assign { dest, value } if dest == l => Some(value),
            _ => None,
        }) {
            return match r {
                Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::ImportModule),
                    args,
                } if args.len() == 1 => match &args[0] {
                    Operand::Const(Constant::Str(n)) => Producer::Import(n.clone()),
                    _ => Producer::Other,
                },
                Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::ImportAttr),
                    args,
                } if args.len() == 2 => match &args[0] {
                    Operand::Const(Constant::Str(n)) => Producer::Import(n.clone()),
                    _ => Producer::Other,
                },
                _ => Producer::Other,
            };
        }
    }
    Producer::Other
}
fn explicit_graph(report: &Analysis) -> Result<Vec<BTreeSet<usize>>> {
    let mut g = vec![BTreeSet::new(); report.owners.len()];
    for site in &report.sites {
        // A source function may invoke import while its caller's init is active;
        // this first actual scope knows only top-level explicit import sites.
        ensure!(
            site.function == report.owners[site.owner].init,
            "non-init import order not certified"
        );
        if let Target::HardOwner(t) = site.target {
            g[site.owner].insert(t);
        }
        if let Some(Target::HardOwner(t)) = site.attribute_child {
            g[site.owner].insert(t);
        }
    }
    Ok(g)
}
fn reaches(g: &[BTreeSet<usize>], from: usize, to: usize) -> bool {
    let mut visited = BTreeSet::new();
    let mut stack = vec![from];
    while let Some(i) = stack.pop() {
        if !visited.insert(i) {
            continue;
        }
        if i == to {
            return true;
        }
        stack.extend(g[i].iter().copied());
    }
    false
}

// Only actual statically typed CLR i64/bool values. Unknown or differing
// type always widens, no dynamic Python operator, no source-version guess.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Primitive {
    I64(i64),
    Bool(bool),
}
type Constants = Option<BTreeSet<Primitive>>;
#[derive(Clone, Debug, PartialEq, Eq)]
struct MustState {
    published: bool,
    locals: Vec<Constants>,
}
fn constants(v: &Operand, locals: &[Constants]) -> Constants {
    match v {
        Operand::Const(Constant::I64(n)) => Some(BTreeSet::from([Primitive::I64(*n)])),
        Operand::Const(Constant::Bool(b)) => Some(BTreeSet::from([Primitive::Bool(*b)])),
        Operand::Local(id) => locals[id.into_raw().into_u32() as usize].clone(),
        _ => None,
    }
}
fn join_const(a: &Constants, b: &Constants) -> Constants {
    match (a, b) {
        (Some(a), Some(b)) => {
            let x = a.union(b).copied().collect::<BTreeSet<_>>();
            if x.len() <= 8 { Some(x) } else { None }
        }
        _ => None,
    }
}
fn primitive_result(r: &Rvalue, locals: &[Constants], ty: &crate::MirType) -> Constants {
    let x = match r {
        Rvalue::Use(v) => constants(v, locals),
        Rvalue::Binary {
            op: crate::BinOp::Eq | crate::BinOp::Ne,
            lhs,
            rhs,
        } => {
            let a = constants(lhs, locals)?;
            let b = constants(rhs, locals)?;
            let mut out = BTreeSet::new();
            for x in &a {
                for y in &b {
                    let same = match (x, y) {
                        (Primitive::I64(x), Primitive::I64(y)) => x == y,
                        (Primitive::Bool(x), Primitive::Bool(y)) => x == y,
                        _ => return None,
                    };
                    out.insert(Primitive::Bool(
                        if matches!(
                            r,
                            Rvalue::Binary {
                                op: crate::BinOp::Eq,
                                ..
                            }
                        ) {
                            same
                        } else {
                            !same
                        },
                    ));
                }
            }
            Some(out)
        }
        _ => None,
    }?;
    if x.iter().all(|v| {
        matches!(
            (ty, v),
            (crate::MirType::I64, Primitive::I64(_)) | (crate::MirType::Bool, Primitive::Bool(_))
        )
    }) {
        Some(x)
    } else {
        None
    }
}
fn merge_state(old: &mut Option<MustState>, new: &MustState) -> bool {
    let merged = if let Some(v) = old.as_ref() {
        MustState {
            published: v.published && new.published,
            locals: v
                .locals
                .iter()
                .zip(&new.locals)
                .map(|(a, b)| join_const(a, b))
                .collect(),
        }
    } else {
        new.clone()
    };
    if old.as_ref() == Some(&merged) {
        false
    } else {
        *old = Some(merged);
        true
    }
}

fn publication(
    p: &LinkedProgram,
    report: &Analysis,
    owner: usize,
    slot: GlobalId,
    graph: &[BTreeSet<usize>],
) -> Result<Publication> {
    let (_, m) = p.modules.iter().nth(owner).unwrap();
    let e = m
        .exports
        .iter()
        .find(|e| e.value == slot)
        .ok_or_else(|| format!("not actual export"))?;
    ensure!(
        matches!(e.guard, crate::ExportGuard::ValueSentinel),
        "non-sentinel export not certified"
    );
    let init = m.init;
    let f = &p.functions[init];
    let entry = f.body.entry.into_raw().into_u32();
    let mut reset = None;
    let mut pubsite = None;
    for (fid, fun) in p.functions.iter() {
        for (bid, b) in fun.body.blocks.iter() {
            for (i, s) in b.stmts.iter().enumerate() {
                if let Statement::SetGlobal { dest, value } = s {
                    if *dest != slot {
                        continue;
                    }
                    ensure!(fid == init, "non-init write of export slot");
                    if matches!(value, Operand::Const(Constant::Null)) {
                        ensure!(
                            reset.replace((bid.into_raw().into_u32(), i)).is_none(),
                            "multiple reset"
                        );
                    } else {
                        ensure!(
                            pubsite
                                .replace((
                                    bid.into_raw().into_u32(),
                                    i,
                                    producer_before(b, i, value)
                                ))
                                .is_none(),
                            "multiple actual export publications"
                        );
                    }
                }
            }
        }
    }
    let (block, site, producer) = pubsite.ok_or_else(|| format!("no actual value publication"))?;
    // This is only about the unique value after a SUCCESSFULLY completed
    // initializer, never the unbound/active/failed state. Compiler leaves
    // many real function/class LegacyStatic export slots at CLR initial null,
    // without an explicit SetGlobal Null. Any actual reset, if present, must
    // still be unique and in the true entry prelude.
    if let Some((reset_block, reset_i)) = reset {
        ensure!(
            reset_block == entry && (block != entry || reset_i < site),
            "late or non-entry reset"
        );
        let entry_body = &f.body.blocks[f.body.entry];
        let trace = entry_body
            .stmts
            .iter()
            .position(|s| {
                matches!(
                    s,
                    Statement::Assign {
                        value: Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode),
                            ..
                        },
                        ..
                    }
                )
            })
            .ok_or_else(|| format!("no actual source entry prologue"))?;
        ensure!(reset_i < trace, "reset not in original compiler prelude");
    }

    // Definite publication + finite typed primitive state. Exceptional edges
    // begin before the actual block's publication; any local assigned within
    // that protected block is invalidated for the entire handler edge.
    // This cannot infer a constant written before/after a potentially throwing
    // statement. Handler's concrete typed assignments may establish it again.
    let n = f.body.blocks.len();
    let mut before = vec![None::<MustState>; n];
    before[entry as usize] = Some(MustState {
        published: false,
        locals: vec![None; f.body.locals.len()],
    });
    let mut todo = vec![f.body.entry];
    let mut visits = 0;
    while let Some(bid) = todo.pop() {
        visits += 1;
        ensure!(visits <= n * 64 + 64, "publication CFG budget");
        let j = bid.into_raw().into_u32();
        let Some(input) = before[j as usize].clone() else {
            continue;
        };
        let body = &f.body.blocks[bid];
        let mut out = input.clone();
        let mut exceptional = input;
        for stmt in &body.stmts {
            if let Statement::Assign { dest, value } = stmt {
                let k = dest.into_raw().into_u32() as usize;
                exceptional.locals[k] = None;
                out.locals[k] = primitive_result(value, &out.locals, &f.body.locals[*dest].ty);
            }
        }
        out.published |= j == block;
        let mut edge = |target: crate::BlockId, value: &MustState| {
            if merge_state(&mut before[target.into_raw().into_u32() as usize], value) {
                todo.push(target);
            }
        };
        for region in &f.body.regions {
            let first = region.try_start.into_raw().into_u32() as usize;
            if (first..first + region.try_len).contains(&(j as usize)) {
                edge(region.handler, &exceptional);
            }
        }
        match &body.terminator {
            crate::Terminator::Goto(to) => edge(*to, &out),
            crate::Terminator::Branch { cond, then_, else_ } => {
                let known = constants(cond, &out.locals);
                if known.as_ref().is_none_or(|x| {
                    x.contains(&Primitive::Bool(true))
                        || x.iter().any(|v| !matches!(v, Primitive::Bool(_)))
                }) {
                    edge(*then_, &out);
                }
                if known.as_ref().is_none_or(|x| {
                    x.contains(&Primitive::Bool(false))
                        || x.iter().any(|v| !matches!(v, Primitive::Bool(_)))
                }) {
                    edge(*else_, &out);
                }
            }
            crate::Terminator::Return(_) | crate::Terminator::Raise { .. } => {}
            _ => bail!("unsupported actual initializer terminator"),
        }
    }
    let mut returns = 0;
    for (bid, b) in f.body.blocks.iter() {
        let j = bid.into_raw().into_u32();
        if matches!(b.terminator, crate::Terminator::Return(_)) {
            if let Some(input) = &before[j as usize] {
                returns += 1;
                ensure!(
                    input.published || j == block,
                    "normal initializer exit may bypass publication (including EH)"
                );
            }
        }
    }
    ensure!(returns > 0, "no proven normal initializer exit");

    // Implicit child publication is a real runtime write even if MIR has a
    // unique SetGlobal. A same-name hard child must be known initialized in
    // this narrow scope via the exact successful child import producing the
    // parent export, before that final SetGlobal. Do not assume child absent
    // or that a later first child import cannot overwrite the value.
    let child_name = format!("{}.{}", m.name, e.name);
    if let Some(child) = report.owners.iter().find(|o| o.name == child_name) {
        ensure!(
            child.parent == Some(owner),
            "same-name child is not actual package child"
        );
        ensure!(
            matches!(&producer,Producer::Import(module) if module==&child_name)
                && !reaches(graph, child.id, owner),
            "same-name child publication/active stack not certified"
        );
    }
    Ok(Publication { slot })
}
fn definite_read(
    p: &LinkedProgram,
    report: &Analysis,
    site: &Site,
    graph: &[BTreeSet<usize>],
) -> Result<Publication> {
    let Target::HardOwner(owner) = site.target else {
        bail!("not actual hard source")
    };
    let slot = site
        .export_slot
        .ok_or_else(|| format!("no declared export slot"))?;
    ensure!(
        site.function == report.owners[site.owner].init && !reaches(graph, owner, site.owner),
        "target can be active on explicit initializer stack"
    );
    publication(p, report, owner, slot, graph)
}

fn index_local(id: crate::LocalId) -> usize {
    id.into_raw().into_u32() as usize
}
// Plain is a deep no-module-authority property under the certified native effect ABI.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
enum Cap {
    Plain,
    Text(String),
    Source(usize),
    Native(String),
    TraceSource(usize),
    Metadata(usize, String),
    Flag(Box<Cap>),
    Capture(Box<Cap>, String),
    Unknown,
}
type Caps = BTreeSet<Cap>;
fn one(c: Cap) -> Caps {
    BTreeSet::from([c])
}
fn plain_set() -> Caps {
    one(Cap::Plain)
}
fn bad_set() -> Caps {
    one(Cap::Unknown)
}
fn plain_value(c: &Caps) -> bool {
    !c.is_empty() && c.iter().all(|x| matches!(x, Cap::Plain | Cap::Text(_)))
}
fn plain_closure(values: impl IntoIterator<Item = Caps>) -> Caps {
    let mut pending = false;
    for v in values {
        if v.is_empty() {
            pending = true;
        } else if !plain_value(&v) {
            return bad_set();
        }
    }
    if pending { Caps::new() } else { plain_set() }
}
fn merge_cap(to: &mut Caps, from: Caps) -> bool {
    if to.contains(&Cap::Unknown) {
        return false;
    }
    let old = to.clone();
    if from.contains(&Cap::Unknown) {
        *to = bad_set();
        return *to != old;
    }
    to.extend(from);
    if to.contains(&Cap::Plain) {
        to.retain(|a| !matches!(a, Cap::Text(_)));
    }
    if to.len() > 512 {
        *to = bad_set();
    }
    *to != old
}
fn authority_name(name: &str) -> bool {
    matches!(
        name,
        "__import__"
            | "__builtins__"
            | "__spec__"
            | "__loader__"
            | "__path__"
            | "__cached__"
            | "__dict__"
            | "__globals__"
            | "__closure__"
            | "__class__"
            | "__mro__"
            | "__subclasses__"
            | "__getattribute__"
            | "__getattr__"
            | "__setattr__"
            | "__delattr__"
            | "globals"
            | "locals"
            | "vars"
            | "dir"
            | "getattr"
            | "setattr"
            | "delattr"
            | "hasattr"
            | "exec"
            | "eval"
            | "compile"
            | "import_module"
            | "find_spec"
            | "modules"
            | "meta_path"
            | "path_hooks"
            | "path_importer_cache"
    )
}
fn builtin_contract(n: &str) -> bool {
    matches!(
        n,
        "print"
            | "range"
            | "len"
            | "int"
            | "float"
            | "str"
            | "bool"
            | "round"
            | "abs"
            | "ord"
            | "chr"
            | "tuple"
            | "list"
            | "dict"
            | "set"
            | "frozenset"
            | "min"
            | "max"
            | "enumerate"
            | "map"
            | "isinstance"
            | "issubclass"
            | "repr"
            | "bytes"
            | "bytearray"
            | "object"
            | "Ellipsis"
            | "property"
            | "staticmethod"
            | "classmethod"
    ) || crate::EXCEPTION_TYPE_NAMES.contains(&n)
}
// Native effect ABI v1: audited runtime source and actual built object identities are bound by the driver certificate.
fn native_member_contract(m: &str, n: &str) -> bool {
    matches!(
        (m, n),
        ("__future__", "division" | "annotations")
            | ("sys", "version_info")
            | ("os", "environ" | "getenv")
            | ("functools", "lru_cache")
            | ("warnings", "warn")
    )
}
fn ordinary_member_contract(name: &str) -> bool {
    matches!(name, "get" | "split" | "encode" | "format")
}
// Limit implicit attribute traversal inside native string formatter.
// Only literal non-nested positional or named fields; no arbitrary object walk.
fn simple_format_text(s: &str) -> bool {
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'{' {
            if b.get(i + 1) == Some(&b'{') {
                i += 2;
                continue;
            }
            let start = i + 1;
            let Some(end) = b[start..]
                .iter()
                .position(|x| *x == b'}')
                .map(|j| j + start)
            else {
                return false;
            };
            let field = &b[start..end];
            let parts = field.split(|x| *x == b'!').collect::<Vec<_>>();
            if parts.len() > 2
                || parts.len() == 2 && !(parts[1] == b"r" || parts[1] == b"s" || parts[1] == b"a")
                || !parts[0]
                    .iter()
                    .all(|x| x.is_ascii_alphanumeric() || *x == b'_')
            {
                return false;
            }
            i = end + 1;
        } else if b[i] == b'}' {
            if b.get(i + 1) != Some(&b'}') {
                return false;
            }
            i += 2;
        } else {
            i += 1;
        }
    }
    true
}
#[derive(Debug, Clone)]
struct MetadataSite {
    owner: usize,
    function: usize,
    block: u32,
    produce: usize,
    store: usize,
    local: crate::LocalId,
    slot: GlobalId,
    key: String,
}
fn metadata_sites(
    p: &LinkedProgram,
    report: &Analysis,
) -> Result<BTreeMap<GlobalId, MetadataSite>> {
    let mut result = BTreeMap::new();
    for (owner, (_, m)) in p.modules.iter().enumerate() {
        let func = &p.functions[m.init];
        let bid = func.body.entry;
        let block = &func.body.blocks[bid];
        let mut keys = BTreeSet::new();
        for (i, s) in block.stmts.iter().enumerate() {
            let Statement::Assign {
                dest,
                value:
                    Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::ModuleMetadata),
                        args,
                    },
            } = s
            else {
                continue;
            };
            let [
                Operand::Const(Constant::Str(name)),
                Operand::Const(Constant::Str(key)),
            ] = args.as_slice()
            else {
                bail!("compiler metadata literal args")
            };
            ensure!(
                m.name == *name
                    && report.owners[owner].init == m.init.into_raw().into_u32()
                    && matches!(
                        key.as_str(),
                        "__spec__" | "__loader__" | "__cached__" | "__path__"
                    )
                    && keys.insert(key.clone()),
                "actual module metadata owner or key"
            );
            let slot = m
                .exports
                .iter()
                .find(|e| e.name == *key)
                .ok_or_else(|| format!("missing actual metadata export"))?
                .value;
            let stores=block.stmts.iter().enumerate().skip(i+1).take_while(|(_,x)|!matches!(x,Statement::Assign{dest:l,..} if l==dest))
                .filter_map(|(j,x)|matches!(x,Statement::SetGlobal{dest:g,value:Operand::Local(l)} if *g==slot&&l==dest).then_some(j)).collect::<Vec<_>>();
            ensure!(
                stores.len() == 1
                    && result
                        .insert(
                            slot,
                            MetadataSite {
                                owner,
                                function: m.init.into_raw().into_u32() as usize,
                                block: bid.into_raw().into_u32(),
                                produce: i,
                                store: stores[0],
                                local: *dest,
                                slot,
                                key: key.clone()
                            }
                        )
                        .is_none(),
                "actual metadata publication uniqueness"
            );
        }
        ensure!(
            keys.len() == 4,
            "actual compiler metadata prelude incomplete: {} {keys:?}",
            m.name
        );
    }
    Ok(result)
}
struct AuthorityUniverse<'a> {
    p: &'a LinkedProgram,
    report: &'a Analysis,
    graph: &'a [BTreeSet<usize>],
    absent: &'a BTreeSet<String>,
    builtin_names: &'a BTreeSet<String>,
    globals: Vec<Caps>,
    locals: Vec<Vec<Caps>>,
    metadata: BTreeMap<GlobalId, MetadataSite>,
    metadata_error: Option<String>,
}
impl<'a> AuthorityUniverse<'a> {
    fn new(
        p: &'a LinkedProgram,
        report: &'a Analysis,
        graph: &'a [BTreeSet<usize>],
        absent: &'a BTreeSet<String>,
        builtin_names: &'a BTreeSet<String>,
    ) -> Self {
        let locals = p
            .functions
            .iter()
            .map(|(_, f)| {
                let mut l = vec![Caps::new(); f.body.locals.len()];
                for id in f
                    .params
                    .iter()
                    .chain(f.dynamic_origin.iter().map(|o| &o.owner))
                {
                    l[index_local(*id)] = plain_set();
                }
                l
            })
            .collect();
        let (metadata, metadata_error) = match metadata_sites(p, report) {
            Ok(m) => (m, None),
            Err(e) => (BTreeMap::new(), Some(format!("{e:#}"))),
        };
        Self {
            p,
            report,
            graph,
            absent,
            builtin_names,
            globals: vec![Caps::new(); p.globals.len()],
            locals,
            metadata,
            metadata_error,
        }
    }
    fn value(&self, f: usize, value: &Operand) -> Caps {
        match value {
            Operand::Const(Constant::Str(s)) => one(Cap::Text(s.clone())),
            Operand::Const(_) => plain_set(),
            Operand::Local(l) => self.locals[f][index_local(*l)].clone(),
            Operand::Global(g) => {
                if matches!(self.p.globals[*g].storage, GlobalStorage::CodeSource { .. }) {
                    bad_set()
                } else {
                    self.globals[g.into_raw().into_u32() as usize].clone()
                }
            }
            Operand::Array(a) => plain_closure(a.iter().map(|v| self.value(f, v))),
        }
    }
    fn member(&self, obj: Cap, name: &str) -> Caps {
        if authority_name(name) {
            return bad_set();
        }
        match obj {
            Cap::Native(m) => {
                if native_member_contract(&m, name) {
                    plain_set()
                } else {
                    bad_set()
                }
            }
            Cap::Source(owner) => {
                let Some((_, m)) = self.p.modules.iter().nth(owner) else {
                    return bad_set();
                };
                let Some(export) = m.exports.iter().find(|e| e.name == name) else {
                    return bad_set();
                };
                if publication(self.p, self.report, owner, export.value, self.graph).is_err() {
                    return bad_set();
                }
                self.globals[export.value.into_raw().into_u32() as usize].clone()
            }
            Cap::Plain | Cap::Text(_) => bad_set(), // ordinary callable retrieval needs explicit bounded method operation
            _ => bad_set(),
        }
    }
    fn members(&self, obj: Caps, name: &str) -> Caps {
        let mut out = Caps::new();
        for atom in obj {
            out.extend(self.member(atom, name));
        }
        out
    }
    fn imported(&self, f: u32, b: u32, i: usize) -> Caps {
        let Some(site) = self
            .report
            .sites
            .iter()
            .find(|s| s.function == f && s.block == b && s.statement == i)
        else {
            return bad_set();
        };
        match &site.target {
            Target::HardOwner(owner) => {
                if site.member.is_some() {
                    let Ok(proof) = definite_read(self.p, self.report, site, self.graph) else {
                        return bad_set();
                    };
                    self.globals[proof.slot.into_raw().into_u32() as usize].clone()
                } else {
                    one(Cap::Source(*owner))
                }
            }
            Target::NativeCandidate(_) => {
                if let Some(n) = &site.member {
                    self.member(Cap::Native(site.module.clone()), n)
                } else {
                    one(Cap::Native(site.module.clone()))
                }
            }
            Target::Unknown => {
                // Closed native inventory and absence premise explicitly
                // pending. Keep real failing import/EH; no synthetic value.
                if site
                    .module
                    .split('.')
                    .next()
                    .is_some_and(|s| self.absent.contains(s))
                {
                    Caps::new()
                } else {
                    bad_set()
                }
            }
        }
    }
    fn arg_string(args: &[Operand], i: usize) -> Option<&str> {
        match args.get(i) {
            Some(Operand::Const(Constant::Str(s))) => Some(s),
            _ => None,
        }
    }
    fn call(&self, f: usize, callee: Caps, args: &[Operand]) -> Caps {
        plain_closure(std::iter::once(callee).chain(args.iter().map(|a| self.value(f, a))))
    }
    fn method(
        &self,
        f: usize,
        receiver: Caps,
        flags: Option<Caps>,
        name: &str,
        args: &[Operand],
    ) -> Caps {
        if authority_name(name) {
            return bad_set();
        }
        if let Some(flags) = &flags {
            let expected: Caps = receiver
                .iter()
                .filter_map(|v| match v {
                    Cap::Capture(a, n) if n == name => Some(Cap::Flag(a.clone())),
                    _ => None,
                })
                .collect();
            if flags.is_empty() || receiver.is_empty() {
                return Caps::new();
            }
            if expected.len() != receiver.len() || &expected != flags {
                return bad_set();
            }
        }
        let vals = plain_closure(args.iter().map(|v| self.value(f, v)));
        if vals.is_empty() || vals == bad_set() {
            return vals;
        }
        let mut out = Caps::new();
        for v in receiver {
            let atom = match v {
                Cap::Capture(a, n) if n == name => *a,
                other if flags.is_none() => other,
                _ => return bad_set(),
            };
            let member = match &atom {
                Cap::Plain | Cap::Text(_) if name == "format" => {
                    if !matches!(&atom,Cap::Text(s) if simple_format_text(s)) {
                        return bad_set();
                    }
                    plain_set()
                }
                Cap::Plain | Cap::Text(_) if name == "encode" => {
                    if !args.is_empty() {
                        return bad_set();
                    }
                    plain_set()
                }
                Cap::Plain | Cap::Text(_) if ordinary_member_contract(name) => plain_set(),
                _ => self.member(atom, name),
            };
            out.extend(plain_closure([member, vals.clone()]));
        }
        out
    }
    fn runtime(&self, f: usize, b: u32, i: usize, op: RuntimeFn, args: &[Operand]) -> Caps {
        use RuntimeFn::*;
        let val = |i: usize| args.get(i).map_or_else(bad_set, |a| self.value(f, a));
        match op {
            ImportModule | ImportAttr => self.imported(f as u32, b, i),
            LoadName | LoadChecked => {
                let Some(n) = Self::arg_string(args, 1) else {
                    return bad_set();
                };
                if authority_name(n) || self.builtin_names.contains(n) && !builtin_contract(n) {
                    return bad_set();
                }
                let mut result = val(0);
                // Actual old legacy-global fallback: any missing builtin path
                // may return only one independently declared plain builtin.
                if builtin_contract(n) {
                    result.extend(plain_set());
                }
                result
            }
            BuiltinFunction | LoadDefaultBuiltin | TypeObject => {
                if Self::arg_string(args, 0).is_some_and(builtin_contract) {
                    plain_set()
                } else {
                    bad_set()
                }
            }
            DynBuiltin => {
                if Self::arg_string(args, 0)
                    .is_none_or(|n| authority_name(n) || !builtin_contract(n))
                {
                    return bad_set();
                }
                plain_closure(args.iter().skip(1).map(|v| self.value(f, v)))
            }
            DynGetAttr | PrepareMethod => {
                Self::arg_string(args, 1).map_or_else(bad_set, |n| self.members(val(0), n))
            }
            IsModule => val(0)
                .into_iter()
                .filter_map(|a| match a {
                    Cap::Plain | Cap::Text(_) | Cap::Native(_) | Cap::Source(_) => {
                        Some(Cap::Flag(Box::new(a)))
                    }
                    _ => Some(Cap::Unknown),
                })
                .collect(),
            CaptureModuleTarget => Self::arg_string(args, 1).map_or_else(bad_set, |n| {
                if authority_name(n) {
                    bad_set()
                } else {
                    val(0)
                        .into_iter()
                        .map(|a| match a {
                            Cap::Plain | Cap::Text(_) | Cap::Source(_) | Cap::Native(_) => {
                                Cap::Capture(Box::new(a), n.into())
                            }
                            _ => Cap::Unknown,
                        })
                        .collect()
                }
            }),
            CallValue | CallValueGeneric => self.call(f, val(0), &args[1..]),
            CallCapturedMethod => {
                let Some(n) = Self::arg_string(args, 2) else {
                    return bad_set();
                };
                // Actual position/keyword arrays all plain. Format's explicit
                // literal receiver checked by method(), encode no kwargs.
                let mut actual_args = Vec::new();
                for a in &args[3..] {
                    if let Operand::Array(xs) = a {
                        actual_args.extend(xs.iter().cloned());
                    } else {
                        return bad_set();
                    }
                }
                self.method(f, val(1), Some(val(0)), n, &actual_args)
            }
            DynNone | MakeUnbound => plain_set(),
            ModuleMetadata => {
                let Some(site) = self
                    .metadata
                    .values()
                    .find(|s| s.function == f && s.block == b && s.produce == i)
                else {
                    return bad_set();
                };
                let (_, owner) = self.p.modules.iter().nth(site.owner).unwrap();
                if Self::arg_string(args, 0) == Some(owner.name.as_str())
                    && Self::arg_string(args, 1) == Some(site.key.as_str())
                    && args.len() == 2
                {
                    one(Cap::Metadata(site.owner, site.key.clone()))
                } else {
                    bad_set()
                }
            }
            ModuleExecutionSourceWithCode => {
                let Some((id, func)) = self.p.functions.iter().nth(f) else {
                    return bad_set();
                };
                let [Operand::Global(source), Operand::Const(Constant::Null)] = args else {
                    return bad_set();
                };
                if func.module_state.is_some()
                    || !self.report.owners.iter().any(|o| o.init == f as u32)
                    || crate::source_provenance::for_function(&self.p.globals, id) != Some(*source)
                    || !matches!(&self.p.globals[*source].storage,GlobalStorage::CodeSource{entry,legacy_entry:Some(_),..} if *entry==id)
                {
                    return bad_set();
                }
                one(Cap::TraceSource(f))
            }
            TracePushWithOrigin => {
                let Some((_, func)) = self.p.functions.iter().nth(f) else {
                    return bad_set();
                };
                if args.len() != 3 || Self::arg_string(args, 0) != Some(func.source_file.as_str()) {
                    return bad_set();
                }
                let origin = val(2);
                if self.report.owners.iter().any(|o| o.init == f as u32) {
                    if Self::arg_string(args, 1) != Some("<module>")
                        || origin != one(Cap::TraceSource(f))
                    {
                        return if origin.is_empty() {
                            Caps::new()
                        } else {
                            bad_set()
                        };
                    }
                    plain_set()
                } else if Self::arg_string(args, 1) == Some(func.name.as_str())
                    && plain_value(&origin)
                {
                    plain_set()
                } else if origin.is_empty() {
                    Caps::new()
                } else {
                    bad_set()
                }
            }
            // Compiler traceback/bookkeeping arguments are not an authority
            // source. Treat their outputs as internal plain, not a value grant
            // to arbitrary runtime calls. Existing actual owner is mandatory.
            TracePush
            | TracePopTo
            | TraceLine
            | TraceAttach
            | TraceCheckDepth
            | TracebackReceive
            | TracebackHandled
            | HandlerEnter
            | HandlerEnterGuard
            | HandlerLeave
            | ModuleFile
            | FunctionModule
            | FunctionMetadata
            | FunctionDefaults
            | FunctionDefaultsUnobserved
            | CheckGlobalBound => plain_closure(args.iter().map(|o| self.value(f, o))),
            PrintTarget | WriteI64 | WriteF64 | WriteBool | WriteStr | WriteSep | WriteNewline
            | WriteObject | StrConcat | StrConcat3 | DynRichCompareValue | DynTruthy | DynToInt
            | DynToFloat | MakeException | WithCause | RaisePrepare | RaisePrepareExplicit
            | Reraise | ExceptionMatch | MakeList | MakeTuple | MakeDict | MakeSet | MakeSlice
            | GetItem | SetItem | Contains | Len | IsSame | ListAppend | ListExtend | IterStart
            | IterNextOk | IterValue | UnpackCheck | UnpackSequence | ArraySet | ArrayGet
            | FormatValue | TracebackOf => plain_closure(args.iter().map(|o| self.value(f, o))),
            _ => bad_set(),
        }
    }
    fn rhs(&self, f: usize, b: u32, i: usize, r: &Rvalue) -> Caps {
        let plain = |args: &[&Operand]| plain_closure(args.iter().map(|v| self.value(f, v)));
        match r {
            Rvalue::Use(v) | Rvalue::Box { value: v, .. } | Rvalue::Unbox { value: v, .. } => {
                self.value(f, v)
            }
            Rvalue::Binary { lhs, rhs, .. }
            | Rvalue::DynBinary { lhs, rhs, .. }
            | Rvalue::DynCompare { lhs, rhs, .. } => plain(&[lhs, rhs]),
            Rvalue::Unary { operand, .. }
            | Rvalue::DynUnary { operand, .. }
            | Rvalue::Cast { operand, .. } => plain(&[operand]),
            Rvalue::DynTruthy { value }
            | Rvalue::IsBoxedF64 { value }
            | Rvalue::IsBoxedI64 { value }
            | Rvalue::UnboxExactF64 { value }
            | Rvalue::UnboxExactI64 { value } => plain(&[value]),
            Rvalue::Call {
                callee: Callee::Fn(id),
                args,
            } => {
                if self.p.functions.iter().all(|(x, _)| x != *id) {
                    return bad_set();
                }
                plain_closure(args.iter().map(|o| self.value(f, o)))
            }
            Rvalue::Call {
                callee: Callee::Runtime(op),
                args,
            } => self.runtime(f, b, i, *op, args),
            Rvalue::CallWithArgs {
                callee,
                prefix,
                args,
            } => {
                if !matches!(
                    callee,
                    RuntimeFn::MakeTuple
                        | RuntimeFn::MakeList
                        | RuntimeFn::MakeDict
                        | RuntimeFn::MakeSet
                ) {
                    return bad_set();
                }
                plain_closure(prefix.iter().chain(args).map(|v| self.value(f, v)))
            }
            Rvalue::DynCallValue { callee, args } => self.call(f, self.value(f, callee), args),
            Rvalue::DynCallMethod {
                captured,
                obj,
                name,
                args,
            } => self.method(
                f,
                self.value(f, obj),
                captured.as_ref().map(|v| self.value(f, v)),
                name,
                args,
            ),
            Rvalue::MakeFunction {
                instance_context: None,
                func,
                env,
                defaults,
            } => {
                if !env.is_empty() || self.p.functions.iter().all(|(id, _)| id != *func) {
                    return bad_set();
                }
                plain_closure(defaults.iter().map(|v| self.value(f, v)))
            }
            Rvalue::CatchException => plain_set(),
            _ => bad_set(),
        }
    }
    fn converged(&mut self) -> Result<usize> {
        for round in 1..=128 {
            let mut changed = false;
            for (fid, func) in self.p.functions.iter() {
                let f = fid.into_raw().into_u32() as usize;
                for (bid, block) in func.body.blocks.iter() {
                    let b = bid.into_raw().into_u32();
                    for (i, s) in block.stmts.iter().enumerate() {
                        match s {
                            Statement::Assign { dest, value } => {
                                let v = self.rhs(f, b, i, value);
                                changed |= merge_cap(&mut self.locals[f][index_local(*dest)], v);
                            }
                            Statement::SetGlobal { dest, value }
                                if !matches!(value, Operand::Const(Constant::Null)) =>
                            {
                                let v = self.value(f, value);
                                changed |= merge_cap(
                                    &mut self.globals[dest.into_raw().into_u32() as usize],
                                    v,
                                );
                            }
                            _ => {}
                        }
                    }
                }
            }
            if !changed {
                return Ok(round);
            }
        }
        bail!("source authority universe fixed point budget")
    }
    fn findings(&self) -> Vec<String> {
        let mut failures = Vec::new();
        if self.metadata.len() != 4 * self.p.modules.len() {
            failures.push(format!(
                "actual compiler metadata prelude not certified {:?}",
                self.metadata_error
            ));
        }
        for (fid, func) in self.p.functions.iter() {
            let f = fid.into_raw().into_u32() as usize;
            if func.env.is_some() || func.module_state.is_some() {
                failures.push(format!(
                    "fn={f} external closure/state assumption not certified"
                ));
            }
            for (bid, block) in func.body.blocks.iter() {
                let b = bid.into_raw().into_u32();
                for (i, s) in block.stmts.iter().enumerate() {
                    match s {
                        Statement::Assign { value, .. } | Statement::Eval(value) => {
                            let cap = self.rhs(f, b, i, value);
                            if cap.iter().any(|a| matches!(a, Cap::TraceSource(_)))
                                && !matches!(
                                    value,
                                    Rvalue::Call {
                                        callee: Callee::Runtime(
                                            RuntimeFn::ModuleExecutionSourceWithCode
                                        ),
                                        ..
                                    }
                                )
                            {
                                failures.push(format!("fn={f} bb={b} site={i} trace source moved outside actual producer"));
                            }
                            if cap.iter().any(|a| matches!(a, Cap::Metadata(_, _)))
                                && !matches!(
                                    value,
                                    Rvalue::Call {
                                        callee: Callee::Runtime(RuntimeFn::ModuleMetadata),
                                        ..
                                    }
                                )
                            {
                                failures.push(format!("fn={f} bb={b} site={i} metadata capability outside actual prelude producer"));
                            }
                            if cap.contains(&Cap::Unknown) {
                                failures.push(format!("fn={f} bb={b} site={i} {value:?}"));
                            } else if cap.is_empty()
                                && !matches!(value,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::ImportAttr|RuntimeFn::ImportModule),..} if self.report.sites.iter().any(|s|s.function==f as u32&&s.block==b&&s.statement==i&&matches!(s.target,Target::Unknown)&&s.module.split('.').next().is_some_and(|x|self.absent.contains(x))))
                            {
                                failures.push(format!(
                                    "fn={f} bb={b} site={i} unproved normal value {value:?}"
                                ));
                            }
                            if matches!(s, Statement::Eval(_))
                                && !cap.is_empty()
                                && !plain_value(&cap)
                            {
                                failures.push(format!(
                                    "fn={f} bb={b} site={i} unexpected discarded authority {cap:?}"
                                ));
                            }
                        }
                        Statement::SetField { .. } => {
                            failures.push(format!("fn={f} bb={b} site={i} unknown field write"))
                        }
                        Statement::SetGlobal { dest, value } => {
                            let cap = self.value(f, value);
                            if let Some(site) = self.metadata.get(dest) {
                                let exact_store = f == site.function
                                    && b == site.block
                                    && i == site.store
                                    && *dest == site.slot
                                    && *value == Operand::Local(site.local)
                                    && cap == one(Cap::Metadata(site.owner, site.key.clone()));
                                let initial_null=f==site.function&&b==site.block&&i<site.produce&&*value==Operand::Const(Constant::Null)
                                    &&block.stmts[..site.produce].iter().filter(|s|matches!(s,Statement::SetGlobal{dest:g,..} if g==dest)).count()==1;
                                if !exact_store && !initial_null {
                                    failures.push(format!("fn={f} bb={b} site={i} metadata slot rewrite/escape {} {cap:?}",site.key));
                                }
                            } else if cap.iter().any(|a| {
                                !matches!(
                                    a,
                                    Cap::Plain | Cap::Text(_) | Cap::Source(_) | Cap::Native(_)
                                )
                            }) {
                                failures.push(format!("fn={f} bb={b} site={i} invalid authority global {dest:?} {cap:?}"));
                            }
                        }
                        _ => {}
                    }
                }
                let tested = match &block.terminator {
                    crate::Terminator::Return(Some(a))
                    | crate::Terminator::Branch { cond: a, .. } => vec![a],
                    crate::Terminator::Raise { value, cause } => {
                        value.iter().chain(cause.iter()).collect()
                    }
                    crate::Terminator::Suspend { .. } => {
                        failures.push(format!("fn={f} bb={b} generator suspension unknown"));
                        vec![]
                    }
                    _ => vec![],
                };
                for a in tested {
                    let v = self.value(f, a);
                    if !plain_value(&v) {
                        failures.push(format!(
                            "fn={f} bb={b} authority escape or unproved return/branch/raise {v:?}"
                        ));
                    }
                }
            }
        }
        failures
    }
}
