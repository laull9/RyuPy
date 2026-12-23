//! 对提交点、来源和用户同名文件的非覆盖回归。
use super::*;
use crate::test_temp::Root;

#[test]
fn never_replaces_existing_or_dangling_target() {
    let root = Root::new("symbols-no-replace");
    let from = root.join("私有");
    let to = root.join("发布");
    fs::create_dir(&from).unwrap();
    fs::write(from.join("pair"), b"ok").unwrap();
    fs::create_dir(&to).unwrap();
    assert!(publish(&from, &to).is_err()); // 普通 rename 会覆盖空目录
    fs::write(to.join("user"), b"old").unwrap();
    assert!(publish(&from, &to).is_err());
    assert_eq!(fs::read(to.join("user")).unwrap(), b"old");
    let link = root.join("dangling");
    std::os::unix::fs::symlink(root.join("missing"), &link).unwrap();
    assert!(publish(&from, &link).is_err());
    assert!(link.is_symlink());
    let new = root.join("中 文");
    publish(&from, &new).unwrap();
    assert_eq!(fs::read(new.join("pair")).unwrap(), b"ok");
    assert!(!from.exists());
}

#[test]
fn removes_one_verified_role_only() {
    let mut m = json!({"artifacts":[
        {"relative_path":"app","role":"native_executable"},
        {"relative_path":"host.dbg","role":"unclassified_sidecar"},
        {"relative_path":"sub/host.dbg","role":"resource"},
        {"relative_path":"custom.dbg","role":"unclassified_sidecar"}]});
    assert!(detach_row(&mut m, "sub/host.dbg", "app").is_err());
    assert!(detach_row(&mut m, "host.dbg", "invalid").is_err());
    detach_row(&mut m, "host.dbg", "app").unwrap();
    assert!(detach_row(&mut m, "host.dbg", "app").is_err());
    assert_eq!(m["artifacts"][1]["relative_path"], "sub/host.dbg");
    assert_eq!(m["artifacts"][2]["relative_path"], "custom.dbg");
}

#[test]
fn rejects_malformed_host_or_non_elf() {
    for x in [
        "RyuPyAotHost_1_2_",
        "RyuPyAotHost_1_2_3/../x",
        "other_1_2_3",
        "RyuPyAotHost__2_3",
    ] {
        assert!(
            host_name(&format!(
                "<AssemblyName>{x}</AssemblyName><PublishAot>true</PublishAot>"
            ))
            .is_err()
        );
    }
    assert!(validate_elf(b"\x7fELF", b"debug", "host").is_err());
}

#[test]
fn archive_digest_covers_tail_and_rejects_links() {
    let root = Root::new("kit-sha");
    let path = root.join("outer");
    let mut bytes = vec![0x55; 65537];
    fs::write(&path, &bytes).unwrap();
    let hash = shell_digest(&path).unwrap();
    assert_eq!(hash, digest(&bytes));
    bytes[65536] ^= 1;
    fs::write(&path, &bytes).unwrap();
    assert_ne!(hash, shell_digest(&path).unwrap());
    let link = root.join("other");
    std::os::unix::fs::symlink(path, &link).unwrap();
    assert!(shell_digest(&link).is_err());
}
