// 在现有真实 link/export 验收之后核对同一 import 临时量、两次实读、即时写入和原序暖星。
// 不签发后续父回读，也不假称已认证后续优化/PE 任意改写。
impl Plans {
    pub(crate) fn verify_pairs(&self, p: &ryupy_mir::LinkedProgram, sources: &[SourceModule]) -> anyhow::Result<()> {
        let Some(sites) = &self.pair else { return Ok(()) };
        anyhow::ensure!(p.external_provider.is_none() && p.ordered_parent_read.is_none()
            && p.optional_sources.is_none() && p.candidate_modules.is_empty()
            && sources.len() == 4 && p.modules.iter().count() == 4);
        for (idx, site) in sites.iter().enumerate() {
            let src = sources.iter().find(|s| s.parsed.file == site.span.file).unwrap();
            anyhow::ensure!(src.name == site.target &&
                matches!(src.parsed.module.body.first(), Some(ryupy_syntax::ast::Stmt::ImportFrom(n))
                    if n.range == site.span.range));
            let (_, dst) = p.modules.iter().find(|(_, m)| m.name == site.target).unwrap();
            anyhow::ensure!(dst.file == src.file && dst.instance_capabilities == p.functions[dst.init].instance_capabilities);
            let stars = [&sites[1].source[..], &sites[0].source[..]];
            let accepted = pair_path(&p.functions[dst.init], &site.target, &site.source, &site.keys,
                if idx == 0 { &stars } else { &[] });
            #[cfg(test)]
            if !accepted {
                for (n, s) in sites.iter().enumerate() {
                    if let Some((_, module)) = p.modules.iter().find(|(_, m)| m.name == s.target) {
                        pair_ir(n, &p.functions[module.init], &s.keys);
                    }
                }
            }
            anyhow::ensure!(accepted, "ordered fromlist flow mismatch at site {idx}");
        }
        Ok(())
    }
}

pub(crate) fn pair_path(f: &ryupy_mir::Function, target: &str, src: &str, names: &[String;2], stars: &[&str]) -> bool {
    use ryupy_mir::{Statement as S, RuntimeFn as F, Rvalue as R, Callee, Constant as K, Operand as O};
    let Some(state) = f.module_state else { return false };
    if !f.body.regions.is_empty() || f.body.blocks.iter().count() != 1
        || !matches!(f.module_state_source, Some(ryupy_mir::InstanceStateSource::ModuleEntryParameter))
    { return false; }
    let Some((_, raw)) = src.rsplit_once('.') else { return false };
    let mut it = f.body.blocks[f.body.entry].stmts.iter().filter(|s| !matches!(s,S::Line(_))).peekable();
    while matches!(it.peek(), Some(S::Assign { value: R::Call {
            callee:Callee::Runtime(F::ModuleExecutionSourceWithCode | F::TracePushWithOrigin), .. }, .. })) { it.next(); }
    let Some(S::Assign { dest: tmp, value: R::Call {
        callee:Callee::Runtime(F::InstanceRelativeImport), args } }) = it.next() else { return false };
    if *tmp == state || !matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(name)), O::Const(K::I64(1)), O::Array(keys)]
        if *st == state && name == raw && matches!(keys.as_slice(),
            [O::Const(K::Str(a)), O::Const(K::Str(b))] if a == &names[0] && b == &names[1])) { return false; }
    for key in names {
        let Some(S::Assign { dest:v, value:R::Call {
            callee:Callee::Runtime(F::InstanceRelativeImportAttr), args } }) = it.next() else { return false };
        if *v == state || v == tmp || !matches!(args.as_slice(),
            [O::Local(st), O::Local(t), O::Const(K::Str(k))] if *st == state && t == tmp && k == key)
        { return false; }
        let Some(S::Eval(R::Call { callee:Callee::Runtime(F::InstanceStoreName), args })) = it.next() else { return false };
        if !matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(k)), O::Local(item)]
            if *st == state && k == key && item == v) { return false; }
    }
    for expected in stars {
        let Some(S::Eval(R::Call { callee:Callee::Runtime(F::InstanceImportOrderedStar), args })) = it.next()
            else { return false };
        if !matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(owner)), O::Const(K::Str(child))]
            if *st == state && owner == target && child == *expected) { return false; }
    }
    // 后续字面量初始化不属于导入对，拒绝再出现相对来源或星号操作。
    !it.any(|s| matches!(s, S::Assign { value:R::Call {callee:Callee::Runtime(
        F::InstanceRelativeImport | F::InstanceRelativeImportAttr), ..}, .. } |
        S::Eval(R::Call {callee:Callee::Runtime(F::InstanceImportOrderedStar), ..})))
}

