"""仅临时工树的普通实例动态属性目标试验；无生产 CLI 入口。"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

BASE = '18290fd7d30780aa84a8c2e8e5dde16bcee63767'
TREE = '8c0cf371d1d78a5b5f0124dfe231499d4e73df80'
HERE = Path(__file__).resolve().parent
LOCK = 'a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db'
HASHES = {
    'driver/Cargo.toml': ('cedcc4b6061e6b42c0e1b2839ae586f5114100bc89eafccc31d1408b1a3f841c', '4350ccc3a095a67d47087a5985b53924da8a793e40691d214be746ab328e1b3d'),
    'driver/src/late_error.rs': (None, 'ad5e9e4a7627efc38bc0b886810c03df51c882077630a6fbe1b686e59630c58b'),
    'driver/src/lib.rs': ('c0410975662d6fdbb51e11cba47f96ad4df4a183999fbb908c3d40a0c58aceeb', 'e5c936cfd2e65a965f1a804064a2ebce889ebc0ca0b7fed97354015c9370a00d'),
    'driver/src/session.rs': ('0bc91eb01682464c4c10be4ddc39baa74270e7a9d4820ef2fd858cb2cf180b5e', '074fbda72f51580b63f13916f3ee7cccd0df86c2e8f829841fbd859ab0864171'),
    'hir/Cargo.toml': ('b4c4eff19bb66a77ea939d1ec73a958ad2ab2bb23fc27338fee4205d81862564', 'dec034578681912b766df8396cea7a199df39c3e0b787db9163f82089f0e94d6'),
    'hir/src/instance_globals.rs': ('f8778b9cb18beb0712f49fad6fa097127e5e518b642121c773ae515b19cbe034', '2bdaaba340bbc58b5645a20e04d3ffd214b53552a29aaacaaee4c6049aa8c859'),
    'hir/src/lower.rs': ('88a0bd404b30053e66796dda2f112f80838d32bb4e8ab47320d2c88a13ace672', '81774e342971a7e95baaf72b2af323c132e3cef75c233a7d50b0acdf513acfca'),
    'hir/src/lower_entry.rs': ('06e22b4fa675523af774b1041dbb48deea099a50f65136b565f7b59cb249a2ae', 'bcdc11834233a09fff52aa4edeeaa5753e0e0667e794da186efd7a68823c89d6'),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(['git', *args], text=True).splitlines()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file(name):
    p = Path('crates/ryupy-' + name)
    require(p.parent.resolve(strict=True) == p.parent.absolute() and not p.is_symlink(), name)
    return p


def transform():
    data = {}

    def edit(key, before, after):
        raw = data.get(key)
        if raw is None:
            raw = subprocess.check_output(['git', 'show', f'HEAD:{file(key)}']).decode()
        require(raw.count(before) == 1, (key, before))
        data[key] = raw.replace(before, after)

    for crate, flags in [('driver', '["ryupy-hir/late-error-proof"]'), ('hir', '[]')]:
        edit(crate + '/Cargo.toml', '[features]', '[features]\nlate-error-proof = ' + flags)
    d = 'driver/src/lib.rs'
    guard = '#[cfg(all(test, feature = "late-error-proof"))]'
    edit('driver/src/session.rs', 'pub struct Session {',
         'pub struct Session {\n    ' + guard + '\n    pub(crate) error_owner: Option<PathBuf>,')
    edit(d, 'mod accumulator_options;', guard + '\nmod late_error;\nmod accumulator_options;')
    edit(d, 'let (hir, diags) = ryupy_hir::lower::lower_legacy_source(', '''let regular = || ryupy_hir::lower::lower_legacy_source(''')
    edit(d, '    sess.diagnostics.extend(diags);\n    stop_if_errors(sess)?;\n    if (plan.automatic', '''    #[cfg(not(all(test, feature = "late-error-proof")))]
    let (hir, diags) = regular();
    #[cfg(all(test, feature = "late-error-proof"))]
    let (hir, diags) = if late_error::selected(sess, module)? {
        ryupy_hir::lower::lower_single_attribute(&module.parsed, &info, &module.text, native_exceptions)
    } else {
        regular()
    };
    sess.diagnostics.extend(diags);
    stop_if_errors(sess)?;
    if (plan.automatic''')
    data['driver/src/late_error.rs'] = (HERE / 'late_error.rs').read_text()
    h = 'hir/src/lower.rs'
    edit(h, 'pub use entry::{lower_module, lower_module_with_native_exceptions, lower_module_with_stars};', 'pub use entry::*;')
    edit(h, 'pub fn lower_legacy_source(', 'fn lower_selected(')
    edit(h, '    package_key_guards: bool,', '    package_key_guards: bool,\n    trial: Option<ryupy_base::TextRange>,')
    edit(h, 'crate::instance_globals::validate(\n                &parsed.module.body,',
         'crate::instance_globals::validate_at(\n                trial, &parsed.module.body,')
    edit('hir/src/lower_entry.rs', ', lower_legacy_source};', '};')
    data['hir/src/lower_entry.rs'] += (HERE / 'lower.rs').read_text()
    i = 'hir/src/instance_globals.rs'
    edit(i, '    let mut check = Check {', '''    validate_at(None, body, file, capabilities)
}

pub(crate) fn validate_at(
    trial: Option<TextRange>,
    body: &[ast::Stmt],
    file: FileId,
    capabilities: ryupy_base::InstanceCapabilities,
) -> Vec<Diagnostic> {
    let mut check = Check {
        trial,''')
    edit(i, 'struct Check {', 'struct Check {\n    trial: Option<TextRange>,')
    edit(i, '            !matches!(target.as_ref(), ast::Expr::Name(_))',
         '            self.trial != Some(target.range())\n                && !matches!(target.as_ref(), ast::Expr::Name(_))')
    return data


def run(mode):
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    require(mode in ('apply', 'audit') and Path.cwd() == temp / 'late-contract'
            and (Path.cwd()/'.git').is_file() and Path.cwd() not in HERE.parents
            and git('rev-parse', '--abbrev-ref', 'HEAD') == ['HEAD']
            and git('rev-parse', 'HEAD', 'HEAD^{tree}') == [BASE, TREE]
            and sha(Path('Cargo.lock').read_bytes()) == LOCK, '非指定隔离工树')
    data = transform()
    require(set(data) == set(HASHES), '源集合变化')
    expected = {}
    for key, text in data.items():
        p = file(key)
        before, after = HASHES[key]
        if before:
            require(sha(subprocess.check_output(['git', 'show', f'HEAD:{p}'])) == before, key)
        else:
            require(not git('ls-files', '--', str(p)), key)
        require(sha(text.encode()) == after and len(text.splitlines()) <= 600, key)
        expected[str(p)] = ' M ' if before else '?? '
    flags = ('status', '--porcelain', '--ignored', '-uall')
    if mode == 'apply':
        require(not git(*flags), '试验前树已污染')
        for key, text in data.items():
            file(key).write_bytes(text.encode())
    require(sorted(git(*flags)) == sorted(s + k for k, s in expected.items()), '非预期修改')
    for key in sorted(data):
        p = file(key)
        require(p.is_file() and p.stat().st_nlink == 1 and sha(p.read_bytes()) == HASHES[key][1], key)
        print(key, *HASHES[key])


if __name__ == '__main__':
    run(sys.argv[1])
