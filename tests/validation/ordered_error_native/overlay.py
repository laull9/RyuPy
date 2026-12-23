"""基于已有的只读测试层，追加两个严格文件、完整 AOT 验证；只写可抛弃的 18290 工树。"""
from pathlib import Path
import importlib.util
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('prior', HERE.parent / 'ordered_error/overlay.py')
prior = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prior)
require, file, sha = prior.require, prior.file, prior.sha
first_stage, prior_hashes = prior.transform, prior.HASHES
GUARD = 'all(test, feature = "late-error-proof")'
HASHES = {'driver/Cargo.toml': ['cedcc4b6061e6b42c0e1b2839ae586f5114100bc89eafccc31d1408b1a3f841c', '4350ccc3a095a67d47087a5985b53924da8a793e40691d214be746ab328e1b3d'],
          'driver/src/instance_modules.rs': ['1f4c33b1acff0aec6a98a57c84e00324a6f9158bf3eca2aee2a80221f83a6193', 'aa53070f4ae4853fd5c8ddb79dc44bb8ef99c2fe075a7fa836ae5272a571b582'],
          'driver/src/late_error.rs': [None, 'b6df3dc9434942ed2b8482594bbef2dc544fcc7dd3b4a846baf935f976113756'],
          'driver/src/lib.rs': ['c0410975662d6fdbb51e11cba47f96ad4df4a183999fbb908c3d40a0c58aceeb', 'e5c936cfd2e65a965f1a804064a2ebce889ebc0ca0b7fed97354015c9370a00d'],
          'driver/src/linked_compile.rs': ['dc7b00da4b9faa72f2fc7ebfdaf16759b18f2acc69d746f813919f115f67c914', 'c46467f8a6933e11e23fae3611b7da54faab0fa57a7e342e6f988f9ea70c044e'],
          'driver/src/session.rs': ['0bc91eb01682464c4c10be4ddc39baa74270e7a9d4820ef2fd858cb2cf180b5e', '074fbda72f51580b63f13916f3ee7cccd0df86c2e8f829841fbd859ab0864171'],
          'hir/Cargo.toml': ['b4c4eff19bb66a77ea939d1ec73a958ad2ab2bb23fc27338fee4205d81862564', 'dec034578681912b766df8396cea7a199df39c3e0b787db9163f82089f0e94d6'],
          'hir/src/instance_aot.rs': ['3c6f1c887cd2133750b281e439c90c2efdb8d278ff061383e2c7e8b54cb11f52', '6714478e482d1d697b9beb41b81d4ff45e3ce4b5584ef594456626e396125a7d'],
          'hir/src/instance_globals.rs': ['f8778b9cb18beb0712f49fad6fa097127e5e518b642121c773ae515b19cbe034', '2bdaaba340bbc58b5645a20e04d3ffd214b53552a29aaacaaee4c6049aa8c859'],
          'hir/src/lib.rs': ['e7891f9fdf781e2bd25f6f3c0344efd474e97cfcaa863219195398627842297b', '00cc3d92bea5b07a1cefec322162abbd64350d9a7384ade8d9f1e92cedee2cd1'],
          'hir/src/lower.rs': ['88a0bd404b30053e66796dda2f112f80838d32bb4e8ab47320d2c88a13ace672', '81774e342971a7e95baaf72b2af323c132e3cef75c233a7d50b0acdf513acfca'],
          'hir/src/lower_entry.rs': ['06e22b4fa675523af774b1041dbb48deea099a50f65136b565f7b59cb249a2ae', '3158b941183f9473c9ba0647a1d29e0bdcc5204031246410db3871d03e6458b0']}


