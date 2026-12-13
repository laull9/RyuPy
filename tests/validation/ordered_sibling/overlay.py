"""只允许固定分离试验树：先验证所有原文、每个锚点和输出，再写入；不接入产品 CLI。"""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

BASE = '18290fd7d30780aa84a8c2e8e5dde16bcee63767'
TREE = '8c0cf371d1d78a5b5f0124dfe231499d4e73df80'
LOCK = 'a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db'
HERE = Path(__file__).resolve().parent
# 键相对 crates/ryupy-。None 表示原树必须没有此文件。
HASHES = {
    'codegen-cil/src/stackify_runtime.rs': (
        'aaba6c05706ded9a02f09ee0d8460b7a3a2d39c1ea4d885a2409be329dfb3ad1',
        '37217beacc85aab2515d62f8f4dd0352c81f523f123771c6c9ea232dbad05f39'),
    'driver/Cargo.toml': (
        'cedcc4b6061e6b42c0e1b2839ae586f5114100bc89eafccc31d1408b1a3f841c',
        'd4c0accb70ef1fb4b70ff5480173a172ebfbdb2b6e59fa3d28cff1ece83f312f'),
    'driver/src/lib.rs': (
        'c0410975662d6fdbb51e11cba47f96ad4df4a183999fbb908c3d40a0c58aceeb',
        '6bfeaead22ded44f172ef4c4c8f9cdb345c15a4354292f048b51524674c06f0d'),
    'driver/src/ordered_sibling_checks.rs': (
        None,
        'b1b91af708222e8fa8985dc2cd48b004bab58a5f00ecf49dec532822a414bfb9'),
    'driver/src/ordered_sibling_tests.rs': (
        None,
        '3259a93ad5afedbd217c928bef892f00b0c5f2b1680d9e6539b19a25b2ee581c'),
    'hir/Cargo.toml': (
        'b4c4eff19bb66a77ea939d1ec73a958ad2ab2bb23fc27338fee4205d81862564',
        'a9e040a6292e8496b210ed0852241c725e778228fe3cab845dfb241f17ea094a'),
    'hir/src/hir.rs': (
        '3890fcda6a3103616efe19c603c7e5866d6da3696473d69e2efe19086927a804',
        '147a548ac36c2ac627b16bc57f0eb03f0d91eced74c3594e4f1ae6e93b68cb9b'),
    'hir/src/imports_lower.rs': (
        'e2587ed3a6da559c07848efd04d8e96a30e174a856d24e08ddcfacb019b5708c',
        '53fd78b46d40975f8fc651f90c83a8a3c4ccf2a0cb1b0beb62fde1efabbbc5dc'),
    'hir/src/lib.rs': (
        'e7891f9fdf781e2bd25f6f3c0344efd474e97cfcaa863219195398627842297b',
        '5b44b93405c42b7e266d9a0fba69873ac39830456825a9aab82529d08079e5dd'),
    'hir/src/lower.rs': (
        '88a0bd404b30053e66796dda2f112f80838d32bb4e8ab47320d2c88a13ace672',
        '86df6229c7ee4ca846161fb87a421aec9d95f06dafdba7c6a00b07e9e839a60d'),
    'hir/src/lower_entry.rs': (
        '06e22b4fa675523af774b1041dbb48deea099a50f65136b565f7b59cb249a2ae',
        '8074854068882e1757d41edce24c6fc5c28678ccbc08510567ccbd01b3e4352b'),
    'hir/src/ordered_sibling.rs': (
        None,
        '308ca57ce3299a3979ffe95919ab3b3b73830e61370a53103c52fcb7ac928ec5'),
    'hir/src/scope.rs': (
        '7020f8b7f098ec3fe3b8b56cd82a4a0e23610849451e38208442b6c454cf9487',
        'a8c3b890f82b73326020b392af2a0aa13ac468840e87f4875006c9395397bcbc'),
    'mir/src/build_relative_import.rs': (
        '20f811b0f05d18a098bc1ea54850111870a211f732eeb1e14155066a3d69e924',
        '438abe2c48d11a9ef625bfbcb1fad90d2037ed6380c99c01b9d7191eba6dcf3d'),
    'mir/src/build_stmts.rs': (
        'd8d8dd6464b9a15aeb43d32ae860801ace21b1f8ee1fad65f97b9462181211a5',
        'f1cb3f4b88c7c85a038014b1a87e49b478892eee04749a21f931caf73014c1e1'),
    'mir/src/fixed_runtime_abi.rs': (
        'ecc19e7d0474cfacc639950863d1353a4ab6183dccfbfcaf4a0d9d8df88510f5',
        '23eb297c4a291bd6fb2360ff30a736120cc820cef447ceee73468f690edb22ba'),
    'mir/src/runtime_fn.rs': (
        '246071b906bf6754cfb6b7a5bc338a098a3d0614c5b20abf5e2ab0cea413b807',
        'a4f88b3a89a9d84fac2265faa946989ebec2fb164ed9ed7343de239668c76be2'),
    'mir/src/validate_exports.rs': (
        '0644b8869c7cd717bc1dec0db103d9982e44a927bcab05fb7451d6cf37519392',
        'dca7cb48b9f185040f4245b47925b81e009dbd776ca991600b816edc9ed2889d'),
    'mir/src/validate_instance_module.rs': (
        'b4a7fe63d742d2ef7c8bfe1cf552f25b04f2edf5bc1d5bc0570008c207aff022',
        '35e0e949a65c58fddd1abe1ff5f58303d1d4da0c9de9ef7a1f81b9c33b919107'),
}


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def digest(data):
    return sha256(data).hexdigest()


