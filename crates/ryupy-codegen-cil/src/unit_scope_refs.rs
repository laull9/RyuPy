//! 仅为链接器签发的独立 exec 入口切换名称读写；函数主体与普通模块仍绑定原 ABI。
use crate::stackify_refs::RuntimeRefs;
use dotnetdll::prelude::*;
use rustc_hash::{FxHashMap, FxHashSet};
use ryupy_mir::{FnId, LinkedProgram, ModuleExecutionKind};

pub(crate) struct Refs {
    pub register: MethodRefIndex,
    #[cfg(feature = "native-compile-units")]
    pub named_register: Option<MethodRefIndex>,
    #[cfg(feature = "native-compile-units")]
    pub expression_register: Option<MethodRefIndex>,
    load: MethodRefIndex,
    store: MethodRefIndex,
    entries: FxHashSet<FnId>,
    functions: FxHashMap<FnId, ryupy_mir::LocalId>,
    constant: MethodRefIndex,
}
impl Refs {
    pub(crate) fn build(
        res: &mut Resolution<'static>,
        program: &LinkedProgram,
        runtime: AssemblyRefIndex,
    ) -> Option<Self> {
        let entries: FxHashSet<_> = program
            .modules
            .iter()
            .filter_map(|(_, m)| {
                matches!(m.execution, ModuleExecutionKind::CompiledExec { .. }).then_some(m.init)
            })
            .collect();
        if entries.is_empty() {
            return None;
        }
        let owner = res.push_type_reference(type_ref! {RyuPy.Runtime.PyExecUnits in #runtime});
        let owner: MethodType = BaseType::class(owner).into();
        let delegate =
            res.push_type_reference(type_ref! {RyuPy.Runtime.PyModuleExecute in #runtime});
        let delegate: MethodType = BaseType::class(delegate).into();
        // 只凭链接后的实际 CodeSource 归属与隐藏 state 参数为生成函数授权。
        let mut functions = FxHashMap::default();
        for (_, g) in program.globals.iter() {
            if let ryupy_mir::GlobalStorage::CodeSource {
                entry,
                functions: defs,
                ..
            } = &g.storage
                && entries.contains(entry)
            {
                for &f in std::iter::once(entry).chain(defs.iter()) {
                    if let Some(state) = program.functions[f].module_state {
                        functions.insert(f, state);
                    }
                }
            }
        }
        Some(Self {
            entries,
            functions,
            constant: res.push_method_reference(
                method_ref! {static object @owner::OwnedConstant(object,object)},
            ),
            #[cfg(feature = "native-compile-units")]
            named_register: program
                .modules
                .iter()
                .any(|(_, m)| {
                    matches!(m.execution, ModuleExecutionKind::CompiledExec { .. })
                        && m.file != "<string>"
                })
                .then(|| {
                    res.push_method_reference(
                        method_ref! {static void @owner::RegisterNamed(string,string,@delegate)},
                    )
                }),
            #[cfg(feature = "native-compile-units")]
            expression_register: program.modules.iter().any(|(_,m)|matches!(m.execution,ModuleExecutionKind::CompiledExec{expression:true,..})).then(||res.push_method_reference(method_ref!{static void @owner::RegisterExpression(string,string,@delegate)})),
            register: res.push_method_reference(
                method_ref! {static void @owner::Register(string,@delegate)},
            ),
            load: res
                .push_method_reference(method_ref! {static object @owner::LoadTop(object,string)}),
            store: res.push_method_reference(
                method_ref! {static void @owner::StoreTop(object,string,object)},
            ),
        })
    }
}
pub(crate) fn toggle(exec: &mut Option<Refs>, refs: &mut RuntimeRefs, id: FnId) {
    if let Some(e) = exec.as_ref()
        && let Some(&state) = e.functions.get(&id)
    {
        refs.exec_constant = if refs.exec_constant.is_some() {
            None
        } else {
            Some((state, e.constant))
        };
    }
    if let Some(exec) = exec
        && exec.entries.contains(&id)
    {
        let ops = refs
            .instances
            .as_mut()
            .expect("独立主体需要已验证的实例存储");
        std::mem::swap(&mut ops.load_name, &mut exec.load);
        std::mem::swap(&mut ops.store_name, &mut exec.store);
    }
}
