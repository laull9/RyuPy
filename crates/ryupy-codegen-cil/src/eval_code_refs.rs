//! eval 不从同名字符串/孤立读取签发能力：闭图必须同时有真实的读取和成功冻结的 compile 站点。
use ryupy_mir::{
    Callee, Constant, LinkedProgram, ModuleExecutionKind, Operand, RuntimeFn, Rvalue, Statement,
};

pub(super) fn requested(v: &Rvalue) -> bool {
    if matches!(v,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}
        if matches!(args.as_slice(),[Operand::Const(Constant::Str(tag)),Operand::Array(pos),Operand::Array(k),Operand::Array(a)]
            if tag=="@getattr-eval-call" && k.is_empty()&&a.is_empty()&&matches!(pos.as_slice(),[Operand::Local(_),_,_]|[Operand::Local(_),_,_,_])))
    {
        return true;
    }
    matches!(v,Rvalue::Call{callee:Callee::Runtime(RuntimeFn::DynBuiltin),args}
        if matches!(args.first(),Some(Operand::Const(Constant::Str(s))) if matches!(s.as_str(),"@eval-callable-value"|"@imported-eval-value")))
        && super::static_exec_refs::callable_value(v).is_some()
}
pub(super) fn admitted(p: &LinkedProgram) -> bool {
    fn sites(p: &LinkedProgram) -> impl Iterator<Item = &Rvalue> {
        p.functions.iter().flat_map(|(_, f)| {
            f.body.blocks.iter().flat_map(|(_, b)| {
                b.stmts.iter().filter_map(|s| match s {
                    Statement::Assign { value, .. } | Statement::Eval(value) => Some(value),
                    _ => None,
                })
            })
        })
    }
    if p.external_provider.is_some() || p.trace_product.is_some() || !sites(p).any(requested) {
        return false;
    }
    #[cfg(feature = "native-source-companion")]
    if generated_companion_admitted(p) {
        return true;
    }
    sites(p).any(|v| {
        let Rvalue::Call {
            callee: Callee::Runtime(RuntimeFn::DynBuiltin),
            args,
        } = v
        else {
            return false;
        };
        let [
            Operand::Const(Constant::Str(op)),
            Operand::Array(pos),
            Operand::Array(k),
            Operand::Array(a),
        ] = args.as_slice()
        else {
            return false;
        };
        let [
            Operand::Const(Constant::Str(token)),
            Operand::Local(_),
            Operand::Const(Constant::Str(_)),
            Operand::Const(Constant::Str(file)),
            Operand::Const(Constant::Str(mode)),
        ] = pos.as_slice()
        else {
            return false;
        };
        op == "@compile-unit"
            && k.is_empty()
            && a.is_empty()
            && matches!(mode.as_str(),"exec"|"eval")
            && token.parse::<u32>().ok().is_some_and(|id| {
                p.modules.iter().any(|(_, m)| {
                    matches!(m.execution,ModuleExecutionKind::CompiledExec{slot,expression,..} if slot==id && expression==(mode=="eval"))
                        && m.file == *file
                })
            })
    })
}

