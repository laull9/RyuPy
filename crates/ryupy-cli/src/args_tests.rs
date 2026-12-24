//! 主入口的用户合同：默认单文件、发布模式、环境选择、参数冲突与旧入口兼容。
use super::*;

#[test]
fn app_mode_has_a_name_and_keeps_legacy_build_shape() {
    let mut cli = Cli::try_parse_from([
        "ryupy",
        "main.py",
        "--mode",
        "app",
        "--app-name",
        "桌面 应用",
    ])
    .unwrap();
    assert!(matches!(cli.take_command().unwrap(), Command::Build {
        aot: true, onefile: false, macos_app: Some(name), ..
    } if name == "桌面 应用"));
    let mut default = Cli::try_parse_from(["ryupy", "entry.py", "--mode", "app"]).unwrap();
    assert!(matches!(default.take_command().unwrap(), Command::Build {
        macos_app: Some(name), ..
    } if name == "entry"));
    let mut wrong =
        Cli::try_parse_from(["ryupy", "main.py", "--mode", "jit", "--app-name", "Example"])
            .unwrap();
    assert!(wrong.take_command().is_err());
}

#[test]
fn project_entry_selects_onefile_and_automatic_environment() {
    for arguments in [
        vec!["ryupy", "main.py"],
        vec!["ryupy", "--onefile", "main.py"],
    ] {
        let mut cli = Cli::try_parse_from(arguments).unwrap();
        let Command::Build {
            input,
            aot,
            onefile,
            out_dir,
            ..
        } = cli.take_command().unwrap()
        else {
            panic!("应用入口应构建应用");
        };
        assert_eq!(input, PathBuf::from("main.py"));
        assert!(aot && onefile);
        assert_eq!(cli.cpython_provider, Some(PathBuf::from("auto")));
        assert_eq!(
            out_dir.unwrap(),
            std::env::current_dir().unwrap().join("dist")
        );
    }
}

#[test]
fn native_is_explicit_and_modes_have_one_meaning() {
    for (mode, expected_aot, expected_onefile) in [
        ("onefile", true, true),
        ("standalone", true, false),
        ("jit", false, false),
    ] {
        let mut cli =
            Cli::try_parse_from(["ryupy", "main.py", "--mode", mode, "--native"]).unwrap();
        let Command::Build { aot, onefile, .. } = cli.take_command().unwrap() else {
            panic!("构建入口");
        };
        assert_eq!((aot, onefile), (expected_aot, expected_onefile));
        assert!(cli.cpython_provider.is_none());
    }
    let mut cli =
        Cli::try_parse_from(["ryupy", "main.py", "--standalone", "--output-dir", "out"]).unwrap();
    assert!(
        matches!(cli.take_command().unwrap(), Command::Build { aot: true, onefile: false, out_dir: Some(path), .. } if path == std::path::Path::new("out"))
    );
}

#[test]
fn conflicting_intents_and_missing_input_are_rejected() {
    for arguments in [
        vec!["ryupy", "--onefile"],
        vec!["ryupy", "main.py", "--onefile", "--standalone"],
        vec!["ryupy", "main.py", "--mode", "jit", "--onefile"],
        vec!["ryupy", "main.py", "--native", "--cpython-provider", "auto"],
        vec!["ryupy", "main.py", "--mode", "unknown"],
    ] {
        assert!(Cli::try_parse_from(arguments).is_err());
    }
    assert!(
        Cli::try_parse_from(["ryupy", "--help-advanced"])
            .unwrap()
            .help_advanced
    );
}

#[test]
fn legacy_commands_keep_execution_domain_and_global_options() {
    for arguments in [
        vec!["ryupy", "build", "main.py", "--onefile"],
        vec!["ryupy", "--native", "build", "main.py", "--onefile"],
    ] {
        let mut cli = Cli::try_parse_from(arguments).unwrap();
        assert!(matches!(
            cli.take_command().unwrap(),
            Command::Build { onefile: true, .. }
        ));
        assert!(cli.cpython_provider.is_none());
    }
    let mut cli =
        Cli::try_parse_from(["ryupy", "--cpython-provider", "auto", "build", "main.py"]).unwrap();
    cli.take_command().unwrap();
    assert_eq!(cli.cpython_provider, Some(PathBuf::from("auto")));
}

