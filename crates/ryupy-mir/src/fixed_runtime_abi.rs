//! 中性固定ABI的统一入口；分域签名留在专属模块，避免验证器继续堆叠并复制匹配表。
use crate::{Constant, MirType, Operand, RuntimeFn};
pub(crate) fn signature(runtime: RuntimeFn) -> Option<(&'static [MirType], MirType)> {
    if runtime == RuntimeFn::OpenDeletionFlowStar {
        return Some((&[MirType::Str], MirType::Unit));
    }
    if runtime == RuntimeFn::RecordDeletionFlowStar {
        return Some((&[MirType::Str, MirType::Str], MirType::Unit));
    }
    if runtime == RuntimeFn::ImportDeletionFlowStar {
        return Some((
            &[
                MirType::Str,
                MirType::Str,
                MirType::Str,
                MirType::Bool,
                MirType::Dynamic,
            ],
            MirType::Unit,
        ));
    }
    if runtime == RuntimeFn::ReadLinkedPackageMember {
        return Some((&[MirType::Str, MirType::Str], MirType::Dynamic));
    }
    if runtime == RuntimeFn::PrepareNativeFromList {
        return Some((
            &[MirType::Str, MirType::Dynamic, MirType::Dynamic],
            MirType::Dynamic,
        ));
    }
    if runtime == RuntimeFn::FrozenRelativeFromList {
        return Some((
            &[
                MirType::Dynamic,
                MirType::Str,
                MirType::I64,
                MirType::Dynamic,
                MirType::Str,
                MirType::Dynamic,
            ],
            MirType::Dynamic,
        ));
    }
    if runtime == RuntimeFn::ReadFrozenRelative {
        return Some((
            &[MirType::Dynamic, MirType::Dynamic, MirType::Str],
            MirType::Dynamic,
        ));
    }
    if runtime == RuntimeFn::ReadNativeFromList {
        return Some((&[MirType::Dynamic, MirType::Str], MirType::Dynamic));
    }
    if runtime == RuntimeFn::WithCause {
        return Some((&[MirType::Dynamic, MirType::Dynamic], MirType::Dynamic));
    }
    if runtime == RuntimeFn::PackageKeyGuard {
        return Some((&[MirType::Str, MirType::Str, MirType::Bool], MirType::Bool));
    }
    if matches!(
        runtime,
        RuntimeFn::InstanceImportStar
            | RuntimeFn::InstanceImportStableStar
            | RuntimeFn::InstanceImportOrderedStar
            | RuntimeFn::InstancePublishOrderedName
            | RuntimeFn::InstanceReadOrderedParent
    ) {
        return Some((
            &[MirType::Dynamic, MirType::Str, MirType::Str],
            MirType::Unit,
        ));
    }
    if runtime == RuntimeFn::InstanceImportReceiverStar {
        return Some((
            &[
                MirType::Dynamic,
                MirType::Str,
                MirType::I64,
                MirType::I64,
                MirType::I64,
                MirType::Str,
            ],
            MirType::Unit,
        ));
    }
    if runtime == RuntimeFn::InstanceFinishSubclassCell {
        return Some((&[MirType::Dynamic, MirType::Dynamic], MirType::Unit));
    }
    if runtime == RuntimeFn::BeginTypeKeywords {
        return Some((&[MirType::Bool, MirType::Dynamic], MirType::Dynamic));
    }
    if runtime == RuntimeFn::CaptureTypeKeyword {
        return Some((
            &[MirType::Dynamic, MirType::Str, MirType::Dynamic],
            MirType::Dynamic,
        ));
    }
    if runtime == RuntimeFn::FunctionIntrospectionKind {
        return Some((&[MirType::Dynamic, MirType::I64], MirType::Unit));
    }
    crate::trace_product_abi::signature(runtime)
        .or_else(|| crate::lexical_class_abi::signature(runtime))
        .or_else(|| crate::async_iteration_abi::signature(runtime))
        .or_else(|| crate::provider_import::signature(runtime))
}