def path(key):
    return Path('crates/ryupy-' + key)


def regular(file):
    if (not file.is_file() or file.resolve() != file.absolute()
            or file.stat().st_nlink != 1 or file.stat().st_mode & 0o111):
        raise RuntimeError(('不是独立普通源码', file))
    return file.read_bytes()


def transform(out):
    def edit(key, anchor, replacement):
        if out[key].count(anchor) != 1:
            raise ValueError(('锚点不唯一', key, anchor))
        out[key] = out[key].replace(anchor, replacement)

    for arm,opt in [('hir','[]'),('driver','["ryupy-hir/ordered-sibling-contract"]')]:
        edit(arm+'/Cargo.toml','[features]','[features]\n# 只允许逐语句有序导入的隔离 MIR 合同；不开放产品发射。\nordered-sibling-contract = '+opt)
    edit('driver/src/lib.rs','mod test_temp;', '''mod test_temp;

#[cfg(all(test, target_os = "linux", feature = "ordered-sibling-contract"))]
mod ordered_sibling_tests;''')
    edit('hir/src/lib.rs','pub mod legacy_star;','pub mod legacy_star;\npub mod ordered_sibling;')
    edit('hir/src/hir.rs','''/// None 为普通导入；Some 指明运行时是否必须有显式 __all__。
        star_explicit: Option<bool>,''','''/// 旧槽计划与实例有序操作互斥；后者不携带猜测的导出名。
        star_explicit: Option<crate::ordered_sibling::Star>,''')
    edit('hir/src/scope.rs','    pub(crate) package_key_guards: bool,','''    pub(crate) package_key_guards: bool,
    pub(crate) ordered: crate::ordered_sibling::Sites,''')
    # 保持旧调用名与形参；把额外参数只留给内层函数。
    p = 'hir/src/lower.rs'
    s = out[p]
    start = '/// 只有 driver'
    end = '    if info.instance_globals {'
    if s.count(start) != 1 or s.count(end) != 1:
        raise ValueError('模块入口锚点不唯一')
    header = s[s.index(start):s.index(end)]
    inner = header.split('\n', 1)[1].replace('pub fn lower_legacy_source', 'fn lower_source')
    inner = inner.replace('    package_key_guards: bool,',
                          '    package_key_guards: bool,\n    ordered: crate::ordered_sibling::Sites,')
    edit(p, header, inner)
    edit(p, '    let mut global_scope = GlobalScope {',
         '    let mut global_scope = GlobalScope {\n        ordered,')
    edit(p, 'pub use entry::{lower_module, lower_module_with_native_exceptions, lower_module_with_stars};',
         'pub use entry::*;')
    p = 'hir/src/lower_entry.rs'
    edit(p, '//! 不启用包键守卫的 HIR 入口。', '//! HIR 入口：默认不签发包守卫或实例有序导入。')
    edit(p, 'ParsedModule, lower_legacy_source', 'ParsedModule')
    out[p] += '\n' + header + '''    super::lower_source(
        parsed,
        info,
        source,
        native_exceptions,
        leaves,
        package_key_guards,
        Default::default(),
    )
}

/// 调用方必须用同一不可变图签发所有来源；该入口仅产生不可链接的候选。
#[cfg(feature = "ordered-sibling-contract")]
pub fn lower_ordered_contract(
    parsed: &ParsedModule,
    info: &ModuleInfo,
    source: &str,
    graph: &crate::ordered_sibling::Graph<'_>,
    siblings: &[(String, ryupy_base::FileId)],
) -> (Module, Vec<Diagnostic>) {
    let sites = crate::ordered_sibling::sites(parsed, info, source, graph, siblings);
    super::lower_source(parsed, info, source, &[], &Default::default(), false, sites)
}
'''
    edit('hir/src/imports_lower.rs','''                        if self.module_scope
                            && let Some(plan) = self.global_scope.star_imports.get(&from.range)''','''                        if self.module_scope && self.global_scope.instance_globals
                            && let Some(site) = self.global_scope.ordered.get(&from.range)
                        {
                            star_explicit = Some(crate::ordered_sibling::Star::Ordered(site.clone()));
                            continue;
                        }
                        if self.module_scope
                            && let Some(plan) = self.global_scope.star_imports.get(&from.range)''')
    edit('hir/src/imports_lower.rs','Some(plan.explicit)','Some(crate::ordered_sibling::Star::Legacy(plan.explicit))')
    edit('mir/src/runtime_fn.rs','    InstanceDirectGlobals,','''    InstanceDirectGlobals,
    /// 仅未链接的实验合同。当前所有 CIL 出口须在声明前拒绝。
    InstanceOrderedSibling,''')
    edit('mir/src/build_stmts.rs','                // 在初始化任何依赖之前开启首次发布日志','''                if let Some(ryupy_hir::ordered_sibling::Star::Ordered(site)) = star_explicit {
                    self.build_ordered_sibling(stmt, site);
                    return;
                }
                // 在初始化任何依赖之前开启首次发布日志''')
    edit('mir/src/build_stmts.rs','if let Some(explicit) = star_explicit {','if let Some(ryupy_hir::ordered_sibling::Star::Legacy(explicit)) = star_explicit {')
    edit('mir/src/build_relative_import.rs',"impl FunctionBuilder<'_> {","""impl FunctionBuilder<'_> {
    pub(crate) fn build_ordered_sibling(
        &mut self,
        stmt: &ryupy_hir::Stmt,
        site: &ryupy_hir::ordered_sibling::Site,
    ) {
        if self.current_hir_fn == self.hir.main
            && !self.hir.legacy_facade
            && let Some(state) = self.module_state
            && site.matches(self.hir, stmt)
        {
            self.push_stmt(Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceOrderedSibling),
                args: vec![
                    Operand::Local(state),
                    Operand::Const(Constant::Str(site.member().to_owned())),
                ],
            }));
        } else {
            self.diagnostics.push(
                ryupy_base::Diagnostic::error(
                    ryupy_base::Span::new(self.hir.file, stmt.range),
                    "有序导入的原始实例、范围或相对目标不一致",
                )
                .with_code("E0300"),
            );
        }
    }
""")
    edit('mir/src/fixed_runtime_abi.rs','    if runtime == RuntimeFn::PackageKeyGuard {\n        return Some','''    if runtime == RuntimeFn::InstanceOrderedSibling {
        return Some((&[MirType::Dynamic, MirType::Str], MirType::Unit));
    }
    if runtime == RuntimeFn::PackageKeyGuard {
        return Some''')
    edit('mir/src/fixed_runtime_abi.rs','    if runtime == RuntimeFn::PackageKeyGuard {\n        return matches!','''    if runtime == RuntimeFn::InstanceOrderedSibling {
        return matches!(args, [Operand::Local(_), Operand::Const(Constant::Str(name))]
            if ryupy_hir::ordered_sibling::member_name(name));
    }
    if runtime == RuntimeFn::PackageKeyGuard {
        return matches!''')
    edit('mir/src/validate_instance_module.rs','                    crate::provider_import::validate(function, value, errors);','''                    crate::provider_import::validate(function, value, errors);
                    if let Rvalue::Call {
                        callee: Callee::Runtime(RuntimeFn::InstanceOrderedSibling),
                        args,
                    } = value
                        && (id != program.entry
                            || !matches!(stmt, Statement::Eval(_))
                            || function.module_state_source
                                != Some(InstanceStateSource::ModuleEntryParameter)
                            || !caps.relative_from_import
                            || !caps.ordinary_name_handlers
                            || caps.entry_namespace
                            || caps.provider_namespace
                            || caps.aot_class_guards
                            || caps.direct_globals != caps.package_globals
                            || !matches!(args.first(), Some(Operand::Local(s)) if Some(*s) == function.module_state))
                    {
                        errors.push(format!("函数 `{}` 的有序导入必须使用模块入口实例", function.name));
                    }''')
    edit('mir/src/validate_instance_module.rs','                                | RuntimeFn::InstanceImportGuard','                                | RuntimeFn::InstanceOrderedSibling\n                                | RuntimeFn::InstanceImportGuard')
    edit('mir/src/validate_exports.rs','    let mut errors = Vec::new();','''    let mut errors = Vec::new();
    // 未接线的实例有序导入不属于任何产品 ABI。手写 MIR 也须在 CIL 声明前拒绝。
    use crate::{Callee, RuntimeFn, Rvalue, Statement};
    for (_, function) in program.functions.iter() {
        for (_, block) in function.body.blocks.iter() {
            for stmt in &block.stmts {
                if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt
                    && matches!(
                        value,
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::InstanceOrderedSibling),
                            ..
                        } | Rvalue::CallWithArgs {
                            callee: RuntimeFn::InstanceOrderedSibling,
                            ..
                        }
                    )
                {
                    errors.push("有序星号仅允许未链接的 MIR 合同验证".into());
                }
            }
        }
    }''')
    edit('codegen-cil/src/stackify_runtime.rs','        RuntimeFn::InstanceRelativeImport =>','''        RuntimeFn::InstanceOrderedSibling => {
            unreachable!("validate_linked_exports 已拒绝实验有序导入")
        }
        RuntimeFn::InstanceRelativeImport =>''')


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


