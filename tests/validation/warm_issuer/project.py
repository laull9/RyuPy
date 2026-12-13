"""只在新建的、已锁定的 git archive 副本中投影；不接入产品入口。"""
import os
import hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
assert __debug__ and (ROOT/'Cargo.lock').is_file()
assert not (ROOT/'.git').exists() and ROOT != HERE.parents[2]
assert ROOT == Path(os.environ['WARM_ARCHIVE']).resolve() and ROOT.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
files={}
def load(key):
    if key not in files: files[key]=Path(key).read_text()
    return files[key]
def put(key,pre,post,n=1):
    before=load(key)
    assert before.count(pre)==n, (key,pre,before.count(pre),n)
    files[key]=before.replace(pre,post)
h='crates/ryupy-hir/src/'
d='crates/ryupy-driver/src/'
m='crates/ryupy-mir/src/'
c='crates/ryupy-codegen-cil/src/'
p='crates/ryupy-base/src/instance_capabilities.rs'
put(p,'    BeforeIssuerStar,','    BeforeIssuerStar,\n    WarmIssuer(crate::Span),')
p=h+'legacy_star.rs'
put(p,'ordered_with_publication, prove_ordered_sites','ordered_with_publication, prove_ordered_sites, prove_receiver_sites')
put(p,'instance::register(info, leaves','instance::register(parsed, info, leaves')
p=h+'legacy_star/instance.rs'
put(p,'fn register(info:', 'fn register(parsed: &ParsedModule, info:')
put(p,'    if !info.instance_capabilities.package_globals || info.package != info.name {','''    if let ryupy_base::StableStarRole::OrderedLeaf(1) = info.instance_capabilities.stable_star {
        // 不借用同来源在父模块中的资格。另验真实接收模块、相对星号及本站点的唯一位置。
        let mut imports = edges(parsed, &info.package);
        if let Some((range, source)) = imports.next()
            && imports.next().is_none()
            && leaves.len() == 1
            && let Some(plan) = leaves.get(&source)
            && let Some((receiver, issued, role)) = &plan.instance
            && *role == info.instance_capabilities.stable_star
            && *issued == range && receiver == &info.name
            && parsed.module.body.get(1).is_some_and(|s| matches!(s,
                ast::Stmt::ImportFrom(f) if f.level == 1 && f.range == range))
        {
            globals.star_imports.insert(range, plan.clone());
        }
        return;
    }
    if !info.instance_capabilities.package_globals || info.package != info.name {''')
p=h+'legacy_star/ordered.rs'
put(p,') -> Option<(Leaves, Option<PublicationSite>)> {',''') -> Option<(Leaves, Option<PublicationSite>)> {
    let (outer, site, nested) = prove_receiver_sites(package, owner, peers, member)?;
    nested.is_empty().then_some((outer, site))
}

// 仅同一批图上两个实际文件。父包、读者各自保留完全独立的语句证明。
pub fn prove_receiver_sites(
    package: &ParsedModule,
    owner: &str,
    peers: &[(&str, &ParsedModule)],
    member: Option<&str>,
) -> Option<(Leaves, Option<PublicationSite>, Leaves)> {
    let mut nested = Leaves::new();''')
