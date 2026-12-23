"""仅在已验成员投影上加载实例生成器表达式协议；先核对每个前像，再写入独立归档。"""
from hashlib import sha256
import os
from pathlib import Path

ROOT = Path.cwd().resolve()
HERE = Path(__file__).resolve().parent
assert __debug__ and not (ROOT / '.git').exists() and ROOT != HERE.parents[2]
assert ROOT == Path(os.environ['RECORD_TRIAL']).resolve()
assert ROOT.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
rows = [s.split() for s in (HERE / 'sources.txt').read_text().splitlines()]
files = {}
for key, pre, post in rows:
    assert key.startswith(("crates/", "runtime/")) and key.endswith((".cs", ".rs"))
    path = ROOT / key
    assert path.resolve() == path and path.is_relative_to(ROOT) and key not in files
    if pre == '-':
        assert not path.exists() and not path.is_symlink()
        files[key] = (HERE / path.name).read_text()
    else:
        assert sha256(path.read_bytes()).hexdigest() == pre, key
        files[key] = path.read_text()


def change(key, old, new):
    assert files[key].count(old) == 1, key
    files[key] = files[key].replace(old, new)


h='crates/ryupy-hir/src/'
r='runtime/RyuPy.Runtime/'
g=h+'instance_globals.rs'
change(g,'        record_fields: false,','''        record_fields: false,
        lazy_expr: cfg!(feature = "native-coroutines") && ordinary
            && capabilities == (ryupy_base::InstanceCapabilities {
                package_globals: true,
                direct_globals: true,
                ordinary_name_handlers: true,
                relative_from_import: true,
                ..Default::default()
            }),''')
change(g,"    record_fields: bool,","    record_fields: bool,\n    lazy_expr: bool,")
change(g,'            ast::Expr::Generator(_) if self.direct_globals && !self.provider_namespace => {','''            // 显式包实例试验仅接收普通函数中单层、单目标同步表达式。
            // 仍遍历其完整子树，尤其不能把 globals() 回退到外层的直接字典能力。
            ast::Expr::Generator(g) if self.lazy_expr && !self.generator
                && matches!(self.scope, crate::module_deletions::DeleteScope::Function(_))
                && members::plain_generator(g) => {
                    self.generator = true;
                    walk_expr(self, expression);
                    self.generator = false;
                    return;
                }
            ast::Expr::Generator(_) if self.direct_globals && !self.provider_namespace => {''')
i=h+'record_items.rs'
change(i,'matches!(expr, ast::Expr::Lambda(_) | ast::Expr::Generator(_))','matches!(expr, ast::Expr::Lambda(_))\n            || matches!(expr, ast::Expr::Generator(g) if !cfg!(feature="native-coroutines") || !plain_generator(g))')
change(i,'|| !getter && key == "__str__"','|| !getter && (key == "__str__" || cfg!(feature="native-coroutines") && key == "__repr__" && names.contains("__str__"))')
files[i]+= ("""
pub(super) fn plain_generator(g: &ast::ExprGenerator) -> bool {
    let [part] = g.generators.as_slice() else { return false; };
    if part.is_async || !matches!(&part.target, ast::Expr::Name(_)) {return false;}
    struct RequiresScope(bool);
    impl<'a> Visitor<'a> for RequiresScope {
        fn visit_expr(&mut self, expr: &'a ast::Expr) {
            self.0 |= matches!(expr, ast::Expr::Generator(_) | ast::Expr::ListComp(_)
                | ast::Expr::DictComp(_) | ast::Expr::SetComp(_) | ast::Expr::Named(_)
                | ast::Expr::Lambda(_) | ast::Expr::Await(_) | ast::Expr::Yield(_)
                | ast::Expr::YieldFrom(_))
                || matches!(expr, ast::Expr::Name(n) if matches!(n.id.as_str(), "super" | "__class__"
                    | "globals" | "locals" | "vars" | "eval" | "exec" | "compile" | "__import__"));
            walk_expr(self,expr);
        }
    }
    let mut scan=RequiresScope(false);
    scan.visit_expr(&part.iter);
    scan.visit_expr(&g.elt);
    for cond in &part.ifs {scan.visit_expr(cond);}
    !scan.0
}
""")
change(r+'PyInstanceRecord.cs','|| getter == 0 && key == "__str__"','|| getter == 0 && (key == "__str__" || key == "__repr__" && Namespace.ContainsKey("__str__"))')
change(r+'PyTypingNamedTupleFinish.cs','            else if (name.StartsWith("__", StringComparison.Ordinal)','''            else if (instanceRecord && name == "__repr__" && value is PyFunction { UsesSuper: false } render
                && PyFunctionDefinition.Source(render.Signature) is { IsInstance: true }
                && prepared.Layout.RecordString is not null)
                prepared.Layout.RecordRepr = render;
            else if (name.StartsWith("__", StringComparison.Ordinal)''')
change(r+'PyNamedTupleAttributes.cs','    internal PyFunction? RecordString;','    internal PyFunction? RecordString, RecordRepr;')
change(r+'PyRepr.cs','        PyNamedTupleInstance instance => PyNamedTupleLayout.Repr(instance),','        PyNamedTupleInstance instance => PyStringLayout.RequireRaw(RecordReprObject(instance)),')
change(r+'PyReprObjects.cs','''    public static object ReprObject(object? value) => value is PyInstance instance
        ? ReprInstanceObject(instance) : Repr(value);''','''    public static object ReprObject(object? value) => value switch
    {
        PyNamedTupleInstance record => RecordReprObject(record),
        PyInstance instance => ReprInstanceObject(instance),
        _ => Repr(value),
    };

    private static object RecordReprObject(PyNamedTupleInstance record) =>
        record.Class.NamedTupleLayout!.RecordRepr is { } method
            ? RequireStringObject(PyObject.InvokeBound(method, record.Class, record, [], [], []), "__repr__")
            : PyNamedTupleLayout.Repr(record);''')

m='crates/ryupy-mir/src/instance_resume.rs'
change(m,'    arity: usize,','    arity: usize,\n    implicit_iter: bool,')
change(m,'            arity: f.param_meta.len(),','''            arity: f.param_meta.len(),
            // 只冻结隐式参数形状，不凭名称给恢复入口签发额外权限。
            implicit_iter: f.param_meta.iter().any(|p| p.name == ".0"),''')
change(m,'            && f.param_meta.len() == self.arity','''            && f.param_meta.len() == self.arity
            && if self.implicit_iter {
                self.protocol == Protocol::Generator
                    && matches!(f.param_meta.as_slice(), [p] if p.name == ".0"
                        && p.kind == ParamKind::PositionalOnly && !p.has_default
                        && p.ty == MirType::Dynamic)
            } else {
                f.param_meta.iter().all(|p| p.name != ".0")
            }''')

files['crates/ryupy-driver/src/instance_record_tests.rs'] += (HERE / 'linked.rs').read_text()
assert len(files)==9
for key, _, post in rows:
    assert sha256(files[key].encode()).hexdigest() == post, key
for key, _, post in rows:
    (ROOT / key).write_text(files[key])
    assert sha256((ROOT / key).read_bytes()).hexdigest() == post
    print(post, key)
