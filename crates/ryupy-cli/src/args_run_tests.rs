//! 明确 -- 分隔符后的实参边界；不再把应用参数当作ryupy选项解析。
use super::*;

#[test]
fn run_app_arguments_only_after_delimiter_and_preserve_argv() {
    let argv = [
        "ryupy",
        "--native",
        "run",
        "entry.py",
        "-I",
        "lib",
        "--include-module",
        "real",
        "--",
        "湘江😀",
        "",
        "a b",
        "q\"uote",
        r"C:\a b\",
        "-x",
        "--",
        "--native",
        "--cpython-provider",
        "auto",
        "--include-module",
        "app-only",
        "--help",
    ];
    let mut cli = Cli::try_parse_from(argv).unwrap();
    assert!(cli.native);
    assert!(cli.cpython_provider.is_none());
    let Command::Run {
        input,
        script_args,
        search_paths,
        include_modules,
        ..
    } = cli
        .take_checked_command(argv.into_iter().skip(1).map(std::ffi::OsString::from))
        .unwrap()
    else {
        panic!("run expected")
    };
    assert_eq!(input, PathBuf::from("entry.py"));
    assert_eq!(search_paths, [PathBuf::from("lib")]);
    assert_eq!(include_modules, ["real"]);
    assert_eq!(
        script_args,
        argv[9..]
            .iter()
            .copied()
            .map(std::ffi::OsString::from)
            .collect::<Vec<_>>()
    );

    let argv = [
        "ryupy",
        "run",
        "entry.py",
        "--",
        "--native",
        "--cpython-provider",
        "auto",
    ];
    let mut cli = Cli::try_parse_from(argv).unwrap();
    assert!(!cli.native);
    assert!(cli.cpython_provider.is_none());
    let Command::Run { script_args, .. } = cli
        .take_checked_command(argv.into_iter().skip(1).map(std::ffi::OsString::from))
        .unwrap()
    else {
        panic!("run expected")
    };
    assert_eq!(
        script_args,
        ["--native", "--cpython-provider", "auto"].map(std::ffi::OsString::from)
    );
}

#[test]
fn run_empty_arguments_and_old_other_commands_keep_their_contracts() {
    for argv in [
        vec!["ryupy", "run", "entry.py"],
        vec!["ryupy", "run", "entry.py", "--"],
    ] {
        let mut cli = Cli::try_parse_from(argv.clone()).unwrap();
        let Command::Run { script_args, .. } = cli
            .take_checked_command(argv.into_iter().skip(1).map(std::ffi::OsString::from))
            .unwrap()
        else {
            panic!("run expected")
        };
        assert!(script_args.is_empty());
    }
    for argv in [
        ["ryupy", "run", "entry.py", "unknown", "extra"],
        ["ryupy", "build", "entry.py", "--", "extra"],
        ["ryupy", "dump", "entry.py", "--", "extra"],
    ] {
        assert!(Cli::try_parse_from(argv).is_err(), "{argv:?}");
    }
}

#[cfg(any(unix, windows))]
fn run_rejects_unrepresentable_os_argument(invalid: std::ffi::OsString) {
    let mut argv = ["ryupy", "run", "entry.py", "--"]
        .map(std::ffi::OsString::from)
        .to_vec();
    argv.push(invalid);
    let mut cli = Cli::try_parse_from(argv.clone()).unwrap();
    let result = cli.take_checked_command(argv.into_iter().skip(1));
    assert!(result.is_err());
    assert!(
        result
            .err()
            .unwrap()
            .to_string()
            .contains("run 应用参数必须为有效 Unicode")
    );
}

#[cfg(unix)]
#[test]
fn run_does_not_replace_invalid_utf8() {
    use std::os::unix::ffi::OsStringExt;
    run_rejects_unrepresentable_os_argument(std::ffi::OsString::from_vec(vec![0xff]));
}

#[cfg(windows)]
#[test]
fn run_does_not_replace_unpaired_wide_surrogates() {
    use std::os::windows::ffi::OsStringExt;
    run_rejects_unrepresentable_os_argument(std::ffi::OsString::from_wide(&[0xd800]));
}