put(p,'''        direct_source(
            leaf,
            &reserved,
            if issuer { member } else { None },
            if reader { member } else { None },
        )?;''','''        if reader && super::edges(leaf, owner).next().is_some() {
            if peers.len() != 2 || publication != Some(PublicationSite::BeforeIssuerStar)
                || package.module.body.len() != 3
                || package.file == leaf.file || package.file == peers[0].1.file
                || leaf.file == peers[0].1.file
            {
                return None;
            }
            let key = member?;
            let (first, basis) = peers[0];
            // 读者只允许原序回读、同来源暖星号，以及可选的一次无冲突私键别名。
            let [read, star, rest @ ..] = leaf.module.body.as_slice() else { return None };
            require_named(read, None, key)?;
            require_named(star, Some(first.rsplit_once('.')?.1), "*")?;
            let ast::Stmt::ImportFrom(s) = star else { return None };
            let mut taken = reserved.clone();
            for stmt in &basis.module.body {
                let ast::Stmt::Assign(a) = stmt else { return None };
                let [ast::Expr::Name(n)] = &a.targets[..] else { return None };
                taken.insert(n.id.as_str());
            }
            if !rest.is_empty() {
                let [ast::Stmt::Assign(a)] = rest else { return None };
                let [ast::Expr::Name(n)] = &a.targets[..] else { return None };
                if !allowed(n.id.as_str()) || taken.contains(n.id.as_str())
                    || !matches!(&*a.value, ast::Expr::Name(v) if v.id.as_str() == key)
                {
                    return None;
                }
            }
            publication = Some(PublicationSite::WarmIssuer(ryupy_base::Span::new(leaf.file, s.range)));
            nested.insert(first.to_owned(), StarExports {
                instance: Some((source.to_owned(), s.range, StableStarRole::OrderedLeaf(i))),
                direct: Default::default(),
                facade: false,
                explicit: false,
                names: Vec::new(),
            });
        } else {
            direct_source(
                leaf,
                &reserved,
                if issuer { member } else { None },
                if reader { member } else { None },
            )?;
        }''')
put(p,'then_some((leaves, publication))','then_some((leaves, publication, nested))')
p=d+'legacy_star.rs'
put(p,'    leaves: Leaves,','    reader: Option<(String, ryupy_base::FileId, Leaves)>,\n    leaves: Leaves,')
put(p,'    pub(crate) fn for_module','''    pub(crate) fn for_source(&self, module: &SourceModule) -> &Leaves {
        if let Some((receiver, file, map)) = &self.reader
            && *receiver == module.name && *file == module.parsed.file
        {
            return map;
        }
        self.for_module(&module.name)
    }

    pub(crate) fn for_module''')
put(p,'        publication: None,','        publication: None,\n        reader: None,')
put(d+'linked_compile.rs','stars.for_module(&module.name)','stars.for_source(module)')
p=d+'legacy_star/instance.rs'
put(p,'            publication: None,','            publication: None,\n            reader: None,')
put(p,'let (leaves, site) =\n        ryupy_hir::legacy_star::prove_ordered_sites','let (leaves, site, nested) =\n        ryupy_hir::legacy_star::prove_receiver_sites')
put(p,'Some(ryupy_base::PublicationSite::BeforeIssuerStar)','Some(ryupy_base::PublicationSite::BeforeIssuerStar | ryupy_base::PublicationSite::WarmIssuer(_))')
put(p,'        publication: match (member, site) {','''        reader: match site {
            Some(ryupy_base::PublicationSite::WarmIssuer(span)) if nested.len() == 1 =>
                Some((peers.last()?.0.to_owned(), span.file, nested)),
            _ if nested.is_empty() => None,
            _ => return None,
        },
        publication: match (member, site) {''')

put(m+'runtime_fn.rs','    InstanceImportOrderedStar,','    InstanceImportOrderedStar,\n    InstanceImportWarmIssuer(ryupy_base::Span),')
put(m+'build_stmts.rs','''                                    ryupy_base::StableStarRole::Owner => {''','''                                    ryupy_base::StableStarRole::OrderedLeaf(1) => {
                                        RuntimeFn::InstanceImportWarmIssuer(ryupy_base::Span::new(
                                            self.hir.file, stmt.range,
                                        ))
                                    }
                                    ryupy_base::StableStarRole::Owner => {''')
for path in ['fixed_runtime_abi.rs','inspect_instance_contract.rs','validate_exports.rs','validate_instance_module.rs']:
    put(m+path,'| RuntimeFn::InstancePublishOrderedName','| RuntimeFn::InstanceImportWarmIssuer(_)\n                        | RuntimeFn::InstancePublishOrderedName')
