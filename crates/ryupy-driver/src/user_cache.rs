//! 统一编译器内嵌运行时、便携解释器和私有构建工具的缓存位置。
use anyhow::{Context, Result};
use std::path::{Path, PathBuf};

fn root_from(configured: Option<&Path>, home: Option<&Path>) -> Option<PathBuf> {
    configured
        .filter(|path| path.is_absolute())
        .map(Path::to_path_buf)
        .or_else(|| {
            home.filter(|path| path.is_absolute())
                .map(|path| path.join(".cache"))
        })
        .map(|path| path.join("ryupy"))
}

pub(crate) fn user_cache_root() -> Result<PathBuf> {
    let (setting, home) = if cfg!(windows) {
        ("LOCALAPPDATA", "USERPROFILE")
    } else {
        ("XDG_CACHE_HOME", "HOME")
    };
    let configured = std::env::var_os(setting).map(PathBuf::from);
    let home = std::env::var_os(home).map(PathBuf::from);
    root_from(configured.as_deref(), home.as_deref())
        .with_context(|| format!("无法定位用户缓存目录，请配置绝对路径 {setting}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cache_prefers_absolute_setting_and_does_not_depend_on_home() {
        let configured = std::env::temp_dir().join("ryupy-cache override");
        let home = std::env::temp_dir().join("ryupy-home");
        assert_eq!(
            root_from(Some(&configured), None),
            Some(configured.join("ryupy"))
        );
        assert_eq!(
            root_from(Some(Path::new("relative")), Some(&home)),
            Some(home.join(".cache/ryupy"))
        );
        assert_eq!(root_from(Some(Path::new("")), None), None);
    }
}
