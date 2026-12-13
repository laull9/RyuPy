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
            anyhow::ensure!(pair_path(&p.functions[dst.init], &site.target, &site.source, &site.keys,
                if idx == 0 { &stars } else { &[] }), "ordered fromlist flow mismatch in {}", site.target);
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