#[test]
fn cpython_delegation_flags_parse_and_conflict_with_native() {
    let mut cli = Cli::try_parse_from([
        "ryupy",
        "probe.py",
        "--cpython-entry",
        "--cpython-module",
        "main",
        "--cpython-module",
        "databases",
        "--cpython-dynamic-module",
        "aiosqlite",
    ])
    .unwrap();
    assert!(cli.cpython_entry);
    assert_eq!(cli.cpython_modules, ["main", "databases"]);
    assert_eq!(cli.cpython_dynamic_modules, ["aiosqlite"]);
    assert!(cli.take_command().is_ok());
    assert_eq!(cli.cpython_provider, Some(PathBuf::from("auto")));

    for bad in [
        vec!["ryupy", "app.py", "--native", "--cpython-entry"],
        vec!["ryupy", "app.py", "--native", "--cpython-module", "routes"],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--cpython-dynamic-module",
            "aiosqlite",
        ],
    ] {
        assert!(Cli::try_parse_from(bad).is_err());
    }
}

#[test]
fn package_globals_require_explicit_native_before_and_after_commands() {
    let flag = "--experimental-package-globals";
    let pkg = "--instance-module";
    let native = "--native";
    let ok = |args: &[&str]| {
        Cli::try_parse_from(["ryupy"].into_iter().chain(args.iter().copied())).is_ok_and(
            |mut cli| {
                cli.take_checked_command(args.iter().map(std::ffi::OsString::from))
                    .is_ok()
            },
        )
    };
    for command in ["run", "build"] {
        assert!(ok(&[flag, native, pkg, "p", command, "m.py"]));
        assert!(ok(&[command, "m.py", flag, native, pkg, "p"]));
        assert!(ok(&[native, command, "m.py", flag, pkg, "p", pkg, "q.s"]));
        assert!(!ok(&[flag, pkg, "p", command, "m.py"]));
        assert!(!ok(&[command, "m.py", flag, pkg, "p"]));
        assert!(!ok(&[native, flag, command, "m.py"]));
        assert!(!ok(&[native, flag, command, "m.py", pkg, "p", pkg, "p"]));
        for bad in ["", "  ", "p..q", "p.", ".p", "p q"] {
            assert!(!ok(&[native, flag, pkg, bad, command, "m.py"]));
        }
    }
    for hidden in ["", "p", "q"] {
        assert!(!ok(&[native, flag, pkg, hidden, "build", "m.py", pkg, "p"]));
    }
    assert!(!ok(&[native, flag, pkg, "p", "build", "m.py", flag]));
    assert!(!ok(&[native, flag, pkg, "p", "build", "m.py", native]));
    assert!(ok(&[native, flag, "--instance-module=p", "build", "m.py"]));
    for mode in ["--aot", "--onefile"] {
        assert!(!ok(&[native, flag, pkg, "p", "build", "m.py", mode]));
        assert!(!ok(&["build", "m.py", mode, native, flag, pkg, "p"]));
    }
    assert!(!ok(&[native, flag, pkg, "p", "dump", "m.py"]));
    assert!(!ok(&[native, flag, pkg, "p", "probe", "m.py"]));
    assert!(!ok(&[native, flag, pkg, "p", "m.py"]));
    assert!(ok(&[native, flag, pkg, "p", "m.py", "--mode", "jit"]));
}

#[test]
fn site_hook_exclusion_is_single_and_explicit() {
    let pin = format!("port-tools==1.0:console.pth:{}", "a".repeat(64));
    let flag = "--exclude-site-hook";
    let mut cli = Cli::try_parse_from(["ryupy", "main.py", flag, &pin]).unwrap();
    cli.take_command().unwrap();
    assert_eq!(cli.exclude_site_hook.as_deref(), Some(pin.as_str()));
    assert_eq!(
        cli.cpython_provider.as_deref(),
        Some(std::path::Path::new("auto"))
    );
    assert!(Cli::try_parse_from(["ryupy", "main.py", flag, &pin, flag, &pin]).is_err());
    assert!(Cli::try_parse_from(["ryupy", "main.py", "--native", flag, &pin]).is_err());
    let mut legacy = Cli::try_parse_from(["ryupy", flag, &pin, "build", "main.py"]).unwrap();
    assert!(legacy.take_command().is_err());
}

