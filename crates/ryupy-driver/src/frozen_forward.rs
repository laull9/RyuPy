//! 显式输入只给出原始来源和正文，权限从 AST 重新建立。绝不运行记录中的 Python。
use crate::modules::SourceModule;
use anyhow::{Context, Result, ensure};
use ryupy_base::Ranged;
use ryupy_hir::lower::ForwardSites;
use ryupy_syntax::ast::{self, Expr, Stmt};
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::{collections::BTreeSet, path::Path};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    schema: u8,
    module: String,
    source_sha256: String,
    compile_offset: usize,
    exec_offset: usize,
    merge_offset: usize,
    bodies: Vec<String>,
}

/// 一次构建只读一次，所有模块共用不可变输入。字节偏移均为 UTF-8 零基。
pub struct Bank {
    request: Request,
    payload: Vec<String>,
}
impl Bank {
    pub fn load(path: &Path) -> Result<Self> {
        use std::io::Read;
        let file = std::fs::File::open(path).context("missing frozen-forward request")?;
        let mut bytes = Vec::new();
        file.take(65537).read_to_end(&mut bytes)?;
        ensure!(bytes.len() <= 65536, "oversize frozen-forward request");
        let request: Request = serde_json::from_slice(&bytes)?;
        ensure!(
            request.schema == 1
                && !request.module.is_empty()
                && request.source_sha256.len() == 64
                && request
                    .source_sha256
                    .bytes()
                    .all(|c| c.is_ascii_digit() || matches!(c, b'a'..=b'f'))
                && (1..=32).contains(&request.bodies.len()),
            "invalid frozen-forward request"
        );
        let mut payload = vec![request.module.clone(), request.source_sha256.clone()];
        let mut seen = BTreeSet::new();
        for source in &request.bodies {
            ensure!(seen.insert(source), "duplicate frozen-forward input");
            payload.extend(body(source).context("unsupported frozen-forward projection")?);
        }
        Ok(Self { request, payload })
    }

    pub(crate) fn sites(
        &self,
        module: &SourceModule,
        info: &ryupy_hir::ModuleInfo,
    ) -> Result<Option<ForwardSites>> {
        let r = &self.request;
        if module.name != r.module {
            return Ok(None);
        }
        ensure!(
            !info.instance_globals
                && !info.foreign_class_construction
                && !info.introspection_profile
                && !info.stock_thin_functions,
            "frozen forward requires native static modules"
        );
        ensure!(
            format!("{:x}", Sha256::digest(module.text.as_bytes())) == r.source_sha256,
            "frozen-forward owner digest mismatch"
        );
        let mut pair = false;
        let mut merge = false;
        scan(&module.parsed.module.body, r, &mut pair, &mut merge);
        ensure!(pair && merge, "unsupported frozen-forward source sites");
        Ok(Some(ForwardSites {
            compile: r.compile_offset,
            exec: r.exec_offset,
            merge: r.merge_offset,
            payload: self.payload.clone(),
        }))
    }
}

