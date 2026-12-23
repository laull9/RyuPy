//! 使用真实源码闭图与 AOT 部署计划，单独测编译期凭据；不以此替代运行时函数凭据。
use super::*;
use crate::{instance_modules, modules, resources::ResourcePlan};

#[test]
fn definition_capability_is_nontransferable_between_files_and_compilations() {
    let dir = crate::test_temp::Root::new("definition-source-owner");
    let entry = dir.join("entry.py");
    std::fs::write(&entry, "import left,right\n").unwrap();
    for name in ["left.py", "right.py"] {
        std::fs::write(dir.join(name), "def identical(self): return self\n").unwrap();
    }
    let mut session = Session::default();
    let (sources, entry_index) = modules::load_program(&mut session, &entry, &[]).unwrap();
    let left = sources.iter().position(|s| s.name == "left").unwrap();
    let right = sources.iter().position(|s| s.name == "right").unwrap();
    let resources = ResourcePlan::automatic(&sources).unwrap();
    let proof = instance_modules::validate_indices(
        &mut session,
        &sources,
        entry_index,
        Some(&resources),
        &[left],
        &[],
    )
    .unwrap()
    .unwrap();
    let (another, _) = modules::load_program(&mut Session::default(), &entry, &[]).unwrap();
    assert_eq!(another[left].name, sources[left].name);
    assert_eq!(another[left].parsed.file, sources[left].parsed.file);
    for owner in [
        AutomaticOwner::DirectGlobals,
        AutomaticOwner::EscapedExecution,
        AutomaticOwner::CyclicExecution,
        AutomaticOwner::RecoveredExecution,
    ] {
        let mut plan = plan_validated(&session, &sources[left], true, left, Some(&proof), owner);
        assert!(plan.proves_file_definition(left, &sources[left]));
        assert!(!plan.proves_file_definition(right, &sources[left]));
        assert!(!plan.proves_file_definition(left, &sources[right]));
        assert!(!plan.proves_file_definition(left, &another[left]));
        plan.reason = "not a certificate".into();
        assert!(plan.proves_file_definition(left, &sources[left]));
        plan.automatic = false;
        assert!(!plan.proves_file_definition(left, &sources[left]));
        plan.automatic = true;
        plan.execution = ModuleExecutionKind::LegacySingleton;
        assert!(!plan.proves_file_definition(left, &sources[left]));
    }
    // 在签发时也拒绝来自另一份真实解析的部署凭据；不是只在消费时比地址。
    for misplaced in [&another[left], &sources[right]] {
        let plan = plan_validated(
            &session,
            misplaced,
            true,
            left,
            Some(&proof),
            AutomaticOwner::RecoveredExecution,
        );
        assert!(!plan.proves_file_definition(left, misplaced));
    }
    for mut plan in [
        plan_validated(
            &session,
            &sources[left],
            true,
            left,
            Some(&proof),
            AutomaticOwner::None,
        ),
        plan_validated(
            &session,
            &sources[left],
            true,
            left,
            None,
            AutomaticOwner::RecoveredExecution,
        ),
        plan_validated(
            &session,
            &sources[left],
            false,
            left,
            Some(&proof),
            AutomaticOwner::RecoveredExecution,
        ),
        plan_validated(
            &session,
            &sources[right],
            true,
            right,
            Some(&proof),
            AutomaticOwner::RecoveredExecution,
        ),
        plan_validated(
            &session,
            &sources[entry_index],
            false,
            entry_index,
            None,
            AutomaticOwner::DirectGlobals,
        ),
    ] {
        plan.reason = "ordinary-recovery-may-reexecute".into();
        plan.automatic = true;
        plan.execution = ModuleExecutionKind::InstanceGlobals;
        assert!(!plan.proves_file_definition(left, &sources[left]));
    }
}
