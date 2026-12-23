//! 原生具名导入的机械 CIL 签名；不在后端决定包身份或从源码猜测操作。
use dotnetdll::prelude::*;
pub(crate) struct NamedImportRefs {
    pub legacy: MethodRefIndex,
    pub linked: MethodRefIndex,
    pub prepare: MethodRefIndex,
    pub read: MethodRefIndex,
}
impl NamedImportRefs {
    pub(crate) fn new(res: &mut Resolution<'static>, modules: &MethodType) -> Self {
        let modules = modules.clone();
        Self {
            legacy: res.push_method_reference(
                method_ref! { static object @modules::ImportAttr(string, string) },
            ),
            linked: res.push_method_reference(method_ref! { static object @modules::ReadLinkedPackageMember(string, string) }),
            prepare: res.push_method_reference(
                method_ref! { static object @modules::PrepareFrozenFromList(string, object[], object[]) },
            ),
            read: res.push_method_reference(
                method_ref! { static object @modules::ReadNativeFromList(object, string) },
            ),
        }
    }
}
