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
            let code = ryupy_mir::source_provenance::for_function(&p.globals, dst.init)
                .ok_or_else(|| anyhow::anyhow!("pair code source missing at site {idx}"))?;
            // 重读已批准、同文件的 issuer 后缀；只作比对，不由绑定表生成代码。
            let suffix = if idx == 0 { Vec::new() } else {
                src.parsed.module.body[1..].iter().map(pair_literal)
                    .collect::<Option<Vec<_>>>()
                    .ok_or_else(|| anyhow::anyhow!("pair unsupported literal at site {idx}"))?
            };
            if let Err(reason) = pair_path(&p.functions[dst.init], code, &site.target, &site.source,
                &site.keys, if idx == 0 { &stars } else { &[] }, &suffix)
            {
                #[cfg(test)]
                for (n, s) in sites.iter().enumerate() {
                    if let Some((_, module)) = p.modules.iter().find(|(_, m)| m.name == s.target) {
                        pair_ir(n, &p.functions[module.init], &s.keys);
                    }
                }
                anyhow::bail!("ordered fromlist flow mismatch at site {idx}: {reason}");
            }
        }
        Ok(())
    }
}

// 已批准的字面量进一步收窄：None 表示新空列表；整数须无损装入 i64。
pub(crate) fn pair_literal(s: &ryupy_syntax::ast::Stmt) -> Option<(&str, Option<i64>)> {
    use ryupy_syntax::ast::{Stmt, Expr, Number};
    let Stmt::Assign(a) = s else { return None };
    let [Expr::Name(name)] = a.targets.as_slice() else { return None };
    let value = match &*a.value {
        Expr::List(l) if l.elts.is_empty() => None,
        Expr::NumberLiteral(n) => {
            let Number::Int(i) = &n.value else { return None };
            Some(i.as_i64()?)
        }
        _ => return None,
    };
    Some((name.id.as_str(), value))
}

pub(crate) fn pair_path(f: &ryupy_mir::Function, code: ryupy_mir::GlobalId, target: &str,
    src: &str, names: &[String; 2], stars: &[&str], suffix: &[(&str, Option<i64>)])
    -> Result<(), &'static str>
{
    use ryupy_mir::{Statement as S, RuntimeFn as F, Rvalue as R, Callee, Constant as K,
        Operand as O, MirType as Ty, Terminator as T};
    let state = f.module_state.ok_or("state")?;
    if !f.body.regions.is_empty() || f.body.blocks.len() != 2 || f.params.as_slice() != [state]
        || !matches!(f.module_state_source, Some(ryupy_mir::InstanceStateSource::ModuleEntryParameter))
    { return Err("entry"); }
    let mut blocks = f.body.blocks.iter();
    let (b0, entry) = blocks.next().ok_or("entry block")?;
    let (b1, exit) = blocks.next().ok_or("exit block")?;
    if f.body.entry != b0 || entry.terminator != T::Goto(b1) || exit.terminator != T::Return(None) {
        return Err("control edges");
    }
    // 按实际槽分配顺序消耗一次；不允许错型、复用或覆盖先前的 depth/state/值。
    let mut slots = f.body.locals.iter();
    let mut fresh = |ty: Ty| slots.next().filter(|(_, d)| !d.is_cell && d.ty == ty)
        .map(|(l, _)| l).ok_or("local type");
    if fresh(Ty::Dynamic)? != state { return Err("state slot"); }
    let mut it = entry.stmts.iter();
    let Some(S::Assign { dest: origin, value: R::Call {
        callee: Callee::Runtime(F::ModuleExecutionSourceWithCode), args } }) = it.next()
        else { return Err("source op") };
    if *origin != fresh(Ty::Dynamic)? || args.as_slice() != [O::Global(code), O::Local(state)] {
        return Err("source operands");
    }
    let Some(S::Assign { dest: depth, value: R::Call {
        callee: Callee::Runtime(F::TracePushWithOrigin), args } }) = it.next()
        else { return Err("push op") };
    if *depth != fresh(Ty::I64)? || !matches!(args.as_slice(),
        [O::Const(K::Str(file)), O::Const(K::Str(name)), O::Local(from)]
        if file == &f.source_file && name == "<module>" && from == origin)
    { return Err("push operands"); }
    if !matches!(exit.stmts.as_slice(), [S::Eval(R::Call {
        callee: Callee::Runtime(F::TracePopTo), args })] if args.as_slice() == [O::Local(*depth)])
    { return Err("pop"); }
    let (_, raw) = src.rsplit_once('.').ok_or("source name")?;
    if !matches!(it.next(), Some(S::Line(_))) { return Err("import line"); }
    let Some(S::Assign { dest: tmp, value: R::Call {
        callee:Callee::Runtime(F::InstanceRelativeImport), args } }) = it.next() else { return Err("import op") };
    if *tmp != fresh(Ty::Dynamic)? || *tmp == state || !matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(name)), O::Const(K::I64(1)), O::Array(keys)]
        if *st == state && name == raw && matches!(keys.as_slice(),
            [O::Const(K::Str(a)), O::Const(K::Str(b))] if a == &names[0] && b == &names[1])) { return Err("import operands"); }
    for key in names {
        let Some(S::Assign { dest:v, value:R::Call {
            callee:Callee::Runtime(F::InstanceRelativeImportAttr), args } }) = it.next() else { return Err("attribute op") };
        if *v != fresh(Ty::Dynamic)? || *v == state || v == tmp || !matches!(args.as_slice(),
            [O::Local(st), O::Local(t), O::Const(K::Str(k))] if *st == state && t == tmp && k == key)
        { return Err("attribute operands"); }
        let Some(S::Eval(R::Call { callee:Callee::Runtime(F::InstanceStoreName), args })) = it.next() else { return Err("store op") };
        if !matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(k)), O::Local(item)]
            if *st == state && k == key && item == v) { return Err("store operands"); }
    }
    for expected in stars {
        if !matches!(it.next(), Some(S::Line(_))) { return Err("star line"); }
        let Some(S::Eval(R::Call { callee:Callee::Runtime(F::InstanceImportOrderedStar), args })) = it.next()
            else { return Err("star op") };
        if !matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(owner)), O::Const(K::Str(child))]
            if *st == state && owner == target && child == *expected) { return Err("star operands"); }
    }
    for &(name, value) in suffix {
        if !matches!(it.next(), Some(S::Line(_))) { return Err("literal line"); }
        let Some(S::Assign { dest, value: rhs }) = it.next() else { return Err("literal assign") };
        if *dest != fresh(Ty::Dynamic)? { return Err("literal slot"); }
        match (value, rhs) {
            (None, R::CallWithArgs { callee: F::MakeList, prefix, args })
                if prefix.is_empty() && args.is_empty() => {}
            (Some(integer), R::Box { from: Ty::I64, value: O::Const(K::I64(actual)) })
                if integer == *actual => {}
            _ => return Err("literal value"),
        }
        if !matches!(it.next(), Some(S::Eval(R::Call { callee: Callee::Runtime(F::InstanceStoreName), args }))
            if matches!(args.as_slice(), [O::Local(st), O::Const(K::Str(k)), O::Local(item)]
                if *st == state && k == name && item == dest))
        { return Err("literal store"); }
    }
    if it.next().is_some() || slots.next().is_some() { return Err("trailing"); }
    Ok(())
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
                R::CallWithArgs { callee: F::MakeList, prefix, args } =>
                    format!("MakeList(prefix={},args={})", prefix.len(), args.len()),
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
