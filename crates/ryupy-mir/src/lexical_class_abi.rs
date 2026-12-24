//! 词法类工厂的固定CLR ABI；namespace为私有frame，不能与旧PyClass参数混用。
use crate::{MirType, RuntimeFn};
pub(crate) fn signature(runtime: RuntimeFn) -> Option<(&'static [MirType], MirType)> {
    use MirType::{Bool, Dynamic, Str, Unit};
    Some(match runtime {
        RuntimeFn::PrepareOrdinaryMiClass | RuntimeFn::PrepareRuntimeDerivedClass => {
            (&[Str, Dynamic], Dynamic)
        }
        #[cfg(feature = "native-abc-views")]
        RuntimeFn::PrepareNativeViewClass => (&[Str, Dynamic, Str], Dynamic),
        #[cfg(feature = "native-int-subclass")]
        RuntimeFn::PrepareIntSubclass => (&[Str, Dynamic], Dynamic),
        RuntimeFn::PrepareSiblingClass => (&[Str, Dynamic, Str], Dynamic),
        RuntimeFn::ForeignClassPrepare => (&[Str, Str, Dynamic], Dynamic),
        RuntimeFn::LexicalClassPrepare | RuntimeFn::LexicalNamedTuplePrepare => {
            (&[Str, Str, Dynamic, Dynamic], Dynamic)
        }
        #[cfg(feature = "native-type-factory")]
        RuntimeFn::PrepareOwnedType => (&[Str, Dynamic, Dynamic, MirType::I64], Dynamic),
        #[cfg(feature = "native-type-factory")]
        RuntimeFn::CaptureOwnedTypeCall => (&[Dynamic, MirType::I64], Dynamic),
        RuntimeFn::LexicalClassFinish => (&[Dynamic], Dynamic),
        RuntimeFn::ClassDefinitionAbort => (&[Dynamic], Unit),
        RuntimeFn::LexicalNamespaceContains => (&[Dynamic, Str], Bool),
        RuntimeFn::LexicalNamespaceGet | RuntimeFn::CaptureLinkedNamespaceValue => {
            (&[Dynamic, Str], Dynamic)
        }
        RuntimeFn::PublishLinkedSetterHelper => (&[Dynamic, Str, Str], Unit),
        RuntimeFn::ConstructLinkedSetterValue => (&[Dynamic, Str, Str], Dynamic),
        RuntimeFn::PublishLinkedFunction => (&[Dynamic, Str], Unit),
        RuntimeFn::CaptureLinkedQualifiedBase => (&[Dynamic, Str, Str], Dynamic),
        RuntimeFn::CaptureLinkedFunctionValue => (&[Dynamic, Str, Str, Str], Dynamic),
        RuntimeFn::CaptureLinkedPropertySetter => (&[Dynamic, Str], Dynamic),
        RuntimeFn::CaptureLinkedDescriptor => (&[Dynamic, Str, Bool], Dynamic),
        RuntimeFn::LexicalNamespaceSet => (&[Dynamic, Str, Dynamic], Unit),
        _ => return None,
    })
}