#[test]
fn compact_provider_report_requires_one_automatic_build() {
    let flag = "--compact-provider-report";
    let provider = "--cpython-provider";
    let ok = |args: &[&str]| {
        Cli::try_parse_from(["ryupy"].into_iter().chain(args.iter().copied())).is_ok_and(
            |mut cli| {
                cli.take_checked_command(args.iter().map(std::ffi::OsString::from))
                    .is_ok()
                    && cli.compact_provider_report
                    && cli.cpython_provider.as_deref() == Some(std::path::Path::new("auto"))
            },
        )
    };
    for args in [
        vec!["main.py", flag],
        vec![flag, "main.py", "--mode", "jit"],
        vec![provider, "auto", "build", "main.py", flag, "--aot"],
        vec![
            flag,
            "build",
            "main.py",
            "--cpython-provider=auto",
            "--onefile",
        ],
    ] {
        assert!(ok(&args), "{args:?}");
    }
    for args in [
        vec![flag, "build", "main.py"],
        vec![flag, "main.py", "--native"],
        vec![flag, "main.py", provider, "provider.json"],
        vec![
            provider,
            "provider.json",
            "build",
            "main.py",
            flag,
            "--cpython-provider=auto",
        ],
        vec![flag, provider, "auto", "build", "main.py", flag],
        vec![provider, "auto", "run", "main.py", flag],
    ] {
        assert!(!ok(&args), "{args:?}");
    }
    let default = Cli::try_parse_from(["ryupy", "main.py"]).unwrap();
    assert!(!default.compact_provider_report);
}

#[test]
fn onefile_compression_is_explicit_and_checked_after_resolution() {
    use ryupy_driver::onefile::Compression;
    let flag = "--onefile-compression";
    let value = "balanced";
    let parsed = |args: &[&str]| {
        let mut cli =
            Cli::try_parse_from(["ryupy"].into_iter().chain(args.iter().copied())).ok()?;
        cli.take_checked_command(args.iter().map(std::ffi::OsString::from))
            .ok()?;
        Some(cli.compression())
    };
    assert_eq!(parsed(&["main.py"]), Some(Compression::Optimal));
    assert_eq!(
        parsed(&["build", "main.py", "--onefile"]),
        Some(Compression::Optimal)
    );
    for args in [
        vec!["main.py", flag, value],
        vec![flag, value, "--native", "main.py", "--mode", "onefile"],
        vec![
            "main.py",
            "--onefile",
            "--onefile-compression=balanced",
            "--compact-provider-report",
        ],
        vec![flag, value, "build", "main.py", "--onefile"],
        vec!["build", "main.py", "--onefile", "--aot", flag, value],
    ] {
        assert_eq!(
            parsed(&args),
            cfg!(all(
                target_os = "linux",
                target_arch = "x86_64",
                target_env = "gnu"
            ))
            .then_some(Compression::Balanced),
            "{args:?}"
        );
    }
    for args in [
        vec!["main.py", flag, "fast"],
        vec!["main.py", flag, "6"],
        vec!["main.py", flag],
        vec!["main.py", flag, value, "--standalone"],
        vec!["main.py", flag, value, "--mode", "app"],
        vec!["main.py", flag, value, "--mode", "jit"],
        vec!["main.py", flag, value, "--mode", "standalone"],
        vec![flag, value, "run", "main.py"],
        vec!["dump", "main.py", flag, value],
        vec!["probe", "main.py", flag, value],
        vec!["build", "main.py", flag, value],
        vec!["build", "main.py", "--aot", flag, value],
        vec!["--standalone", "build", "main.py", "--onefile", flag, value],
        vec![
            flag,
            value,
            "build",
            "main.py",
            "--onefile",
            "--onefile-compression=balanced",
        ],
    ] {
        assert_eq!(parsed(&args), None, "{args:?}");
    }
}

#[test]
fn detached_symbols_require_explicit_modern_linux_onefile() {
    let accepts = |args: &[&str]| -> bool {
        let Ok(mut cli) = Cli::try_parse_from(["ryupy"].into_iter().chain(args.iter().copied()))
        else {
            return false;
        };
        cli.take_checked_command(args.iter().map(std::ffi::OsString::from))
            .is_ok()
    };
    let flag = "--onefile-symbols";
    let value = "detached";
    for bad in [
        vec!["main.py", flag, value],
        vec!["main.py", "--onefile", flag, "drop"],
        vec!["main.py", "--onefile", flag, value, flag, value],
        vec!["main.py", "--standalone", flag, value],
        vec!["main.py", "--mode", "jit", flag, value],
        vec!["main.py", "--mode", "app", flag, value],
        vec![flag, value, "build", "main.py", "--onefile"],
        vec!["build", "main.py", "--onefile", flag, value],
        vec![flag, value, "run", "main.py"],
    ] {
        assert!(!accepts(&bad), "{bad:?}");
    }
    for good in [
        vec!["main.py", "--mode", "onefile", flag, value],
        vec![
            "中 文.py",
            "--onefile",
            "--onefile-symbols=detached",
            "--onefile-compression",
            "balanced",
        ],
    ] {
        assert_eq!(
            accepts(&good),
            cfg!(all(
                target_os = "linux",
                target_arch = "x86_64",
                target_env = "gnu"
            )),
            "{good:?}"
        );
    }
}

