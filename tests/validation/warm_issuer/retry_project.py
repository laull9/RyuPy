"""仅在原授权试验确实拒绝两个真实索引语句后，为同一归档加单一尾表达式和只读观察。"""
import hashlib
import os
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=Path.cwd().resolve()
assert __debug__ and not (ROOT/'.git').exists() and ROOT!=HERE.parents[2]
assert ROOT==Path(os.environ['WARM_ARCHIVE']).resolve() and ROOT.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
files={}
def change(path,old,new):
    if path not in files:files[path]=Path(path).read_text()
    assert files[path].count(old)==1,old
    files[path]=files[path].replace(old,new)
hir='crates/ryupy-hir/src/legacy_star/ordered.rs'
change(hir,'pub fn prove_receiver_sites(','''fn retry_index(stmt: &ast::Stmt, key: &str) -> bool {
    let ast::Stmt::Expr(e) = stmt else { return false };
    let ast::Expr::Subscript(s) = &*e.value else { return false };
    matches!(&*s.value, ast::Expr::Name(n) if n.id.as_str() == key)
        && matches!(&*s.slice, ast::Expr::NumberLiteral(n)
            if matches!(&n.value, ast::Number::Int(i) if i.to_string() == "0"))
}

pub fn prove_receiver_sites(''')
change(hir,'    for stmt in suffix {','''    // 不伪造异常：识别真正的末句表达式，把它留给原 HIR/MIR 降级。
    let owner_fault = matches!(suffix, [stmt] if member.is_some_and(|k| retry_index(stmt, k)));
    let suffix = if owner_fault { &suffix[..0] } else { suffix };
    for stmt in suffix {''')
change(hir,'|| package.module.body.len() != 3','|| package.module.body.len() != 3 + usize::from(owner_fault)')
change(hir,'            if !rest.is_empty() {','''            let reader_fault = matches!(rest, [ast::Stmt::Assign(_), last] if retry_index(last, key));
            if owner_fault || reader_fault {
                // 恰好一处末句；初次发布的私键必须在来源中由空列表字面量直接初始化。
                if owner_fault && reader_fault || !basis.module.body.iter().any(|s| matches!(s,
                    ast::Stmt::Assign(a) if matches!(&a.targets[..], [ast::Expr::Name(n)] if n.id.as_str() == key)
                        && matches!(&*a.value, ast::Expr::List(l) if l.elts.is_empty())))
                {
                    return None;
                }
            }
            let rest = if reader_fault { &rest[..1] } else { rest };
            if !rest.is_empty() {''')
change(hir,'    (sites.next().is_none()).then_some((leaves, publication, nested))','''    if owner_fault && nested.is_empty() { return None; }
    (sites.next().is_none()).then_some((leaves, publication, nested))''')
cs='runtime/RyuPy.Runtime/PyModules.cs'
change(cs,'            module.RunInit();','''            PyModuleInstances.ObserveRetry(module, "enter");
            if (parent is not null) PyModuleInstances.ObserveRetry(parent, "suspended");
            module.RunInit();''')
change(cs,'            module.State = 2;','''            module.State = 2;
            PyModuleInstances.ObserveRetry(module, "done");''')
change(cs,'            PyProvider.Current?.Failed(name);','''            PyModuleInstances.ObserveRetry(module, "drop");
            PyProvider.Current?.Failed(name);''')
files['runtime/RyuPy.Runtime/PyRetryObserver.cs']=(HERE/'PyRetryObserver.cs').read_text()

def sha(data):return hashlib.sha256(data).hexdigest()
rows=[r.split() for r in (HERE/'retry.sha256').read_text().splitlines()]
assert len(rows)==len(files)==3 and {k for k,_,_ in rows}==files.keys()
for k,before,after in rows:
    path=Path(k)
    assert path.resolve()==ROOT/k and not path.is_symlink()
    if before=='-':assert not path.exists()
    else:assert path.stat().st_nlink==1 and sha(path.read_bytes())==before
    assert sha(files[k].encode())==after
for k,before,after in rows:
    Path(k).write_bytes(files[k].encode())
    assert sha(Path(k).read_bytes())==after
    print(k,before,after)
