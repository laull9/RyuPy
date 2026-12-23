//! 独立冷入口在原启动前冻结有限请求和真实项目竞争根，不改普通 Main/EH 布局。
use dotnetdll::prelude::*;
use ryupy_mir::LinkedProgram;
pub(crate) fn emit(
    res: &mut Resolution<'static>,
    owner: TypeIndex,
    runtime: AssemblyRefIndex,
    p: &LinkedProgram,
    normal: MethodRefIndex,
) -> Instruction {
    let Some(dag) = &p.package_star_dag else {
        return Instruction::call(normal);
    };
    let Some(occupied) = &dag.registry_occupancy else {
        return Instruction::call(normal);
    };
    let names = dag
        .native_sites
        .values()
        .filter(|s| s.contains('.'))
        .map(String::as_str)
        .collect::<std::collections::BTreeSet<_>>()
        .into_iter()
        .collect::<Vec<_>>()
        .join(",");
    let t = res.push_type_reference(type_ref! {RyuPy.Runtime.PyNativeModules in #runtime});
    let t: MethodType = BaseType::class(t).into();
    let prepare = if dag.registry_tree {
        res.push_method_reference(method_ref! {static void @t::PrepareRegistryTree(string,string)})
    } else {
        res.push_method_reference(
            method_ref! {static void @t::PrepareRegistryOrigins(string,string)},
        )
    };
    let id = res.push_method(
        owner,
        Method::new(
            Accessibility::Private,
            msig! {static void(string,string[])},
            "__initialize_native_registry",
            Some(body::Method::new(vec![
                Instruction::load_string(&names),
                Instruction::load_string(occupied.join(",")),
                Instruction::call(prepare),
                Instruction::LoadArgument(0),
                Instruction::LoadArgument(1),
                Instruction::call(normal),
                Instruction::Return,
            ])),
        ),
    );
    Instruction::call(id)
}