pub(crate) fn valid_values(runtime: RuntimeFn, args: &[Operand]) -> bool {
    let owner = |s: &str| !s.is_empty() && !s.contains(['.', '\0']);
    let public = |s: &str| {
        s.starts_with(|c: char| c.is_ascii_alphabetic())
            && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
    };
    if runtime == RuntimeFn::InstanceImportReceiverStar {
        return matches!(args,[Operand::Local(_),Operand::Const(Constant::Str(o)),
            Operand::Const(Constant::I64(ordinal)),Operand::Const(Constant::I64(start)),
            Operand::Const(Constant::I64(end)),Operand::Const(Constant::Str(s))]
            if owner(o) && owner(s) && o!=s && *ordinal>=0 && *start>=0 && end>start);
    }
    if runtime == RuntimeFn::OpenDeletionFlowStar {
        return matches!(args,[Operand::Const(Constant::Str(o))] if owner(o));
    }
    if runtime == RuntimeFn::RecordDeletionFlowStar {
        return matches!(args,[Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(n))] if owner(o) && public(n));
    }
    if runtime == RuntimeFn::ImportDeletionFlowStar {
        return matches!(args,[Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(source)),Operand::Const(Constant::Str(pkg)),Operand::Const(Constant::Bool(false)),Operand::Array(names)] if owner(o) && owner(source) && o!=source && pkg.is_empty() && names.iter().all(|n| matches!(n,Operand::Const(Constant::Str(key)) if public(key))));
    }
    if runtime == RuntimeFn::ReadLinkedPackageMember {
        return matches!(args,[Operand::Const(Constant::Str(package)),Operand::Const(Constant::Str(member))] if package.split('.').all(|part| !part.is_empty() && !part.contains('\0')) && !member.is_empty() && !member.starts_with("__") && !member.contains(['.','\0']));
    }
    if runtime == RuntimeFn::CaptureLinkedQualifiedBase {
        return matches!(args,[_,Operand::Const(Constant::Str(module)),Operand::Const(Constant::Str(member))]
            if !module.is_empty() && !module.contains(['.','\0']) && !member.is_empty() && !member.starts_with("__") && !member.contains(['.','\0']));
    }
    if runtime == RuntimeFn::CaptureLinkedFunctionValue {
        return matches!(args,[_,Operand::Const(Constant::Str(name)),Operand::Const(Constant::Str(module)),Operand::Const(Constant::Str(def))]
            if [name,module,def].iter().all(|s|!s.is_empty() && !s.contains('\0')) && !name.starts_with("__") && !def.starts_with("__"));
    }
    if matches!(
        runtime,
        RuntimeFn::CaptureLinkedNamespaceValue | RuntimeFn::PublishLinkedFunction
    ) {
        return matches!(args, [_, Operand::Const(Constant::Str(name))]
            if !name.is_empty() && !name.starts_with("__") && !name.contains('\0'));
    }
    if matches!(
        runtime,
        RuntimeFn::PublishLinkedSetterHelper | RuntimeFn::ConstructLinkedSetterValue
    ) {
        return matches!(args, [Operand::Local(_), Operand::Const(Constant::Str(name)), Operand::Const(Constant::Str(token))]
            if !name.is_empty() && !name.starts_with("__") && !name.contains('\0')
                && token.split_once(':').is_some_and(|(a,b)| a.parse::<u32>().ok().zip(b.parse::<u32>().ok()).is_some_and(|(x,y)| x < y)));
    }
    if runtime == RuntimeFn::CaptureLinkedPropertySetter {
        return matches!(args,[Operand::Local(_),Operand::Const(Constant::Str(name))]
            if !name.is_empty() && !name.starts_with("__") && !name.contains('\0'));
    }
    if runtime == RuntimeFn::CaptureLinkedDescriptor {
        return matches!(args, [_, Operand::Const(Constant::Str(name)), Operand::Const(Constant::Bool(_))]
            if !name.is_empty() && !name.starts_with("__") && !name.contains('\0'));
    }
    #[cfg(feature = "native-type-factory")]
    if runtime == RuntimeFn::PrepareOwnedType {
        return matches!(args,[Operand::Const(Constant::Str(name)),Operand::Array(bases),Operand::Array(explicit),Operand::Const(Constant::I64(0..))]
        if !name.is_empty() && matches!(bases.as_slice(),[]|[Operand::Local(_)])
        && explicit.len() <= 3 && explicit.iter().all(|op| matches!(op,Operand::Local(_))));
    }
    #[cfg(feature = "native-type-factory")]
    if runtime == RuntimeFn::CaptureOwnedTypeCall {
        return matches!(
            args,
            [Operand::Local(_), Operand::Const(Constant::I64(0..))]
        );
    }
    #[cfg(feature = "native-int-subclass")]
    if runtime == RuntimeFn::PrepareIntSubclass {
        return matches!(args, [Operand::Const(Constant::Str(name)), Operand::Array(bases)]
            if !name.is_empty() && matches!(bases.as_slice(), [Operand::Local(_)]));
    }
    if matches!(
        runtime,
        RuntimeFn::PrepareNativeFromList | RuntimeFn::FrozenRelativeFromList
    ) {
        let frozen = match (runtime, args) {
            (
                RuntimeFn::PrepareNativeFromList,
                [
                    Operand::Const(Constant::Str(t)),
                    Operand::Array(names),
                    Operand::Array(absent),
                ],
            ) if !t.is_empty() => Some((names, absent)),
            (
                RuntimeFn::FrozenRelativeFromList,
                [
                    Operand::Local(_),
                    Operand::Const(Constant::Str(_)),
                    Operand::Const(Constant::I64(1..)),
                    Operand::Array(names),
                    Operand::Const(Constant::Str(t)),
                    Operand::Array(absent),
                ],
            ) if !t.is_empty() => Some((names, absent)),
            _ => None,
        };
        return frozen.is_some_and(|(names,absent)| !names.is_empty()
            && names.iter().all(|n| matches!(n,Operand::Const(Constant::Str(name)) if !name.is_empty() && name != "*"))
            && absent.iter().all(|s| matches!(s, Operand::Const(Constant::Str(a)) if names.iter().any(|n| matches!(n,Operand::Const(Constant::Str(b)) if a==b)))));
    }
    if runtime == RuntimeFn::ReadNativeFromList {
        return matches!(args,[Operand::Local(_),Operand::Const(Constant::Str(name))] if !name.is_empty() && name != "*");
    }
    if runtime == RuntimeFn::PackageKeyGuard {
        return matches!(args, [Operand::Const(Constant::Str(owner)), Operand::Const(Constant::Str(key)), Operand::Const(Constant::Bool(_))]
            if !owner.is_empty() && key.starts_with(|c: char| c.is_ascii_alphabetic())
            && key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_'));
    }
    runtime != RuntimeFn::FunctionIntrospectionKind
        || matches!(args.get(1), Some(Operand::Const(Constant::I64(0..=4))))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn package_guard_uses_only_frozen_owner_key_and_polarity() {
        let guard = RuntimeFn::PackageKeyGuard;
        let string = |s: &str| Operand::Const(Constant::Str(s.to_owned()));
        let check = |owner: &str, key: &str, last| {
            valid_values(guard, &[string(owner), string(key), Operand::Const(last)])
        };
        assert_eq!(
            signature(guard).unwrap(),
            (
                &[MirType::Str, MirType::Str, MirType::Bool][..],
                MirType::Bool
            )
        );
        assert!(check("p.api", "key_2", Constant::Bool(false)));
        assert!(check("p.api", "key_2", Constant::Bool(true)));
        assert!(!check("p", "x", Constant::I64(0)));
        assert!(!check("", "x", Constant::Bool(true)));
        assert!(!valid_values(guard, &[string("p"), string("x")]));
        for key in ["", "0", "__doc__", "__spec__", "x.y", "x\0"] {
            assert!(!check("p", key, Constant::Bool(true)));
        }
    }

    #[test]
    fn function_kind_requires_a_frozen_known_encoding() {
        for kind in 0..=4 {
            assert!(valid_values(
                RuntimeFn::FunctionIntrospectionKind,
                &[
                    Operand::Const(Constant::None),
                    Operand::Const(Constant::I64(kind))
                ]
            ));
        }
        for kind in [-1, 5, i64::MAX] {
            assert!(!valid_values(
                RuntimeFn::FunctionIntrospectionKind,
                &[
                    Operand::Const(Constant::None),
                    Operand::Const(Constant::I64(kind))
                ]
            ));
        }
    }
}