fn ident(e: &Expr) -> Option<&str> {
    if let Expr::Name(n) = e {
        Some(n.id.as_str())
    } else {
        None
    }
}
fn bare(e: &Expr) -> Option<&ast::ExprCall> {
    if let Expr::Call(c) = e
        && c.arguments.keywords.is_empty()
    {
        Some(c)
    } else {
        None
    }
}
fn globals(e: &Expr) -> Option<&str> {
    if let Expr::Attribute(a) = e
        && a.attr.as_str() == "__globals__"
    {
        ident(&a.value)
    } else {
        None
    }
}
fn scan(stmts: &[Stmt], r: &Request, pair: &mut bool, merge: &mut bool) {
    for stmt in stmts {
        match stmt {
            Stmt::ClassDef(c) => scan(&c.body, r, pair, merge),
            Stmt::FunctionDef(f) if !f.is_async => {
                for stmts in f.body.windows(2) {
                    if let [Stmt::Assign(a), Stmt::Expr(e)] = stmts
                        && let [slot] = a.targets.as_slice()
                        && let Some(local) = ident(slot)
                        && let Some(c) = bare(&a.value)
                        && let Some(x) = bare(&e.value)
                        && c.start().to_usize() == r.compile_offset
                        && x.start().to_usize() == r.exec_offset
                        && ident(&c.func) == Some("compile")
                        && ident(&x.func) == Some("exec")
                        && let [source, filename, Expr::StringLiteral(mode)] = &*c.arguments.args
                        && mode.value.to_str() == "exec"
                        && ident(source).is_some()
                        && ident(filename).is_some()
                        && let [code, global, local_map] = &*x.arguments.args
                        && ident(code) == Some(local)
                        && ident(global).is_some()
                        && ident(local_map).is_some()
                    {
                        *pair = true;
                    }
                }
                for s in &f.body {
                    if let Stmt::Expr(e) = s
                        && let Some(call) = bare(&e.value)
                        && call.start().to_usize() == r.merge_offset
                        && let Expr::Attribute(op) = &*call.func
                        && op.attr.as_str() == "update"
                        && let [src] = &*call.arguments.args
                        && globals(&op.value).is_some()
                        && globals(src).is_some()
                    {
                        *merge = true;
                    }
                }
                scan(&f.body, r, pair, merge);
            }
            _ => {}
        }
    }
}

// 无默认值、参数注解、装饰器、自由变量、额外语句、映射改写或运算。
// 只有严格从左至右同名参数投影；代码生成保留原输入，执行阶段不再解析。
fn body(source: &str) -> Option<[String; 6]> {
    if source.len() > 4096 || !source.is_ascii() || source.contains('\0') {
        return None;
    }
    let mut db = ryupy_base::SourceDb::default();
    let (parsed, errors) = ryupy_syntax::parse(db.add("frozen.py", source), source);
    if !errors.is_empty() {
        return None;
    }
    let [Stmt::FunctionDef(f)] = parsed.module.body.as_slice() else {
        return None;
    };
    let p = &f.parameters;
    if f.is_async
        || !f.decorator_list.is_empty()
        || f.type_params.is_some()
        || f.returns.is_some()
        || !p.posonlyargs.is_empty()
        || p.vararg.is_some()
        || p.args.is_empty()
        || p.kwonlyargs.is_empty()
        || p.args.len() + p.kwonlyargs.len() > 32
        || source
            .as_bytes()
            .get(..f.start().to_usize())?
            .contains(&b'\n')
    {
        return None;
    }
    let [Stmt::Return(ret)] = f.body.as_slice() else {
        return None;
    };
    let Expr::Call(c) = ret.value.as_deref()? else {
        return None;
    };
    let target = ident(&c.func)?;
    let rest = p.kwarg.as_deref()?;
    let args = &c.arguments;
    if rest.annotation.is_some()
        || args.args.len() != p.args.len()
        || args.keywords.len() != p.kwonlyargs.len() + 1
    {
        return None;
    }
    let mut seen = BTreeSet::from([target]);
    if !seen.insert(rest.name.as_str()) {
        return None;
    }
    for param in p.args.iter().chain(p.kwonlyargs.iter()) {
        if param.default.is_some()
            || param.parameter.annotation.is_some()
            || !seen.insert(param.parameter.name.as_str())
        {
            return None;
        }
    }
    let pos: Vec<_> = p.args.iter().map(|p| p.parameter.name.as_str()).collect();
    let kw: Vec<_> = p
        .kwonlyargs
        .iter()
        .map(|p| p.parameter.name.as_str())
        .collect();
    if pos
        .iter()
        .zip(args.args.iter())
        .any(|(&name, e)| ident(e) != Some(name))
    {
        return None;
    }
    for (&name, k) in kw.iter().zip(args.keywords.iter()) {
        if k.arg.as_ref()?.as_str() != name || ident(&k.value) != Some(name) {
            return None;
        }
    }
    let tail = args.keywords.last()?;
    if tail.arg.is_some() || ident(&tail.value) != Some(rest.name.as_str()) {
        return None;
    }
    Some([
        source.to_owned(),
        f.name.as_str().to_owned(),
        target.to_owned(),
        pos.join(","),
        kw.join(","),
        rest.name.as_str().to_owned(),
    ])
}
