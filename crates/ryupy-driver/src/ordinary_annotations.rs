//! 只签发当前真实普通源文件的变量注解语义；不改变文件解析、模块实例或导入权限。
use crate::{Session, modules::SourceModule, ordinary_source};

pub(super) fn source_role(session: &Session, source: &SourceModule) -> bool {
    ordinary_source::eligible(session, source)
        && ryupy_hir::has_eager_module_annotations(&source.parsed)
        && ordinary_source::physical(source)
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;
    use crate::module_environments;

    #[test]
    fn actual_file_roles_not_package_candidate_symlink_or_hardlink() {
        let root = crate::test_temp::Root::new("ordinary-annotation-role");
        std::fs::write(
            root.join("entry.py"),
            "import leaf
import package
import plain
entry_value: int=0
",
        )
        .unwrap();
        std::fs::write(
            root.join("leaf.py"),
            "item: int=1
",
        )
        .unwrap();
        std::fs::write(root.join("plain.py"), "item=3\n").unwrap();
        std::fs::create_dir(root.join("package")).unwrap();
        std::fs::write(
            root.join("package/__init__.py"),
            "item: int=2
",
        )
        .unwrap();
        let mut session = Session::default();
        let (mut sources, _) =
            crate::modules::load_program(&mut session, &root.join("entry.py"), &[]).unwrap();
        assert!(source_role(&session, &sources[0]));
        assert!(!source_role(
            &session,
            sources.iter().find(|s| s.name == "plain").unwrap()
        ));
        let leaf = sources.iter_mut().find(|s| s.name == "leaf").unwrap();
        assert!(source_role(&session, leaf));
        session.module_environment_policy =
            module_environments::ModuleEnvironmentPolicy::ExplicitOnly;
        assert!(!source_role(&session, leaf));
        session.module_environment_policy =
            module_environments::ModuleEnvironmentPolicy::CatalogOnly;
        leaf.candidate = true;
        assert!(!source_role(&session, leaf));
        leaf.candidate = false;
        leaf.hard = false;
        assert!(!source_role(&session, leaf));
        leaf.hard = true;
        std::fs::hard_link(root.join("leaf.py"), root.join("hard.py")).unwrap();
        assert!(!source_role(&session, leaf));
        std::fs::remove_file(root.join("hard.py")).unwrap();
        std::fs::rename(root.join("leaf.py"), root.join("real.py")).unwrap();
        std::os::unix::fs::symlink(root.join("real.py"), root.join("leaf.py")).unwrap();
        assert!(!source_role(&session, leaf));
        assert!(!source_role(
            &session,
            sources.iter().find(|s| s.name == "package").unwrap()
        ));
    }
}