// 仅已经通过MIR独立私有调用边/ABI校验的伴生体可以提供新的eval准入。
// 来源为真实入口所属表、实际已链接成功的exec单元slot、原文字节hash及真实filename；
// 失败/语法拒绝、普通五参旧路径及同名字符串不进入此分支。运行时eval仍验证actual code与字典。
#[cfg(feature = "native-source-companion")]
fn generated_companion_admitted(p: &LinkedProgram) -> bool {
    use ryupy_mir::{FunctionCore, source_provenance::for_function};
    use sha2::{Digest, Sha256};
    let Some(entry) = p
        .modules
        .iter()
        .find_map(|(id, m)| (id == p.entry).then_some(m))
    else {
        return false;
    };
    if entry.execution != ModuleExecutionKind::LegacySingleton || entry.is_package {
        return false;
    }
    let Some(owner) = for_function(&p.globals, entry.init) else {
        return false;
    };
    p.functions.iter().any(|(id, f)| {
        let FunctionCore::SourceProofCompanion {
            source,
            actual_generator,
            origin_generator,
            ..
        } = f.core
        else {
            return false;
        };
        if for_function(&p.globals, id) != Some(owner) || f.module_state.is_some() {
            return false;
        }
        f.body
            .blocks
            .iter()
            .flat_map(|(_, b)| b.stmts.iter())
            .any(|s| {
                let (Statement::Assign { value, .. } | Statement::Eval(value)) = s else {
                    return false;
                };
                let Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::DynBuiltin),
                    args,
                } = value
                else {
                    return false;
                };
                let [
                    Operand::Const(Constant::Str(op)),
                    Operand::Array(pos),
                    Operand::Array(k),
                    Operand::Array(a),
                ] = args.as_slice()
                else {
                    return false;
                };
                let [
                    Operand::Const(Constant::Str(token)),
                    Operand::Local(_),
                    Operand::Const(Constant::Str(text)),
                    Operand::Const(Constant::Str(file)),
                    Operand::Const(Constant::Str(mode)),
                    Operand::Local(actual_source),
                    Operand::Local(actual),
                    Operand::Local(origin),
                ] = pos.as_slice()
                else {
                    return false;
                };
                if op != "@compile-generated-unit"
                    || mode != "exec"
                    || !k.is_empty()
                    || !a.is_empty()
                    || *actual_source != source
                    || *actual != actual_generator
                    || *origin != origin_generator
                {
                    return false;
                }
                let Ok(slot) = token.parse::<u32>() else {
                    return false;
                };
                let digest: [u8; 32] = Sha256::digest(text.as_bytes()).into();
                linked_recipe(p, slot, file, digest)
            })
    })
}
#[cfg(feature = "native-source-companion")]
fn linked_recipe(p: &LinkedProgram, slot: u32, file: &str, digest: [u8; 32]) -> bool {
    let mut units = p.modules.iter().filter(
        |(_, m)| matches!(m.execution,ModuleExecutionKind::CompiledExec{slot:s,..} if s==slot),
    );
    let Some((_, unit)) = units.next() else {
        return false;
    };
    units.next().is_none()
        && unit.file == file
        && matches!(unit.execution,ModuleExecutionKind::CompiledExec{source_sha256,expression:false,..}
            if source_sha256==digest)
}

#[cfg(all(test, feature = "native-source-companion"))]
mod generated_tests {
    use super::*;
    use sha2::{Digest, Sha256};

    #[test]
    fn exact_slot_hash_filename_and_mode_required_with_no_duplicate_units() {
        let mut p = crate::exact_i64_tests::program();
        let source: [u8; 32] = Sha256::digest(b"result=base+1").into();
        let mut unit = p.modules[p.entry].clone();
        unit.file = "generated.py".into();
        unit.execution = ModuleExecutionKind::CompiledExec {
            slot: 17,
            source_sha256: source,
            expression: false,
        };
        let id = p.modules.alloc(unit.clone());
        assert!(linked_recipe(&p, 17, "generated.py", source));
        assert!(!linked_recipe(&p, 18, "generated.py", source));
        assert!(!linked_recipe(&p, 17, "renamed.py", source));
        assert!(!linked_recipe(&p, 17, "generated.py", [0; 32]));
        p.modules[id].execution = ModuleExecutionKind::CompiledExec {
            slot: 17,
            source_sha256: source,
            expression: true,
        };
        assert!(!linked_recipe(&p, 17, "generated.py", source));
        p.modules[id] = unit.clone();
        p.modules.alloc(unit);
        assert!(!linked_recipe(&p, 17, "generated.py", source));
        // 不存在实际private source owner的手工模块即使有真实hash/slot也不能获取权限。
        assert!(!generated_companion_admitted(&p));
    }
}
