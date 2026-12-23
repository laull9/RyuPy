"""Archive-only candidate. Verify all seven complete pre/post images before any write."""
from hashlib import sha256
from pathlib import Path
import os

root = Path.cwd().resolve()
here = Path(__file__).resolve().parent
assert __debug__ and root == Path(os.environ["RUNNER_TEMP"]).resolve() / "warning-trial"
assert root != here.parents[2] and not (root / ".git").exists()
files = {}


def project(name, before, after, edits):
    path = root / name
    assert path.resolve() == path and path.is_relative_to(root) and path not in files
    if before:
        assert sha256(path.read_bytes()).hexdigest() == before
        lines = path.read_text().splitlines(True)
        for start, stop, text in reversed(edits):
            lines[start:stop] = [text]
        data = "".join(lines).encode()
    else:
        assert not path.exists() and not path.is_symlink()
        data = (here / path.name).read_bytes()
    assert sha256(data).hexdigest() == after, name
    files[path] = data


project('crates/ryupy-hir/src/exception_targets.rs',
    '1a66b206182f45444a3c5832b6183a93a805f711cbedc5bc90004cd59f1604ca',
    '30e04a9dfdc1b207a696045a56d93adf4cd1907b3d15a96f539d71479a932ec6', [
    (62, 62, r'''                        // A managed Warning diamond can reach both siblings, unlike CLR typed catch.
                        if let Some(crate::ClassBase::Builtin(base)) = cls.base
                            && warning_leaf(base)
                        {
                            return Vec::new();
                        }
'''),
    (70, 70, r'''                        Some(Builtin::Exception(type_name)) if warning_leaf(type_name) => Vec::new(),
'''),
    (110, 110, r'''
pub(crate) fn warning_leaf(name: &str) -> bool {
    matches!(name, "UserWarning" | "DeprecationWarning" | "PendingDeprecationWarning" |
        "RuntimeWarning" | "SyntaxWarning" | "FutureWarning" | "ImportWarning" |
        "UnicodeWarning" | "BytesWarning" | "ResourceWarning")
}
'''),
    ])

project('crates/ryupy-hir/src/module_definition_bindings.rs',
    '316aa89992634e8334a288666517acff948a4c7caafa24ee9ec658131c5b1a44',
    'b3e6b45fe06e8d97b94e0ecd42e2196badf6dad0f82e045ab0c18cfe21d5c3b9', [
    (104, 105, r'''        for name in rebound_roots(&parsed.module.body, globals) {
'''),
    (152, 153, r'''fn rebound_roots(body: &[ast::Stmt], globals: &GlobalScope) -> Vec<Name> {
'''),
    (194, 195, r'''            // A nested global write may reserve a module slot without a direct assignment.
            // Only the later slots.get lookup can turn this conservative candidate into a binding.
            let warning_slot = !globals.ordinary_mi.is_empty()
                && class.arguments.as_ref().is_some_and(|args| {
                    args.keywords.is_empty()
                        && matches!(args.args.as_slice(), [ast::Expr::Name(n)]
                            if crate::exception_targets::warning_leaf(n.id.as_str()))
                });
            ((assigned.contains(&name) || warning_slot)
'''),
    (201, 202, r'''                    .is_none_or(|args| warning_slot || (args.args.is_empty() && args.keywords.is_empty()))
'''),
    ])

project('runtime/RyuPy.Runtime/PyClasses.cs',
    '519129095e0d9498b15d28bff7892c91099ebe9698f9b12c758afe2050b03a91',
    'cfb5349ae9a020b2de8f4a9ecc85abe10b34d3d1aff406080a0222fbeb00b484', [
    (367, 367, r'''        if (_warningDiamond && _miMroTuple is not null) return HasWarningBuiltin(typeName);
'''),
    (400, 400, r'''        if (_warningDiamond) ValidateWarningReady();
'''),
    ])

project('runtime/RyuPy.Runtime/PyClassMro.cs',
    '9ee92e6616a7765b1b18b36e8ecae8131f14ea749419558f623aed1e2d5425e4',
    '6d474ff6f961d6544029bf606a8da93bb7569dc9da54558bc290e729318c27fd', [
    (48, 48, r'''        if (PrepareWarningDiamond(bases)) return;
'''),
    (80, 80, r'''            if (_warningDiamond) { CompleteWarningDiamond(bases); return; }
'''),
    (186, 186, r'''        if (_warningDiamond && _miMroTuple is not null) return _miMroTuple;
'''),
    ])

project('runtime/RyuPy.Runtime/PyExceptionMatch.cs',
    'ab5b217cfacee24bd57feaf879e6769f37a2f847681465c39606ef5195d228be',
    '989587eb78435c6aacc97c5c220473e6da99c4a234f5d5eb4250a93be2904de6', [
    (77, 77, r'''        if (actual.IsWarningDiamond) return actual.IsSubclassOfBuiltin(target);
'''),
    ])

project('runtime/RyuPy.Runtime/PyObject.cs',
    '1330a6737d19c87631f122509beb2a9867d2e89b3bbfe61cfe7ed2f8c4542167',
    '3e0431a1794bc39be06e2b854c3ae7df899ee00c29ff35071c63e38c0e7f8e8f', [
    (538, 538, r'''            case "__base__" when cls.IsWarningDiamond: return cls.DirectBasesTuple().Items[0];
'''),
    ])

project('runtime/RyuPy.Runtime/PyWarningDiamond.cs',
    '',
    '09b3ebd0578e30b2793cb26a81aedf1b58a949548aca06543d3b4801d144824b', [
    ])

assert len(files) == 7
for path, data in files.items():
    path.write_bytes(data)
    print(path.relative_to(root), sha256(data).hexdigest())