p=m+'validate_instance_module.rs'
put(p,'                    if let Rvalue::Call {\n                        callee:\n                            Callee::Runtime(\n                                op @ (RuntimeFn::InstanceImportStar', '''                    if let Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportWarmIssuer(_)), args,
                    } = value
                        && (id != program.entry
                            || caps.stable_star != ryupy_base::StableStarRole::OrderedLeaf(1)
                            || !matches!(function.module_state_source,
                                Some(InstanceStateSource::ModuleEntryParameter))
                            || !matches!(stmt, Statement::Eval(_))
                            || !matches!(args.as_slice(), [
                                Operand::Local(state), Operand::Const(Constant::Str(reader)),
                                Operand::Const(Constant::Str(issuer))
                            ] if Some(*state) == function.module_state && reader != issuer
                                && reader.rsplit_once('.').map(|(p, _)| p).is_some_and(|p|
                                    issuer.rsplit_once('.').is_some_and(|(q, _)| p == q))))
                    {
                        errors.push("暖读者没有对应的模块入口".into());
                    }
                    if let Rvalue::Call {
                        callee:
                            Callee::Runtime(
                                op @ (RuntimeFn::InstanceImportStar''')
p=m+'validate_ordered_star.rs'
put(p,'    let named_first =\n        proof.is_some_and(|e| e.site == ryupy_base::PublicationSite::BeforeIssuerStar);','''    let warm = proof.and_then(|e| match e.site {
        ryupy_base::PublicationSite::WarmIssuer(span) => Some(span),
        _ => None,
    });
    let named_first = warm.is_some()
        || proof.is_some_and(|e| e.site == ryupy_base::PublicationSite::BeforeIssuerStar);
    let mut transfers = 0;''')
put(p,'                        RuntimeFn::InstanceImportOrderedStar => {','''                        RuntimeFn::InstanceImportWarmIssuer(span) => {
                            let Some(edge) = proof else { return false };
                            let lookup = |id| program.modules.iter()
                                .find_map(|(mid, m)| (mid == id).then_some(m));
                            let (Some(dest), Some(src)) = (lookup(edge.reader), lookup(edge.issuer))
                                else { return false };
                            if Some(*span) != warm || id != dest.init
                                || f.instance_capabilities != dest.instance_capabilities
                                || !matches!(f.module_state_source, Some(InstanceStateSource::ModuleEntryParameter))
                                || !matches!(stmt, Statement::Eval(_))
                                || !matches!(args.as_slice(), [Operand::Local(state),
                                    Operand::Const(Constant::Str(reader)), Operand::Const(Constant::Str(issuer))]
                                    if Some(*state) == f.module_state && *reader == dest.name && *issuer == src.name)
                            {
                                return false;
                            }
                            transfers += 1;
                        }
                        RuntimeFn::InstanceImportOrderedStar => {''')
put(p,'            || (edge.site == ryupy_base::PublicationSite::BeforeIssuerStar','''            || transfers != usize::from(warm.is_some())
            || (warm.is_some() && count != 2)
            || (named_first''')
put(p,'!reader_path(program, reader.init)','!reader_path(program, reader.init, warm.is_some())')
put(p,'ryupy_base::PublicationSite::BeforeIssuerStar => count - 2,','''ryupy_base::PublicationSite::BeforeIssuerStar
                    | ryupy_base::PublicationSite::WarmIssuer(_) => count - 2,''')
put(p,'reader: crate::FnId) -> bool','reader: crate::FnId, warm: bool) -> bool')
put(p,'    let mut read = false;','    let mut read = false;\n    let mut seen_warm = false;')
put(p,'''        for stmt in &b.stmts {
            if let Statement::Eval''','''        for stmt in &b.stmts {
            if warm && !seen_warm {
                match stmt {
                    Statement::Line(_) => continue,
                    Statement::Assign { value: Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::ModuleExecutionSourceWithCode
                            | RuntimeFn::TracePushWithOrigin), ..
                    }, .. } if !read && block == init.body.entry => continue,
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceReadOrderedParent), ..
                    }) if !read => read = true,
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceImportWarmIssuer(_)), ..
                    }) if read => seen_warm = true,
                    _ => return false,
                }
                continue;
            }
            if let Statement::Eval''')
