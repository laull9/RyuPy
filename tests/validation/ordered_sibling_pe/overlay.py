"""叠在已经核验的图合同上。只改独立工作树，不向普通编译接口授予发射权。"""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
FIRST = HERE.parent / 'ordered_sibling' / 'overlay.py'
if sha256(FIRST.read_bytes()).hexdigest() != 'd2a964b6296133b176801cd729f9271c1ad114a7a179807c15f53513e878d1f6':
    raise ValueError('前置源码变换已变化')
original = runpy.run_path(str(FIRST))
git, digest, regular = (original[k] for k in ('git', 'digest', 'regular'))
path = Path
HASHES = {
    'crates/ryupy-driver/Cargo.toml': (
        'd4c0accb70ef1fb4b70ff5480173a172ebfbdb2b6e59fa3d28cff1ece83f312f',
        'ec6da0a030039578826ade865fde7996418c44e624690b1edf7a01b33d98246b'),
    'crates/ryupy-codegen-cil/Cargo.toml': (
        'a72a890055336d8ac47f7f37d05c2b6de94d9986de718e2ce4c95862371fcd8e',
        'c9ee7ced59f8f656576b5e928d31c8af89b3a20622998bec2bf1df30bcc83dc4'),
    'crates/ryupy-mir/Cargo.toml': (
        '347a5e0e0097111dcc7cf15c4d9b6cfdd72fb75b1bc3a8c03ed3ad4371cbf026',
        '2267e1238c63a1211e7dc15a6448265d9af042a2e765a228ce10e2ecd7b13e4a'),
    'crates/ryupy-driver/src/ordered_sibling_tests.rs': (
        '3259a93ad5afedbd217c928bef892f00b0c5f2b1680d9e6539b19a25b2ee581c',
        '69fcba15c54f88310918c46cda946b1b9762bc55d6b2dae8382e2ab7517558e5'),
    'crates/ryupy-hir/src/ordered_sibling.rs': (
        '308ca57ce3299a3979ffe95919ab3b3b73830e61370a53103c52fcb7ac928ec5',
        'ecf525141d9ac4dd79de6e596f0db15220fed4e258fd04db1e03e7588a54fa39'),
    'crates/ryupy-mir/src/lib.rs': (
        '4fbad761a54d78bd8fa4fd0b8a0a0a7f5bf93fd4d619efa02a5b2ef1c48ac47a',
        '7dce6e9f117dbaaa58852b39b26996813270742c9bcaf695af593376f86986b6'),
    'crates/ryupy-mir/src/validate_exports.rs': (
        'dca7cb48b9f185040f4245b47925b81e009dbd776ca991600b816edc9ed2889d',
        '36918f2fa32d113fa5aee2f996739b662943d1298201efcac0673630b1d8a2fb'),
    'crates/ryupy-codegen-cil/src/instance_refs.rs': (
        '5102ddcaada078d5b8e90cbeb2e4d459ae9690922511b18d5c9613227c1cae02',
        'e887a74b5d64a424a041a2d5777bbfd44951cff70c6370129d6e444398990d03'),
    'crates/ryupy-codegen-cil/src/stackify_runtime.rs': (
        '37217beacc85aab2515d62f8f4dd0352c81f523f123771c6c9ea232dbad05f39',
        '7e5def8523acfa088a04e6ed1edb7b87fdc94aaceb5d817e0117b8467af25324'),
    'crates/ryupy-codegen-cil/src/lib.rs': (
        '22df4eadc8927ce70d0c344234f0c3e7db1bbff3a64347a4fbd327c6e564075e',
        'a56988cc17ed4aab188e1e0ddecd1af539b1f0422bcdfc0087d621e195305b5b'),
    'runtime/RyuPy.Runtime/PyModuleInstances.cs': (
        '5dab8f34ff05817aa292691df1a5fd7e1588159abaa5dcfd0a605b89682bc3d6',
        'd7dcecb8bfb361cdde860279ef8de5e7f81e9e40a12033e24d5ece3f45735304'),
    'runtime/RyuPy.Runtime.Tests/PyPublishedAbiContract.cs': (
        '955c6ebcfac4073367c4ad74435c0d4fc25b79c8a66322dd2f9835870a51b7f8',
        '0210f9c308d26f5a9f944303d093b5dd8fe43ca7afda657cf13384413b590a22'),
    'crates/ryupy-driver/src/ordered_pe_checks.rs': (
        None,
        '014ff9bca73918a840b920c8e1148ffebe8fab524a650d2e4bc95d426a3136d0'),
    'crates/ryupy-mir/src/ordered_trial.rs': (
        None,
        '6f2f6c243210ba1dc7bcc181320bf18ca9c3aeeecec05fb22b5ec35b6ada6953'),
    'runtime/RyuPy.Runtime/PyOrderedSibling.cs': (
        None,
        'fbea8404a43ed7d2e56709f7c99efd7277e09ae3d3509ae052357997ec60f846'),
    'runtime/RyuPy.Runtime.Tests/PyOrderedSiblingTests.cs': (
        None,
        '25afb9d49842b2082240a6b01c8bdfcd5ed20c001ac32511a365c9362e8debcc'),
    'runtime/RyuPy.Runtime.Tests/PyOrderedPeTests.cs': (
        None,
        '9aedf5bd9772eff77e63635e580b45c57d2dafb26d80455baca9832111c97b42'),
}


