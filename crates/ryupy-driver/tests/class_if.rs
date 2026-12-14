//! 类命名空间可选绑定必须先查存在性，再在冷分支读取全局；条件方法按源码range登记。
#[path = "../src/test_temp.rs"]
mod layout_temp;
use ryupy_driver::{Session, Stage};
mod support;
use support::dump;

#[test]
fn snapshots_class_if_source_order_and_lazy_lookup() {
    let _layout_temp = layout_temp::Root::new("driver-integration");
    let path = _layout_temp.join("ryupy_class_if_snapshot.py");
    std::fs::write(&path, "value=7\nclass C:\n    if value:\n        value=8\n        def method(self, x=value):\n            return x\n    else:\n        def method(self, x=value):\n            return x\n    after=value\n").unwrap();
    for (stage, name) in [
        (Stage::Hir, "class_if_hir"),
        (Stage::Mir, "class_if_mir"),
        (Stage::Cil, "class_if_cil"),
    ] {
        let mut session = Session::default();
        let output = dump(&mut session, &path, stage).expect("类体条件应保留源序与惰性回退");
        match stage {
            Stage::Hir => {
                assert_eq!(
                    output.matches("def method(self, x=...)").count(),
                    2,
                    "{name}"
                );
                assert!(
                    output.contains("after = class_lookup(value, global.value)"),
                    "{name}"
                );
                assert!(output.contains("if global.value:"));
            }
            Stage::Mir => {
                assert_eq!(output.matches("MakeFunction(method;").count(), 2, "{name}");
                let contains = output.find("RuntimeFn::ClassNamespaceContains").unwrap();
                let fallback = output[contains..].find("RuntimeFn::LoadName").unwrap();
                assert!(fallback > 0, "全局回退必须位于存在性检查后的分支");
                assert!(output[..contains].contains("const 8_i64"));
                assert!(output[contains..].contains("RuntimeFn::ClassNamespaceGet"));
            }
            Stage::Cil => {
                assert!(
                    output.contains("PyOps.ClassNamespaceContains(object, string)"),
                    "{name}"
                );
                assert!(output.contains("PyOps.ClassNamespaceGet(object, string)"));
                assert!(output.contains("PyErrors.LoadName(object, string)"));
                let emitted: Vec<_> = output
                    .lines()
                    .filter_map(|line| {
                        line.trim_start().strip_prefix(
                            ".method public static [System.Runtime]System.Object m0_method$cil$",
                        )
                    })
                    .map(|method| method.split_once('(').unwrap().0)
                    .collect();
                assert_eq!(emitted.len(), 2, "{name}");
                assert!(emitted.iter().all(|slot| slot.parse::<u32>().is_ok()));
                assert_ne!(emitted[0], emitted[1]);
            }
            _ => unreachable!(),
        }
    }
    std::fs::remove_file(path).unwrap();
}

#[test]
fn unsupported_builtin_fallback_is_only_rejected_when_executed() {
    let _layout_temp = layout_temp::Root::new("driver-integration");
    // locals已有真实builtin值；本测试仍以未实现globals验证惰性fallback，不改断言。
    let root = _layout_temp.join("test_class_if_fallback");
    std::fs::create_dir_all(&root).unwrap();
    let input = root.join("main.py");
    std::fs::write(&input, "flag=True\nclass Present:\n    if flag:\n        globals='bound'\n    value=globals\nprint(Present.value)\nflag=False\ntry:\n    class Absent:\n        if flag:\n            globals='bound'\n        value=globals\nexcept NotImplementedError:\n    print('明确拒绝未实现内建回退')\n").unwrap();
    let artifact = ryupy_driver::build(
        &mut Session::default(),
        &ryupy_driver::BuildOptions {
            input,
            out_dir: root.join("out"),
            aot: false,
            search_paths: vec![],
        },
    )
    .expect("不应提前求值或诊断类命名空间的未执行回退");
    let output = ryupy_driver::dotnet::run_executable_with(
        artifact.native_exe.as_ref().expect("应用必须有公开入口"),
        &Default::default(),
    )
    .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(
        String::from_utf8_lossy(&output.stdout).replace('\r', ""),
        "bound\n明确拒绝未实现内建回退\n"
    );
}

#[test]
fn class_if_colliding_core_names_still_select_the_executed_branch() {
    let temp = layout_temp::Root::new("driver-integration");
    for (name, flag, expected) in [
        ("first", "True", "first 8\n"),
        ("second", "False", "second 7\n"),
    ] {
        let root = temp.join(name);
        std::fs::create_dir_all(&root).unwrap();
        let input = root.join("main.py");
        std::fs::write(
            &input,
            format!(
                r#"flag={flag}
value=7
class C:
    if flag:
        value=8
        def method(self, x=value):
            return "first", x
    else:
        def method(self, x=value):
            return "second", x
label, number = C().method()
print(label, number)
"#
            ),
        )
        .unwrap();
        let artifact = ryupy_driver::build(
            &mut Session::default(),
            &ryupy_driver::BuildOptions {
                input,
                out_dir: root.join("out"),
                aot: false,
                search_paths: vec![],
            },
        )
        .unwrap();
        let output = ryupy_driver::dotnet::run_executable_with(
            artifact.native_exe.as_ref().unwrap(),
            &Default::default(),
        )
        .unwrap();
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        assert!(output.stderr.is_empty());
        assert_eq!(
            String::from_utf8_lossy(&output.stdout).replace('\r', ""),
            expected
        );
    }
}