#[test]
fn explicit_native_package_is_distinct_and_requires_one_reachable_name() {
    let ok = |args: &[&str]| {
        Cli::try_parse_from(["ryupy"].into_iter().chain(args.iter().copied())).is_ok_and(
            |mut cli| {
                cli.take_checked_command(args.iter().map(std::ffi::OsString::from))
                    .is_ok()
            },
        )
    };
    let flag = "--native-aot-package";
    for mode in ["--aot", "--onefile"] {
        let tail = ["build", "main.py", mode, "--resources", "files.json"];
        let test = |head: &[&str]| ok(&[head, &tail].concat());
        assert!(test(&["--native", flag, "--instance-module=p"]));
        assert!(ok(&[
            &tail[..],
            &["--native", flag, "--instance-module", "p"]
        ]
        .concat()));
        assert!(!test(&[flag, "--instance-module=p"]));
        assert!(!test(&["--native", flag]));
        for conflict in [
            "--experimental-package-globals",
            "--onefile-symbols=detached",
        ] {
            assert!(!test(&["--native", flag, "--instance-module=p", conflict]));
        }
        for extra in [flag, "--native", "--instance-module=x"] {
            assert!(!ok(&[
                "--native",
                flag,
                "--instance-module=p",
                "build",
                "main.py",
                mode,
                "--resources",
                "files.json",
                extra,
            ]));
        }
    }
    for command in ["run", "build"] {
        assert!(!ok(&[
            "--native",
            flag,
            "--instance-module=p",
            command,
            "main.py"
        ]));
    }
}

#[test]
fn static_import_gate_requires_automatic_stock_build_or_run() {
    let gate = "--require-cil-import-plan";
    let stock = "--experimental-stock-module-namespaces";
    let provider = "--cpython-provider";
    for args in [
        vec!["ryupy", gate, stock, "main.py"],
        vec![
            "ryupy", stock, provider, "auto", "build", "entry.py", gate, "--aot",
        ],
        vec!["ryupy", gate, stock, provider, "auto", "run", "entry.py"],
    ] {
        let mut cli = Cli::try_parse_from(args).unwrap();
        cli.take_command().unwrap();
        assert!(cli.require_cil_import_plan);
    }
    for args in [
        vec!["ryupy", gate, "main.py"],
        vec!["ryupy", gate, stock, "build", "entry.py"],
        vec!["ryupy", gate, stock, provider, "manual.json", "main.py"],
        vec!["ryupy", gate, stock, provider, "auto", "probe", "entry.py"],
        vec!["ryupy", gate, stock, "main.py", "--cpython-entry"],
        vec!["ryupy", gate, stock, "main.py", "--cpython-module", "pkg"],
        vec![
            "ryupy",
            gate,
            stock,
            "main.py",
            "--cpython-dynamic-module",
            "plugin",
        ],
    ] {
        if let Ok(mut cli) = Cli::try_parse_from(args) {
            assert!(cli.take_command().is_err());
        }
    }
}

#[test]
fn static_import_omit_compiled_sources_is_never_implied() {
    let omit = "--omit-compiled-sources";
    let gate = "--require-cil-import-plan";
    let stock = "--experimental-stock-module-namespaces";
    for args in [
        vec!["ryupy", omit, "main.py"],
        vec!["ryupy", stock, omit, "main.py"],
        vec!["ryupy", omit, gate, "main.py"],
        vec!["ryupy", omit, gate, stock, "main.py", "--cpython-entry"],
    ] {
        if let Ok(mut cli) = Cli::try_parse_from(args) {
            assert!(cli.take_command().is_err());
        }
    }
    for mode in ["--aot", "--onefile"] {
        let mut cli = Cli::try_parse_from([
            "ryupy",
            stock,
            "--cpython-provider",
            "auto",
            gate,
            "build",
            "main.py",
            mode,
            omit,
        ])
        .unwrap();
        cli.take_command().unwrap();
        assert!(cli.require_cil_import_plan && cli.omit_compiled_sources);
    }
    let mut default = Cli::try_parse_from(["ryupy", stock, gate, "main.py"]).unwrap();
    default.take_command().unwrap();
    assert!(!default.omit_compiled_sources);
}

