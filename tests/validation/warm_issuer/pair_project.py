"""在已锁的试验归档复用普通相对导入，不增 Runtime API 或部分初始化读取。"""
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
h='crates/ryupy-hir/src/legacy_star'
d='crates/ryupy-driver/src/legacy_star'
change(h+'.rs','pub use ordered::{ordered_instance_edges,','pub use ordered::{PairSite, paired_edges, ordered_instance_edges,')
change(h+'/ordered.rs','fn retry_index(', (HERE/'pair_hir.rs').read_text()+'\nfn retry_index(')
change(d+'.rs','    publication: Option<instance::Publication>,','''    publication: Option<instance::Publication>,
    pair: Option<[ryupy_hir::legacy_star::PairSite; 2]>,''')
change(d+'.rs','        publication: None,','        publication: None,\n        pair: None,')
files[d+'.rs']+='\n'+(HERE/'pair_link.rs').read_text()
change(d+'/instance.rs','            publication: None,','            publication: None,\n            pair: None,')
change(d+'/instance.rs','''    let (leaves, site, nested) =
        ryupy_hir::legacy_star::prove_receiver_sites(&package.parsed, owner, &peers, member)?;''','''    let mut pair = None;
    let (leaves, site, nested) = if let Some(old) =
        ryupy_hir::legacy_star::prove_receiver_sites(&package.parsed, owner, &peers, member)
    { old } else {
        if member.is_some() || sources.len() != 4 || sources.iter().any(|s| s.candidate || s.catalog.is_some())
        { return None; }
        let entry = sources.iter().find(|s| s.kind == SourceKind::Entry)?;
        let (leaves, proof) = ryupy_hir::legacy_star::paired_edges(owner,
            &entry.parsed, &package.parsed, &peers)?;
        pair = Some(proof);
        (leaves, None, Leaves::new())
    };''')
change(d+'/instance.rs','        reader: match site {','        pair,\n        reader: match site {')
change('crates/ryupy-driver/src/linked_compile.rs','    check_linked_exports(sess, &linked, entry_file)?;',
    '    check_linked_exports(sess, &linked, entry_file)?;\n    stars.verify_pairs(&linked, &sources)?;')
change('crates/ryupy-driver/src/instance_module_tests.rs','include!("warm_receiver_tests.rs");',
       'include!("warm_receiver_tests.rs");\n'+(HERE/'pair_test.rs').read_text())
# 仅独立第二进程；按实际写后槽与进入常规暖路径前的对象身份记账，不注入故障或决定业务行为。
cs='runtime/RyuPy.Runtime/'
change(cs+'PyModuleInstances.cs','    public static void StoreName(object state, string name, object? value) => Context(state).State.Set(name, value);','''    public static void StoreName(object state, string name, object? value)
    {
        var s=Context(state).State;
        s.Set(name,value);
        if (Environment.GetEnvironmentVariable("RYUPY_TEST_PAIR")=="1"
            && s.Code is { IsPackage:true } c && PyModules.TryCached(c.Name, out var m)
            && States.TryGetValue(m, out var active) && ReferenceEquals(active,s)) ObserveRetry(m,"store");
    }''')
change(cs+'PyInstanceStar.cs','        var loaded = PyModules.Import(source);','''        if (Environment.GetEnvironmentVariable("RYUPY_TEST_PAIR")=="1" && before is { State:2 })
            ObserveRetry(before,"warm");
        var loaded = PyModules.Import(source);''')
def sha(data):return hashlib.sha256(data).hexdigest()
rows=[r.split() for r in (HERE/'pair.sha256').read_text().splitlines()]
assert len(rows)==len(files)==8 and {k for k,_,_ in rows}==files.keys()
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
