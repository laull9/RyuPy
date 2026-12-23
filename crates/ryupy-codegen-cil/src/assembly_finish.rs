//! 组装收尾：入口委托保持普通导入/异常语义；编译完成后只调整冲突的 CLR 方法名。
use dotnetdll::prelude::*;
use rustc_hash::FxHashMap;
use std::borrow::Cow;
// 由 RunMain 经原导入事务运行 __main__，循环导入也只有同一个缓存实例。
pub(super) fn allocate_run_main(
    res: &mut Resolution<'static>,
    module_class: TypeIndex,
    target: MethodRefIndex,
) -> MethodIndex {
    let run_main = res.push_method(
        module_class,
        Method::new(
            Accessibility::Private,
            msig! { static void () },
            "__run_main",
            None,
        ),
    );
    let mut run_main_body = body::Method::new(vec![Instruction::call(target), Instruction::Return]);
    run_main_body.header.maximum_stack_size = 8;
    res[run_main].body = Some(run_main_body);
    run_main
}

// Distinct methods can share a Python spelling, owner and full CLR signature.
// Work after all method allocations, before both reporting and serialization.
// Keep Python-facing strings, MIR identities, MethodIndex and body tokens intact.
pub(super) fn disambiguate_cores(
    res: &mut Resolution<'_>,
    owner: TypeIndex,
    cores: &rustc_hash::FxHashSet<MethodIndex>,
) {
    // CallingConvention is Eq but not Hash. Group candidate overloads by
    // name/arity, then compare the complete structural signature by equality.
    let mut groups: FxHashMap<_, Vec<_>> = FxHashMap::default();
    let mut collisions = rustc_hash::FxHashSet::default();
    let mut reserved = rustc_hash::FxHashSet::default();
    for (idx, method) in res.enumerate_methods(owner) {
        reserved.insert(method.name.to_string());
        let group = groups
            .entry((method.name.as_ref(), method.signature.parameters.len()))
            .or_default();
        if let Some(&(first, _)) = group.iter().find(|(_, sig)| *sig == &method.signature) {
            collisions.insert(first);
            collisions.insert(idx);
        } else {
            group.push((idx, &method.signature));
        }
    }
    let mut edits = Vec::new();
    for (slot, (index, method)) in res.enumerate_methods(owner).enumerate() {
        if !cores.contains(&index) || !collisions.contains(&index) {
            continue;
        }
        let mut candidate = format!("{}$cil${slot}", method.name);
        while !reserved.insert(candidate.clone()) {
            candidate.push('$');
        }
        edits.push((index, candidate));
    }
    for (index, name) in edits {
        res[index].name = Cow::Owned(name);
    }
}

#[cfg(test)]
#[test]
fn disambiguate_cores_avoids_original_and_generated_aliases() {
    let mut res = Resolution::new(Module::new("scope.dll"));
    let owner = res.push_type_definition(TypeDefinition::new(None, "C"));
    let other = res.push_type_definition(TypeDefinition::new(None, "D"));
    let mut add = |ty, name| {
        res.push_method(
            ty,
            Method::new(Accessibility::Public, msig! { static void () }, name, None),
        )
    };
    let a = add(owner, "leaf");
    let b = add(owner, "leaf");
    let reserved = add(owner, "leaf$cil$0");
    let reserved_again = add(owner, "leaf$cil$0$");
    let reserved_user = add(owner, "leaf__cil_0");
    let same_name_elsewhere = add(other, "leaf");
    let generated = add(owner, "helper");
    let core = add(owner, "helper");
    let overload = res.push_method(
        owner,
        Method::new(
            Accessibility::Public,
            msig! { static void (int) },
            "leaf",
            None,
        ),
    );
    let cores = [
        a,
        b,
        reserved,
        reserved_again,
        reserved_user,
        core,
        overload,
    ]
    .into_iter()
    .collect();
    for _ in 0..2 {
        disambiguate_cores(&mut res, owner, &cores);
        assert_eq!(res[a].name, "leaf$cil$0$$");
        assert_eq!(res[b].name, "leaf$cil$1");
        assert_eq!(res[reserved].name, "leaf$cil$0");
        assert_eq!(res[reserved_again].name, "leaf$cil$0$");
        assert_eq!(res[reserved_user].name, "leaf__cil_0");
        assert_eq!(res[same_name_elsewhere].name, "leaf");
        assert_eq!(res[generated].name, "helper");
        assert_eq!(res[core].name, "helper$cil$6");
        assert_eq!(res[overload].name, "leaf");
    }
}