#[cfg(target_os = "linux")]
#[test]
fn explicit_owned_closure_requires_native_run_or_anchored_aot() {
    let flag = "--instance-owned-closures";
    for args in [
        vec![
            "ryupy",
            "--native",
            "run",
            "main.py",
            "--instance-module",
            "origin",
            flag,
        ],
        vec![
            "ryupy",
            "--native",
            "build",
            "main.py",
            "--onefile",
            "--resources",
            "resources.json",
            "--instance-module",
            "origin",
            flag,
        ],
    ] {
        let mut cli = Cli::try_parse_from(args.iter().copied()).unwrap();
        assert!(
            cli.take_checked_command(args.iter().skip(1).copied().map(std::ffi::OsString::from))
                .is_ok()
        );
        assert!(cli.instance_owned_closures && !cli.instance_direct_globals);
    }
    for args in [
        vec!["ryupy", "--native", "run", "main.py", flag],
        vec![
            "ryupy",
            "--native",
            "run",
            "main.py",
            "--instance-module",
            "origin",
            "--instance-direct-globals",
            flag,
        ],
        vec![
            "ryupy",
            "--native",
            "build",
            "main.py",
            "--onefile",
            "--instance-module",
            "origin",
            flag,
        ],
        vec![
            "ryupy",
            "--native",
            "main.py",
            "--instance-module",
            "origin",
            flag,
        ],
        vec![
            "ryupy",
            "run",
            "main.py",
            "--instance-module",
            "origin",
            flag,
        ],
    ] {
        if let Ok(mut cli) = Cli::try_parse_from(args.iter().copied()) {
            assert!(
                cli.take_checked_command(
                    args.iter().skip(1).copied().map(std::ffi::OsString::from)
                )
                .is_err()
            );
        }
    }
}

#[cfg(target_os = "linux")]
#[test]
fn discover_owned_closures_is_independent_and_explicit() {
    let flag = "--discover-owned-closures";
    for args in [
        vec!["ryupy", "--native", "run", "main.py", flag],
        vec![
            "ryupy",
            "--native",
            "build",
            "main.py",
            "--onefile",
            "--resources",
            "resources.json",
            flag,
        ],
    ] {
        let mut cli = Cli::try_parse_from(args.iter().copied()).unwrap();
        assert!(
            cli.take_checked_command(args.iter().skip(1).copied().map(std::ffi::OsString::from))
                .is_ok()
        );
        assert!(cli.discover_owned_closures && !cli.instance_owned_closures);
        assert!(cli.instance_modules.is_empty() && !cli.instance_direct_globals);
    }
    for args in [
        vec!["ryupy", "run", "main.py", flag],
        vec!["ryupy", "--native", "main.py", flag],
        vec!["ryupy", "--native", "build", "main.py", "--onefile", flag],
        vec![
            "ryupy",
            "--native",
            "run",
            "main.py",
            "--instance-module",
            "origin",
            flag,
        ],
        vec![
            "ryupy",
            "--native",
            "run",
            "main.py",
            "--instance-owned-closures",
            flag,
        ],
        vec![
            "ryupy",
            "--native",
            "run",
            "main.py",
            "--instance-direct-globals",
            flag,
        ],
    ] {
        if let Ok(mut cli) = Cli::try_parse_from(args.iter().copied()) {
            assert!(
                cli.take_checked_command(
                    args.iter().skip(1).copied().map(std::ffi::OsString::from)
                )
                .is_err()
            );
        }
    }
}

