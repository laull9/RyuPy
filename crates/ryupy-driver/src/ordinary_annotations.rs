//! 只签发当前真实普通源文件的变量注解语义；不改变文件解析、模块实例或导入权限。
use crate::{
    Session, module_environments,
    modules::{SourceKind, SourceModule},
};

pub(super) fn source_role(session: &Session, source: &SourceModule) -> bool {
    if !cfg!(target_os = "linux")
        || !module_environments::default_direct_allowed(session)
        || !source.hard
        || source.candidate
        || source.catalog.is_some()
        || source.resource_discovery.is_some()
        || !source.parse_diagnostics.is_empty()
        || !ryupy_hir::has_eager_module_annotations(&source.parsed)
    {
        return false;
    }
    let leaf = match source.kind {
        SourceKind::Entry => {
            if source.name != "__main__"
                || !source.package.is_empty()
                || source.logical_source != format!("entry/{}", source.file)
                || !source.file.ends_with(".py")
            {
                return false;
            }
            source.file.clone()
        }
        SourceKind::ModuleFile => {
            let leaf = format!("{}.py", source.name.replace('.', "/"));
            if source.logical_source != format!("modules/{leaf}")
                || source
                    .resolved_source_path
                    .file_name()
                    .and_then(|part| part.to_str())
                    != Some(&source.file)
            {
                return false;
            }
            leaf
        }
        SourceKind::Package => return false,
    };
    let path = &source.resolved_source_path;
    let Ok(real) = path.canonicalize() else {
        return false;
    };
    if path != &real || !real.ends_with(leaf) {
        return false;
    }
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::fs::MetadataExt;
        std::fs::symlink_metadata(real).is_ok_and(|m| m.is_file() && m.nlink() == 1)
    }
    #[cfg(not(target_os = "linux"))]
    false
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;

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