def transform(out):
    def edit(key, anchor, replacement):
        if out[key].count(anchor) != 1:
            raise RuntimeError(('锚点不唯一', key, anchor))
        out[key] = out[key].replace(anchor, replacement)

    for crate, dependencies in (
        ('driver', '["ordered-sibling-contract", "ryupy-codegen-cil/ordered-sibling-pe"]'),
        ('codegen-cil', '["ryupy-mir/ordered-sibling-pe"]'),
        ('mir', '["ryupy-hir/ordered-sibling-contract"]'),
    ):
        edit(f'crates/ryupy-{crate}/Cargo.toml', '[features]',
             '[features]\n# 只在隔离 PE 合同启用，不提供 CLI。\nordered-sibling-pe = ' + dependencies)

    edit('crates/ryupy-driver/src/ordered_sibling_tests.rs', 'mod checks;', '''mod checks;

#[cfg(feature = "ordered-sibling-pe")]
#[path = "ordered_pe_checks.rs"]
mod pe;''')
    edit('crates/ryupy-hir/src/ordered_sibling.rs', '    pub fn owns(', '''    // HIR 的 arena 可写；不要把同图租约错误地当作整个 HIR 不可变。
    // 永远从冻结字节重建，来件只能提供角色参数，并且原星号边必须逐项吻合。
    #[cfg(feature = "ordered-sibling-contract")]
    pub fn rebuild(&self, input: &Module, all: &[Module]) -> Option<Module> {
        let info = &input.info;
        let file = self.registered(input.file)?;
        let first = all.first()?;
        let root = std::path::Path::new(&self.registered(first.file)?.name).parent()?;
        let entry = input.file == first.file;
        let exact = if entry {
            root.join("main.py")
        } else {
            if !member_name(&info.package) {
                return None;
            }
            let name = if info.package == info.name {
                "__init__.py".to_owned()
            } else {
                let (package, name) = info.name.split_once('.')?;
                if package != info.package || !member_name(name) {
                    return None;
                }
                format!("{name}.py")
            };
            root.join(&info.package).join(name)
        };
        if exact.to_str() != Some(file.name.as_str()) || all.len() != self.db.iter().count() {
            return None;
        }
        let (parsed, d) = ryupy_syntax::parse(input.file, &file.text);
        if !d.is_empty() {
            return None;
        }
        let (fresh, d) = if entry {
            crate::lower_module(&parsed, info, &file.text)
        } else {
            let peers = all.iter().skip(1)
                .filter(|p| p.file != input.file && p.info.name != p.info.package)
                .map(|p| (p.info.file.trim_end_matches(".py").to_owned(), p.file))
                .collect::<Vec<_>>();
            crate::lower::lower_ordered_contract(&parsed, info, &file.text, self, &peers)
        };
        let edges = |unit: &Module| -> Option<Vec<(Span, FileId, u32)>> {
            let mut calls = Vec::new();
            let body = &unit.functions[unit.main].body;
            for &id in &body.root {
                let stmt = &body.stmts[id];
                if let StmtKind::ImportFrom { star_explicit: Some(star), .. } = &stmt.kind {
                    let Star::Ordered(site) = star else { return None };
                    if !self.owns(site) || !site.matches(unit, stmt) {
                        return None;
                    }
                    let (owner, target) = site.edge();
                    calls.push((owner, target, stmt.line));
                }
            }
            Some(calls)
        };
        (d.is_empty() && edges(input)? == edges(&fresh)?).then_some(fresh)
    }

    pub fn registered(&self, id: FileId) -> Option<&ryupy_base::SourceFile> {
        self.db.iter().find_map(|(f, file)| (f == id).then_some(file))
    }

    pub fn owns(''')
    edit('crates/ryupy-mir/src/lib.rs', 'pub mod build;', '''pub mod build;
#[cfg(feature = "ordered-sibling-pe")]
pub mod ordered_trial;''')
    # 普通发射仍先累计原来的无条件拒绝；试验层仅在自己的模块中复用完整其余验证。
    edit('crates/ryupy-mir/src/validate_exports.rs', '    crate::validate_generic_cores::validate(',
         '''    validate_shape(program, errors)
}

pub(crate) fn validate_shape(program: &LinkedProgram, mut errors: Vec<String>) -> Result<(), Vec<String>> {
    crate::validate_generic_cores::validate(''')
    p = 'crates/ryupy-codegen-cil/src/instance_refs.rs'
    edit(p, '    pub relative_import: MethodRefIndex,', '''    pub ordered: Option<MethodRefIndex>,
    pub relative_import: MethodRefIndex,''')
    edit(p, '            relative_import: res.push_method_reference(', '''            ordered: None,
            relative_import: res.push_method_reference(''')
    edit(p, '        .then(|| InstanceRefs::build(res, runtime))', '''        .then(|| {
            use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};
            let mut refs = InstanceRefs::build(res, runtime);
            if program.functions.iter().any(|(_, f)| f.body.blocks.iter().any(|(_, block)|
                block.stmts.iter().any(|stmt| matches!(stmt,
                    Statement::Eval(Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceOrderedSibling), ..
                    })))))
            {
                let class = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
                let class: MethodType = BaseType::class(class).into();
                refs.ordered = Some(res.push_method_reference(
                    method_ref! { static void @class::ImportOrderedSibling(object, string) }
                ));
            }
            refs
        })''')
    edit('crates/ryupy-codegen-cil/src/stackify_runtime.rs', '''        RuntimeFn::InstanceOrderedSibling => {
            unreachable!("validate_linked_exports 已拒绝实验有序导入")
        }''', '''        RuntimeFn::InstanceOrderedSibling => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).ordered.expect("试验图已验证有序调用"),
        )),''')
    edit('crates/ryupy-codegen-cil/src/lib.rs', '/// 兼容既有手工MIR的发射入口', '''/// 只接受已闭合、由同一图直接构造的不可变试验，不接收调用者传入的 LinkedProgram。
#[cfg(feature = "ordered-sibling-pe")]
pub fn emit_ordered_probe(
    proof: &ryupy_mir::ordered_trial::Trial,
    opts: &EmitOptions,
) -> Result<Vec<u8>, CodegenError> {
    let program = proof.linked();
    ryupy_mir::generator_product::validate_emission(program).map_err(CodegenError::Unsupported)?;
    let (res, _) = assembly::build_resolution(program, opts);
    crate::distribution_metadata::validate_heap(program, &res)?;
    res.write(dotnetdll::prelude::WriteOptions {
        is_32_bit: true,
        is_executable: false,
    }).map_err(|e| CodegenError::Write(e.to_string()))
}

/// 兼容既有手工MIR的发射入口''')

    edit('runtime/RyuPy.Runtime/PyModuleInstances.cs',
         'else code.Execute(context);', 'else ExecuteNative(code, context);')
    key = '            .Append("M:RyuPy.Runtime.PyOps:PrepareSiblingClass'
    edit('runtime/RyuPy.Runtime.Tests/PyPublishedAbiContract.cs',
         key, '            .Append(OrderedKey)\n' + key)