put(p,'return read && seen.len()', 'return read && seen_warm == warm && seen.len()')
p=c+'instance_refs.rs'
put(p,'    pub read_parent: Option<MethodRefIndex>,','    pub read_parent: Option<MethodRefIndex>,\n    pub warm_issuer: Option<MethodRefIndex>,')
put(p,'            read_parent: None,','            read_parent: None,\n            warm_issuer: None,')
put(p,'                        ryupy_base::PublicationSite::BeforeIssuerStar =>','''                        ryupy_base::PublicationSite::WarmIssuer(_) => {
                            refs.warm_issuer = Some(res.push_method_reference(method_ref! { static void @instances::ImportWarmIssuer(object, string, string) }));
                            res.push_method_reference(method_ref! { static void @instances::BindWarmIssuer(string, string) })
                        }
                        ryupy_base::PublicationSite::BeforeIssuerStar =>''')
put(c+'stackify_runtime.rs','        RuntimeFn::InstanceImportOrderedStar =>','''        RuntimeFn::InstanceImportWarmIssuer(_) => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .warm_issuer.expect("validated warm peer star"),
        )),
        RuntimeFn::InstanceImportOrderedStar =>''')
p=d+'instance_module_tests.rs'
put(p,'        match site {\n            AfterIssuerStar => {','''        match site {
            ryupy_base::PublicationSite::WarmIssuer(_) => unreachable!(),
            AfterIssuerStar => {''')
put(p,'        BeforeIssuerStar => AfterIssuerStar,','''        ryupy_base::PublicationSite::WarmIssuer(_) => unreachable!(),
        BeforeIssuerStar => AfterIssuerStar,''')


put(m+'validate_ordered_star.rs', '''            Terminator::Goto(to) => block = *to,
            Terminator::Return(None) => return read''','''            Terminator::Goto(_) if warm && read && !seen_warm => return false,
            Terminator::Goto(to) => block = *to,
            Terminator::Return(None) => return read''')

files[p]+='\ninclude!("warm_receiver_tests.rs");\n'
files[d+'warm_receiver_tests.rs']=(HERE/'warm_receiver_tests.rs').read_text()
b='runtime/RyuPy.Runtime/'
p=b+'PyOrderedInstanceStar.cs'
put(p,'        internal bool Consumed;', '        internal bool Consumed;\n        internal bool WarmTransferred;')
p=b+'PyOrderedParent.cs'
put(p,'string Key, bool NamedFirst);', 'string Key, bool NamedFirst, bool WarmIssuer);')
put(p,'string key, bool namedFirst)', 'string key, bool namedFirst, bool warmIssuer = false)')
put(p,'plan[^1], key, namedFirst);', 'plan[^1], key, namedFirst, warmIssuer);')
put(p,'if (!c.Consumed || c.Failed)', 'if (!c.Consumed || c.Failed || e.WarmIssuer != c.WarmTransferred)')
files[b+'PyWarmIssuer.cs']=(HERE/'PyWarmIssuer.cs').read_text()

# 各个位置必须满足完整前像、后像、行内锚点数量；只写隔离副本。
rows=[row.split() for row in (HERE/'sources.sha256').read_text().splitlines()]
assert len(rows)==len(files)==21 and {k for k,_,_ in rows}==files.keys()
def digest(raw):
    return hashlib.sha256(raw).hexdigest()
for k,orig,projected in rows:
    path=Path(k)
    assert path.resolve()==ROOT/k and not path.is_symlink()
    if orig=='-':
        assert not path.exists()
    else:
        assert path.stat().st_nlink==1 and digest(path.read_bytes())==orig,k
    assert digest(files[k].encode())==projected,k
for k,orig,projected in rows:
    Path(k).write_bytes(files[k].encode())
    assert digest(Path(k).read_bytes())==projected
    print(k,orig,projected)