def audit():
    changed = set(git('diff', '--name-only', '--no-renames', 'HEAD').splitlines())
    extra = set(git('ls-files', '--others').splitlines())
    modified = {str(path(k)) for k, (a, _) in HASHES.items() if a is not None}
    added = {str(path(k)) for k, (a, _) in HASHES.items() if a is None}
    if len(modified) != 16 or len(added) != 3 or changed != modified or extra != added:
        raise RuntimeError(('试验文件超出或缺少白名单', changed ^ modified, extra ^ added))
    if git('diff', '--cached', '--name-only') or git('diff', '--summary', 'HEAD'):
        raise RuntimeError('索引或文件类型改变')
    git('diff', '--check', 'HEAD')
    for key, (before, after) in HASHES.items():
        if digest(regular(path(key))) != after:
            raise RuntimeError(('输出不再匹配', key))
        print(key, before, after)


def check_root():
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    root = Path.cwd()
    if root != temp / 'ordered-contract' or root in HERE.parents or not (root / '.git').is_file():
        raise RuntimeError('只能在临时分离工作树执行')
    if git('rev-parse', '--abbrev-ref', 'HEAD') != 'HEAD':
        raise RuntimeError('不允许可写分支')
    if git('rev-parse', 'HEAD', 'HEAD^{tree}').splitlines() != [BASE, TREE]:
        raise RuntimeError('不是指定提交及整树')
    if digest(regular(Path('Cargo.lock'))) != LOCK:
        raise RuntimeError('依赖锁改变')


def main():
    mode, = sys.argv[1:]
    check_root()
    if mode == 'prepare':
        if git('status', '--porcelain', '--ignored'):
            raise RuntimeError('初始树不干净')
        for key, code in plan().items():
            path(key).write_bytes(code.encode())
    elif mode != 'audit':
        raise ValueError(mode)
    audit()


if __name__ == '__main__':
    main()
