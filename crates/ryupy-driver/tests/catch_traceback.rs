//! 捕获调用异常后必须保留处理函数自身帧；正常返回才弹自身帧。
use ryupy_driver::Session;

#[path = "../src/test_temp.rs"]
mod test_temp;

const SOURCE: &str = "def original():\n    raise ValueError('old')\ndef caught():\n    try:\n        original()\n    except ValueError:\n        pass\n    raise RuntimeError('new')\ncaught()\n";

// 纯Rust快照入口与真实运行回归分开；完整JIT断言仍由原测试独立执行。
#[test]
fn snapshot_catch_restores_current_frame() {
    let root = test_temp::Root::new("catch-snapshot");
    let path = root.join("ryupy_catch_current_frame.py");
    std::fs::write(&path, SOURCE).unwrap();
    let mut session = Session::default();
    let mir = ryupy_driver::dump(&mut session, &path, ryupy_driver::Stage::Mir).unwrap();
    let caught = mir
        .split("fn caught(")
        .nth(1)
        .unwrap()
        .split("fn main(")
        .next()
        .unwrap();
    // 检查实际def-use和异常边，不把优化/guard新增的临时槽误认成旧编号。
    let lines: Vec<_> = caught.lines().map(str::trim).collect();
    let frame = lines
        .iter()
        .find_map(|line| line.split_once(" = RuntimeFn::TracePushWithOrigin("))
        .unwrap()
        .0;
    let receive = lines
        .iter()
        .position(|line| line.starts_with("RuntimeFn::TracebackReceive("))
        .unwrap();
    let (exception, received_frame) = lines[receive]
        .strip_prefix("RuntimeFn::TracebackReceive(")
        .unwrap()
        .strip_suffix(");")
        .unwrap()
        .split_once(", ")
        .unwrap();
    assert_eq!(received_frame, frame);
    // 两个catch实际入口都必须先保存同一异常，并跳到这一恢复块。
    let restore_block = lines[..receive]
        .iter()
        .rev()
        .find_map(|line| line.strip_suffix(": {").filter(|name| name.starts_with("bb")))
        .unwrap();
    for clause in [
        "catch ValueError handler->",
        "catch io.UnsupportedOperation handler->",
    ] {
        let handler = lines
            .iter()
            .find_map(|line| line.split_once(clause).map(|(_, block)| block))
            .unwrap();
        let heading = format!("{handler}: {{");
        let begin = lines
            .iter()
            .position(|line| *line == heading)
            .unwrap();
        assert_eq!(lines[begin + 1], format!("{exception} = caught_exception;"));
        assert_eq!(lines[begin + 2], format!("goto -> {restore_block};"));
    }

    // catch仅回退到当前帧base+1，然后以同一真实异常进入handler。
    let restored = lines[receive + 1]
        .strip_suffix(&format!(" = Add({frame}, const 1_i64);"))
        .unwrap();
    assert_eq!(
        lines[receive + 2],
        format!("RuntimeFn::TracePopTo({restored});")
    );
    let token = lines[receive + 3]
        .strip_suffix(&format!(" = RuntimeFn::HandlerEnter({exception});"))
        .unwrap();
    let leave = format!("RuntimeFn::HandlerLeave({token});");
    assert!(
        lines
            .iter()
            .position(|line| *line == leave)
            .unwrap()
            < lines
                .iter()
                .position(|line| line.contains("TypeObject(const \"RuntimeError\""))
                .unwrap()
    );
    // 正常返回才弹当前帧，不经过catch的base+1值。
    let normal_pop = format!("RuntimeFn::TracePopTo({frame});");
    assert!(lines.windows(2).any(|pair| {
        pair[0] == normal_pop && pair[1].starts_with("return ")
    }));
}

#[test]
fn caught_call_does_not_remove_the_catching_function_frame() {
    let root = test_temp::Root::new("catch-product");
    let path = root.join("ryupy_catch_current_frame.py");
    std::fs::write(&path, SOURCE).unwrap();
    let mut session = Session::default();
    let artifact = ryupy_driver::build(
        &mut session,
        &ryupy_driver::BuildOptions {
            input: path.clone(),
            out_dir: root.join("product"),
            aot: false,
            search_paths: vec![],
        },
    )
    .unwrap();
    let result = ryupy_driver::dotnet::run_executable_with(
        artifact.native_exe.as_ref().unwrap(),
        &Default::default(),
    )
    .unwrap();
    let stderr = String::from_utf8_lossy(&result.stderr);
    assert_eq!(result.status.code(), Some(1), "{stderr}");
    assert!(
        stderr.contains("line 8, in caught"),
        "当前处理帧不能被catch恢复弹掉：{stderr}"
    );
    assert!(
        stderr.contains("line 9, in <module>"),
        "模块调用者仍须保留：{stderr}"
    );
    assert!(
        !stderr.contains("in original"),
        "已捕获旧异常的被调用帧不能残留：{stderr}"
    );
    assert!(stderr.contains("RuntimeError: new"), "{stderr}");
}
