//! 当前图真实普通文件角色与规范物理身份。仅供独立能力候选复核，不提供导入授权。
use crate::{
    Session, module_environments,
    modules::{SourceKind, SourceModule},
};

pub(super) fn eligible(session: &Session, source: &SourceModule) -> bool {
    cfg!(target_os = "linux")
        && module_environments::default_direct_allowed(session)
        && source.hard
        && !source.candidate
        && source.catalog.is_none()
        && source.resource_discovery.is_none()
        && source.parse_diagnostics.is_empty()
}

pub(super) fn physical(source: &SourceModule) -> bool {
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