#[test]
fn direct_resources_reuse_only_explicit_ordinary_standalone_build() {
    for mode in [
        vec!["--standalone"],
        vec!["--mode", "standalone"],
        vec!["--mode=standalone"],
    ] {
        let args: Vec<_> = [
            "ryupy",
            "app.py",
            "--native",
            "-I",
            "site",
            "--include-module",
            "pkg.data",
        ]
        .into_iter()
        .chain(mode)
        .chain(["--resources", "resources.json", "-o", "dist"])
        .collect();
        let mut cli = Cli::try_parse_from(args.clone()).unwrap();
        assert!(matches!(
            cli.take_checked_command(args.into_iter().skip(1).map(std::ffi::OsString::from))
                .unwrap(),
            Command::Build {
                input, out_dir: Some(out), aot: true, onefile: false, macos_app: None,
                resources: Some(resources), native_binding: None, search_paths, include_modules, ..
            } if input == std::path::Path::new("app.py")
                && out == std::path::Path::new("dist")
                && resources == std::path::Path::new("resources.json")
                && search_paths.len() == 1
                && search_paths[0] == std::path::Path::new("site")
                && include_modules == ["pkg.data"]
        ));
        assert!(cli.cpython_provider.is_none());
    }
    for args in [
        vec!["ryupy", "app.py", "--native", "--mode", "standalone"],
        vec!["ryupy", "app.py", "--native", "--onefile"],
    ] {
        let mut cli = Cli::try_parse_from(args.clone()).unwrap();
        assert!(matches!(
            cli.take_checked_command(args.into_iter().skip(1).map(std::ffi::OsString::from))
                .unwrap(),
            Command::Build {
                resources: None,
                ..
            }
        ));
    }
    for args in [
        vec![
            "ryupy",
            "--native",
            "build",
            "app.py",
            "--aot",
            "--resources",
            "resources.json",
        ],
        vec![
            "ryupy",
            "--native",
            "build",
            "app.py",
            "--onefile",
            "--resources",
            "resources.json",
        ],
    ] {
        let mut cli = Cli::try_parse_from(args.clone()).unwrap();
        assert!(cli.application.resources.is_none());
        assert!(matches!(
            cli.take_checked_command(args.into_iter().skip(1).map(std::ffi::OsString::from))
                .unwrap(),
            Command::Build { resources: Some(r), .. } if r == std::path::Path::new("resources.json")
        ));
    }
}

#[test]
fn direct_resources_reject_ambiguous_or_unverified_modes() {
    let rejected = |args: Vec<&str>| {
        !Cli::try_parse_from(args.clone()).is_ok_and(|mut cli| {
            cli.take_checked_command(args.into_iter().skip(1).map(std::ffi::OsString::from))
                .is_ok()
        })
    };
    for args in [
        vec![
            "ryupy",
            "app.py",
            "--mode",
            "standalone",
            "--resources",
            "r.json",
        ],
        vec!["ryupy", "app.py", "--native", "--resources", "r.json"],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--onefile",
            "--resources",
            "r.json",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--mode",
            "jit",
            "--resources",
            "r.json",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--mode",
            "app",
            "--resources",
            "r.json",
        ],
        vec![
            "ryupy",
            "--native",
            "--resources",
            "r.json",
            "build",
            "app.py",
            "--aot",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--resources",
            "s.json",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--native-aot-package",
            "--instance-module",
            "pkg",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--instance-module",
            "ordinary",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--discover-owned-closures",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--onefile-symbols",
            "detached",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--native-locales",
            "loc.json",
        ],
        vec![
            "ryupy",
            "app.py",
            "--native",
            "--standalone",
            "--resources",
            "r.json",
            "--trace-product-v1",
        ],
    ] {
        assert!(rejected(args.clone()), "{args:?}");
    }
}

#[test]
fn exact_wheel_resources_only_accepts_direct_ordinary_native_directory() {
    let accepted = |args: Vec<&str>| {
        Cli::try_parse_from(args.clone()).is_ok_and(|mut cli| {
            cli.take_checked_command(args.into_iter().skip(1).map(std::ffi::OsString::from))
                .is_ok()
        })
    };
    let base = [
        "ryupy",
        "app.py",
        "--native",
        "--standalone",
        "--wheel-resources",
        "wheel.json",
    ];
    assert_eq!(
        accepted(base.to_vec()),
        cfg!(any(
            all(
                target_os = "linux",
                target_arch = "x86_64",
                target_env = "gnu"
            ),
            all(target_os = "macos", target_arch = "aarch64")
        ))
    );
    for extra in [
        vec!["--resources", "old.json"],
        vec!["--instance-module", "x"],
        vec!["--onefile"],
        vec!["--distribution-metadata", "old.json"],
        vec!["--native-aot-package"],
        vec!["--bundle-data", "old.json"],
    ] {
        assert!(!accepted(base.iter().copied().chain(extra).collect()));
    }
    assert!(!accepted(vec![
        "ryupy",
        "--native",
        "build",
        "app.py",
        "--aot",
        "--wheel-resources",
        "wheel.json"
    ]));
    assert!(!accepted(vec![
        "ryupy",
        "app.py",
        "--native",
        "--wheel-resources",
        "wheel.json"
    ]));
}