def transform():
    data = first_stage()
    require(set(prior_hashes) == set(data), '既有证明层变化')
    for key, text in data.items():
        require(sha(text.encode()) == prior_hashes[key][1], key)

    def edit(key, before, after):
        if key not in data:
            data[key] = subprocess.check_output(['git', 'show', f'HEAD:{file(key)}']).decode()
        require(data[key].count(before) == 1, (key, before))
        data[key] = data[key].replace(before, after)

    # 同一来源与同一 AST 在普通 AOT 全量预检及实际 HIR 两边独立重验。
    h = 'hir/src/lower_entry.rs'
    edit(h, 'relative_from_import: true, ordinary_name_handlers: true,',
         'aot_class_guards: info.instance_capabilities.aot_class_guards,\n            relative_from_import: true, ordinary_name_handlers: true,')
    edit(h, '        let (fresh, d) = ryupy_syntax::parse(parsed.file, source);',
         '''        if info.instance_capabilities.aot_class_guards {
            return packed_site(parsed, source);
        }
        let (fresh, d) = ryupy_syntax::parse(parsed.file, source);''')
    data[h] += (HERE / 'site.rs').read_text()
    i = 'hir/src/instance_aot.rs'
    edit(i, '    let mut errors = crate::instance_globals::validate(', '''    validate_exact(parsed, direct_globals, introspection_profile, None)
}

#[cfg(feature = "late-error-proof")]
pub fn validate_exact_source(parsed: &ParsedModule, source: &str) -> Vec<Diagnostic> {
    validate_exact(parsed, false, false, crate::lower::packed_site(parsed, source))
}

fn validate_exact(
    parsed: &ParsedModule, direct_globals: bool, introspection_profile: bool, trial: Option<TextRange>,
) -> Vec<Diagnostic> {
    let mut errors = crate::instance_globals::validate_at(
        trial,''')
    edit('hir/src/lib.rs', 'mod instance_aot;', '''mod instance_aot;
#[cfg(feature = "late-error-proof")]
pub use instance_aot::validate_exact_source;''')
    default = '''ryupy_hir::validate_instance_aot_direct_globals(
                    &source.parsed,
                    sess.instance_direct_globals,
                )'''
    edit('driver/src/instance_modules.rs', default, '''#[cfg(''' + GUARD + ''')]
                {
                    if sess.instance_modules == ["subject"] && crate::late_error::selected(sess, source)? {
                        ryupy_hir::validate_exact_source(&source.parsed, &source.text)
                    } else {
                        ''' + default + '''
                    }
                }
                #[cfg(not(''' + GUARD + '''))]
                { ''' + default + ''' }''')
    edit('driver/src/linked_compile.rs', '    Ok((linked, summaries, resource_plan))',
         '    #[cfg(' + GUARD + ''')]
    if aot_locations && sess.error_owner.is_some() {
        crate::late_error::verify_issued(sess, &linked)?;
    }
    Ok((linked, summaries, resource_plan))''')

    # 相同 proof 扩展到两个闭合集合，不允许混用输入，也不为 alternate 伪造普通函数。
    key = 'driver/src/late_error.rs'
    edit(key, 'fn inventory(dir: &Path) -> Result<()> {', '''fn inventory(dir: &Path) -> Result<()> {
    check_files(dir, INPUTS)
}

fn check_files(dir: &Path, files: [(&str, &str); 3]) -> Result<()> {''')
    edit(key, 'fs::read_dir(dir)?.count() == INPUTS.len());\n    for (name, data) in INPUTS {',
         'fs::read_dir(dir)?.count() == files.len());\n    for (name, data) in files {')
    edit(key, '    let dir = root();\n    inventory(&dir)?;', '''    let mixed = s.instance_modules == ["subject"];
    let (dir, files) = if mixed && *path == body_root().join("subject.py") {
        (body_root(), EXCERPT)
    } else {
        (root(), INPUTS)
    };''')
    edit(key, '    ensure!(m.resolved_source_path', '    check_files(&dir, files)?;\n    ensure!(m.resolved_source_path')
    edit(key, 'ensure!(s.instance_modules == ["alternate", "subject"] &&',
         'ensure!((mixed || s.instance_modules == ["alternate", "subject"]) &&')
    edit(key, 'for (name, data) in INPUTS {', 'for (name, data) in files {')
    edit(key, 'fn verify(program: &LinkedProgram)', 'fn verify_shape(program: &LinkedProgram, excerpt: bool)')
    edit(key, 'verify(&linked)?;', 'verify_shape(&linked, false)?;')
    edit(key, 'RuntimeFn::InstanceLoadName if matches!', 'RuntimeFn::InstanceLoadName if (!excerpt || entered) && matches!')
    edit(key, 'RuntimeFn::DynGetAttr => {', '''RuntimeFn::DynGetAttr if !excerpt
                    || matches!(args.last(), Some(Operand::Const(Constant::Str(s))) if s == "error") => {''')
    edit(key, 'ensure!(matches == 2);', 'ensure!(matches == if excerpt { 1 } else { 2 });')
    data[key] += (HERE / 'packed.rs').read_text()
    return data


if __name__ == '__main__':
    prior.transform = transform
    prior.HASHES = HASHES
    prior.run(sys.argv[1])