def plan():
    out = {}
    for key, (before, _) in HASHES.items():
        file = path(key)
        if before is None:
            if file.exists() or file.is_symlink() or file.parent.resolve() != file.parent.absolute():
                raise RuntimeError(('新增模块路径被占用', file))
            out[key] = regular(HERE / file.name).decode()
        else:
            data = regular(file)
            if digest(data) != before:
                raise RuntimeError(('输入不符', file))
            out[key] = data.decode()
    transform(out)
    if set(out) != set(HASHES):
        raise RuntimeError('变换集合不符')
    for key, (_, after) in HASHES.items():
        code = out[key]
        if digest(code.encode()) != after or not code.endswith('\n'):
            raise RuntimeError(('候选输出不符', key))
        if len(code.splitlines()) > 600 or any(line.rstrip() != line for line in code.splitlines()):
            raise RuntimeError(('行数或尾空格', key))
    return out


def union():
    combined = {str(original['path'](k)): v for k, v in original['HASHES'].items()}
    for k, (before, after) in HASHES.items():
        if k in combined:
            if before != combined[k][1]:
                raise RuntimeError(('前置输出不连续', k))
            before = combined[k][0]
        combined[k] = before, after
    return combined


def audit():
    combined = union()
    changed = set(git('diff', '--name-only', '--no-renames', 'HEAD').splitlines())
    extra = set(git('ls-files', '--others').splitlines())
    modified = {str(path(k)) for k, (a, _) in combined.items() if a is not None}
    added = {str(path(k)) for k, (a, _) in combined.items() if a is None}
    if len(modified) != 23 or len(added) != 8 or changed != modified or extra != added:
        raise RuntimeError(('试验文件超出或缺少白名单', changed ^ modified, extra ^ added))
    if git('diff', '--cached', '--name-only') or git('diff', '--summary', 'HEAD'):
        raise RuntimeError('索引或文件类型改变')
    git('diff', '--check', 'HEAD')
    for key, (before, after) in combined.items():
        if digest(regular(path(key))) != after:
            raise RuntimeError(('输出不再匹配', key))
        print(key, before, after)


def main():
    mode, = sys.argv[1:]
    original['check_root']()
    if mode == 'prepare':
        with redirect_stdout(StringIO()):
            original['audit']()
        union()
        for key, code in plan().items():
            path(key).write_bytes(code.encode())
    elif mode != 'audit':
        raise ValueError(mode)
    audit()


if __name__ == '__main__':
    main()