// 仅测试失败后读取两个实际初始化器。只列静态标签与编号，绝不格式化任意 MIR 载荷。
#[cfg(test)]
fn pair_ir(site: usize, f: &ryupy_mir::Function, keys: &[String; 2]) {
    use ryupy_mir::{Callee, Constant as K, InstanceStateSource as Source, MirType as Ty,
        Operand as O, RuntimeFn as F, Rvalue as R, Statement as S, Terminator as T};
    fn ty(t: &Ty) -> &'static str {
        match t {
            Ty::I64 => "I64", Ty::F64 => "F64", Ty::V128F64 => "V128F64", Ty::Bool => "Bool",
            Ty::Str => "Str", Ty::Unit => "Unit", Ty::Class(_) => "Class", Ty::Dynamic => "Dynamic",
        }
    }
    fn items(xs: &[O], keys: &[String; 2], nested: bool) -> String {
        let mut out = xs.iter().take(4).map(|v| arg(v, keys, nested)).collect::<Vec<_>>();
        if xs.len() > 4 { out.push("truncated".into()); }
        out.join(",")
    }
    fn arg(v: &O, keys: &[String; 2], nested: bool) -> String {
        match v {
            O::Local(id) => format!("L{}", id.into_raw().into_u32()),
            O::Global(_) => "global".into(),
            O::Array(_) if nested => "[truncated]".into(),
            O::Array(a) => format!("[{}]", items(a, keys, true)),
            O::Const(c) => match c {
                K::Str(s) if s == &keys[0] => "key0",
                K::Str(s) if s == &keys[1] => "key1",
                K::Str(_) => "str", K::Unicode(_) => "unicode", K::I64(_) => "i64",
                K::BigInt(_) => "bigint", K::F64(_) => "f64", K::Bool(_) => "bool",
                K::Null => "null", K::None => "None",
            }.into(),
        }
    }
    let id = |x: ryupy_mir::LocalId| x.into_raw().into_u32();
    let origin = match f.module_state_source {
        Some(Source::ModuleEntryParameter) => "ModuleEntryParameter",
        Some(Source::FunctionParameter) => "FunctionParameter",
        Some(Source::StockThinLease) => "StockThinLease",
        Some(Source::GeneratorFrame { .. }) => "GeneratorFrame",
        None => "None",
    };
    let state = f.module_state.map_or_else(|| "None".to_string(), |l| format!("L{}", id(l)));
    println!("PAIR-IR site={site} entry=B{} blocks={} regions={} state={state} origin={origin}",
        f.body.entry.into_raw().into_u32(), f.body.blocks.len(), f.body.regions.len());
    for (l, decl) in f.body.locals.iter().take(24) {
        println!("PAIR-IR L{} {}", id(l), ty(&decl.ty));
    }
    if f.body.locals.len() > 24 { println!("PAIR-IR locals truncated"); }
    for (bb, block) in f.body.blocks.iter().take(4) {
        let b = bb.into_raw().into_u32();
        for (n, stmt) in block.stmts.iter().take(24).enumerate() {
            let (dst, value) = match stmt {
                S::Line(_) => continue,
                S::Assign { dest, value } => (format!("L{} =", id(*dest)), value),
                S::Eval(v) => ("eval".into(), v),
                _ => {
                    println!("PAIR-IR B{b}:{n} unknown-stmt");
                    continue;
                }
            };
            let op = match value {
                R::Call { callee: Callee::Runtime(op), args } => {
                    let tag = match op {
                        F::InstanceExecutionSource => "InstanceExecutionSource",
                        F::ModuleExecutionSource => "ModuleExecutionSource",
                        F::ModuleExecutionSourceWithCode => "ModuleExecutionSourceWithCode",
                        F::TracePush => "TracePush",
                        F::TracePushWithOrigin => "TracePushWithOrigin",
                        F::TracePopTo => "TracePopTo",
                        F::InstanceRelativeImport => "InstanceRelativeImport",
                        F::InstanceRelativeImportAttr => "InstanceRelativeImportAttr",
                        F::InstanceStoreName => "InstanceStoreName",
                        F::InstanceImportOrderedStar => "InstanceImportOrderedStar",
                        _ => {
                            println!("PAIR-IR B{b}:{n} {dst} unknown-runtime");
                            continue;
                        }
                    };
                    format!("{}({})", tag, items(args, keys, false))
                }
                R::Use(v) => format!("Use({})", arg(v, keys, false)),
                R::Box { value, from } => format!("Box({},{})", ty(from), arg(value, keys, false)),
                R::Unbox { value, to } => format!("Unbox({},{})", ty(to), arg(value, keys, false)),
                _ => "unknown".into(),
            };
            println!("PAIR-IR B{b}:{n} {dst} {op}");
        }
        if block.stmts.len() > 24 { println!("PAIR-IR B{b} stmts truncated"); }
        let end = match &block.terminator {
            T::Goto(to) => format!("Goto B{}", to.into_raw().into_u32()),
            T::Return(None) => "Return(None)".into(),
            T::Return(Some(v)) => format!("Return({})", arg(v, keys, false)),
            T::Branch {then_, else_, ..} => format!("Branch B{} B{}", then_.into_raw().into_u32(), else_.into_raw().into_u32()),
            T::Raise {..} => "Raise".into(), T::Suspend {..} => "Suspend".into(),
            T::Unreachable => "Unreachable".into(),
        };
        println!("PAIR-IR B{b} -> {end}");
    }
    if f.body.blocks.len() > 4 { println!("PAIR-IR blocks truncated"); }
}
