//! 普通运行时基类与类命名空间的CLR方法引用；Python能力边界由运行时负责。
use dotnetdll::prelude::*;
pub(crate) struct ClassRefs {
    #[cfg(feature = "native-abc-views")]
    pub prepare_view: MethodRefIndex,
    #[cfg(feature = "native-type-factory")]
    pub prepare_owned_type: MethodRefIndex,
    #[cfg(feature = "native-type-factory")]
    pub capture_owned_type_call: MethodRefIndex,
    pub prepare_sibling: MethodRefIndex,
    pub prepare_ordinary_mi: MethodRefIndex,
    #[cfg(feature = "native-int-subclass")]
    pub prepare_int_layout: MethodRefIndex,
    pub prepare_runtime_derived: MethodRefIndex,
    pub foreign_prepare: MethodRefIndex,
    pub lexical_prepare: MethodRefIndex,
    pub lexical_named_tuple: MethodRefIndex,
    pub lexical_finish: MethodRefIndex,
    pub definition_abort: MethodRefIndex,
    pub lexical_contains: MethodRefIndex,
    pub lexical_get: MethodRefIndex,
    pub lexical_set: MethodRefIndex,
    pub begin_type_keywords: MethodRefIndex,
    pub capture_type_keyword: MethodRefIndex,
    pub validate: MethodRefIndex,
    pub namespace_contains: MethodRefIndex,
}
impl ClassRefs {
    pub(crate) fn build(res: &mut Resolution<'static>, runtime: AssemblyRefIndex) -> Self {
        let ty = res.push_type_reference(type_ref! { RyuPy.Runtime.PyRuntimeBases in #runtime });
        let ty: MethodType = BaseType::class(ty).into();
        let ops = res.push_type_reference(type_ref! { RyuPy.Runtime.PyOps in #runtime });
        let ops: MethodType = BaseType::class(ops).into();
        let factory =
            res.push_type_reference(type_ref! { RyuPy.Runtime.PyLexicalClassFactory in #runtime });
        let factory: MethodType = BaseType::class(factory).into();
        Self {
            #[cfg(feature = "native-abc-views")]
            prepare_view: res.push_method_reference(
                method_ref! { static object @ops::PrepareNativeViewClass(string, object[], string) },
            ),
            #[cfg(feature = "native-type-factory")]
            prepare_owned_type: res.push_method_reference(
                method_ref! { static object @factory::PrepareOwned(string, object[], object[], long) },
            ),
            #[cfg(feature = "native-type-factory")]
            capture_owned_type_call: res.push_method_reference(
                method_ref! { static object @factory::CaptureOwnedTypeCall(object, long) },
            ),
            prepare_sibling: res.push_method_reference(
                method_ref! { static object @ops::PrepareSiblingClass(string, object[], string) },
            ),
            prepare_ordinary_mi: res.push_method_reference(
                method_ref! { static object @ops::PrepareOrdinaryMiClass(string, object[]) },
            ),
            #[cfg(feature = "native-int-subclass")]
            prepare_int_layout: res.push_method_reference(
                method_ref! { static object @ops::PrepareIntSubclass(string, object[]) },
            ),
            prepare_runtime_derived: res.push_method_reference(
                method_ref! { static object @ops::PrepareRuntimeDerivedClass(string, object[]) },
            ),
            foreign_prepare: res.push_method_reference(
                method_ref! { static object @factory::Begin(string, string, object[]) },
            ),
            lexical_prepare: res.push_method_reference(
                method_ref! { static object @factory::PrepareLexical(string, string, object, object[]) },
            ),
            lexical_named_tuple: res.push_method_reference(
                method_ref! { static object @factory::PrepareNamedTuple(string, string, object, object) },
            ),
            lexical_finish: res
                .push_method_reference(method_ref! { static object @factory::Finish(object) }),
            definition_abort: res
                .push_method_reference(method_ref! { static void @factory::Abort(object) }),
            lexical_contains: res.push_method_reference(
                method_ref! { static bool @factory::NamespaceContains(object, string) },
            ),
            lexical_get: res.push_method_reference(
                method_ref! { static object @factory::NamespaceGet(object, string) },
            ),
            lexical_set: res.push_method_reference(
                method_ref! { static void @factory::NamespaceSet(object, string, object) },
            ),
            begin_type_keywords: res.push_method_reference(
                method_ref! { static object @ops::BeginTypeKeywords(bool, object) },
            ),
            capture_type_keyword: res.push_method_reference(
                method_ref! { static object @ops::CaptureTypeKeyword(object, string, object) },
            ),
            validate: if cfg!(feature = "native-utf8-buffer-subclass") {
                res.push_method_reference(method_ref! { static object @ty::ValidateUtf8Declaration(object) })
            } else {
                res.push_method_reference(method_ref! { static object @ty::Validate(object) })
            },
            namespace_contains: res.push_method_reference(
                method_ref! { static bool @ops::ClassNamespaceContains(object, string) },
            ),
        }
    }
}
