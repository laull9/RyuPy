//! `ryupy` 命令行。只做参数解析与输出，逻辑全部在 `ryupy-driver`。

use std::io::IsTerminal;
use std::path::PathBuf;
use std::process::ExitCode;

use anyhow::Result;
use clap::Parser;
mod args;
use args::{Cli, Command};
use ryupy_driver::{BuildOptions, HasErrors, Session, dotnet};

fn default_out_dir(input: &std::path::Path) -> PathBuf {
    let dir = input.parent().unwrap_or_else(|| std::path::Path::new("."));
    let stem = input.file_stem().unwrap_or_default();
    // 与 CPython 存放 `foo.cpython-312.pyc` 的位置对齐：都收进源文件旁的 `__pycache__`，
    // 避免编译产物散落在源码目录里。每个入口单独一个子目录，防止不同入口互相覆盖。
    dir.join("__pycache__").join(stem)
}

fn main() -> ExitCode {
    let mut cli = Cli::parse();
    if cli.licenses {
        print!("{}", ryupy_driver::runtime_licenses());
        return ExitCode::SUCCESS;
    }
    if cli.help_advanced {
        return match args::print_advanced_help() {
            Ok(()) => ExitCode::SUCCESS,
            Err(error) => {
                eprintln!("error: {error:#}");
                ExitCode::FAILURE
            }
        };
    }
    let command = match cli.take_command() {
        Ok(command) => command,
        Err(error) => {
            eprintln!("error: {error:#}");
            return ExitCode::FAILURE;
        }
    };
    let mut sess = Session {
        #[cfg(feature = "native-text-abi")]
        experimental_native_text_abi: cli.experimental_native_text_abi,
        onefile_compression: cli.compression(),
        detached_onefile: cli.onefile_symbols.is_some(),
        native_locales: cli.native_locales,
        distribution_metadata: cli.distribution_metadata,
        #[cfg(feature = "native-forward")]
        frozen_forward_bank: if let Some(path) = &cli.frozen_forward_plan {
            if !cli.native
                || cli.cpython_provider.is_some()
                || !cli.instance_modules.is_empty()
                || !matches!(command, Command::Build { .. } | Command::Run { .. })
            {
                eprintln!("error: --frozen-forward-plan requires explicit --native run/build");
                return ExitCode::FAILURE;
            }
            match ryupy_driver::frozen_forward::Bank::load(path) {
                Ok(value) => Some(value),
                Err(err) => {
                    eprintln!("error: {err:#}");
                    return ExitCode::FAILURE;
                }
            }
        } else {
            None
        },
        cpython_provider: cli.cpython_provider,
        compact_provider_report: cli.compact_provider_report,
        strip_libpython_debug: cli.strip_libpython_debug,
        cpython_native_components: cli.cpython_native_components,
        bundle_data: cli.bundle_data,
        exclude_site_hook: cli.exclude_site_hook,
        cpython_modules: cli.cpython_modules,
        cpython_entry: cli.cpython_entry,
        cpython_dynamic_modules: cli.cpython_dynamic_modules,
        trace_product_v1: cli.trace_product_v1,
        instance_modules: cli.instance_modules,
        instance_direct_globals: cli.instance_direct_globals,
        experimental_package_globals: cli.experimental_package_globals,
        experimental_instance_star_source: cli.experimental_instance_star_source,
        experimental_package_star: cli.experimental_package_star.clone(),
        experimental_package_star_chain: cli.experimental_package_star_chain.clone(),
        experimental_package_star_mixed: cli.experimental_package_star_mixed.clone(),
        experimental_qualified_origins: cli.experimental_qualified_origins.clone(),
        experimental_origin_native_names: cli.experimental_origin_native_names.clone(),
        experimental_origin_lineage: cli.experimental_origin_lineage.clone(),
        experimental_origin_module_values: cli.experimental_origin_module_values.clone(),
        experimental_origin_package_fromlist: cli.experimental_origin_package_fromlist.clone(),
        experimental_origin_registry_tree: cli.experimental_origin_registry_tree.clone(),
        experimental_origin_values: cli.experimental_origin_values.clone(),
        experimental_origin_parents: cli.experimental_origin_parents.clone(),
        experimental_origin_registry: cli.experimental_origin_registry.clone(),
        experimental_package_star_dag: cli.experimental_package_star_dag.clone(),
        experimental_package_star_graph: cli.experimental_package_star_graph.clone(),
        experimental_ordinary_star: cli.experimental_ordinary_star,
        experimental_instance_star_overlap: cli.experimental_instance_star_overlap,
        experimental_instance_star_plan: cli
            .experimental_instance_star_plan
            .map(|s| s.split(',').map(str::to_owned).collect()),
        experimental_direct_accumulator: cli.experimental_direct_accumulator,
        experimental_records_increment: cli.experimental_records_increment,
        experimental_leaf_inline: cli.experimental_leaf_inline,
        experimental_stock_thin_functions: cli.experimental_stock_thin_functions,
        experimental_stock_module_namespaces: cli.experimental_stock_module_namespaces,
        require_cil_import_plan: cli.require_cil_import_plan,
        omit_compiled_sources: cli.omit_compiled_sources,
        diagnostic_scalar_slp: cli.diagnostic_scalar_slp,
        experimental_packed_slp: cli.experimental_packed_slp,
        ..Session::default()
    };
    if cli.native_aot_package {
        sess.native_aot_package = true;
        sess.module_environment_policy = ryupy_driver::ModuleEnvironmentPolicy::ExplicitOnly;
    }
    let result = run(command, &mut sess);

    if !sess.diagnostics.is_empty() {
        eprint!(
            "{}",
            sess.render_diagnostics(std::io::stderr().is_terminal())
        );
    }
    match result {
        Ok(code) => code,
        Err(e) if e.is::<HasErrors>() => {
            // 语义诊断已单独渲染；保留发布事务附加的诊断目录等context，不能吞掉可操作路径。
            let mut causes = e.chain().peekable();
            while let Some(context) = causes.next() {
                if causes.peek().is_some() {
                    eprintln!("{context}");
                }
            }
            ExitCode::FAILURE
        }
        Err(e) => {
            eprintln!("error: {e:#}");
            ExitCode::FAILURE
        }
    }
}

fn run(command: Command, sess: &mut Session) -> Result<ExitCode> {
    match command {
        Command::Probe {
            input,
            out_dir,
            search_paths,
            aot,
        } => {
            let out_dir = out_dir.unwrap_or_else(|| default_out_dir(&input).join("probe"));
            let report = ryupy_driver::probe_sources(
                sess,
                &BuildOptions {
                    input,
                    out_dir,
                    search_paths,
                    aot,
                },
            )?;
            println!("{report}");
            Ok(ExitCode::SUCCESS)
        }
        Command::Build {
            input,
            diagnostic_stages,
            out_dir,
            aot,
            onefile,
            macos_app,
            resources,
            native_binding,
            search_paths,
            include_modules,
        } => {
            sess.trace_entry = ryupy_driver::TraceEntry::StandaloneMain;
            sess.diagnostic_stages = diagnostic_stages;
            sess.include_modules = include_modules;
            if macos_app.is_some() && !cfg!(target_os = "macos") {
                anyhow::bail!("--mode app 仅支持在 macOS 上本机构建");
            }
            let aot = aot || onefile;
            if aot {
                dotnet::require_sdk()?;
            }
            let out_dir = out_dir.unwrap_or_else(|| {
                if aot {
                    input
                        .parent()
                        .filter(|p| !p.as_os_str().is_empty())
                        .unwrap_or_else(|| std::path::Path::new("."))
                        .to_path_buf()
                } else {
                    default_out_dir(&input)
                }
            });
            let options = BuildOptions {
                input,
                out_dir,
                aot,
                search_paths,
            };
            if let Some(name) = macos_app {
                let bundle = ryupy_driver::build_macos_app(sess, &options, &name)?;
                eprintln!("已生成 {}", bundle.display());
                return Ok(ExitCode::SUCCESS);
            }
            let build = if onefile {
                ryupy_driver::build_onefile
            } else {
                ryupy_driver::build_configured
            };
            let artifacts = build(
                sess,
                &options,
                resources.as_deref(),
                native_binding.as_deref(),
            )?;
            if let Some(exe) = artifacts.native_exe {
                eprintln!("CIL 中间产物：{}", artifacts.dll.display());
                if sess.detached_onefile
                    && let Some(kit) = artifacts.manifest.as_ref().and_then(|p| p.parent())
                {
                    eprintln!(
                        "私有调试套件（请单独保留，不随应用分发）：{}",
                        kit.display()
                    );
                }
                eprintln!("已生成 {}", exe.display());
            } else {
                eprintln!("已生成 {}", artifacts.dll.display());
            }
            if sess.diagnostic_stages
                && let Some(manifest) = artifacts.manifest
            {
                eprintln!(
                    "{}：{}",
                    if onefile {
                        "内嵌 standalone 清单"
                    } else if aot {
                        "AOT 清单"
                    } else {
                        "产物清单"
                    },
                    manifest.display()
                );
            }
            Ok(ExitCode::SUCCESS)
        }
        Command::Run {
            input,
            diagnostic_stages,
            search_paths,
            include_modules,
        } => {
            dotnet::require_runtime()?;
            sess.trace_entry = ryupy_driver::TraceEntry::StandaloneMain;
            sess.diagnostic_stages = diagnostic_stages;
            sess.include_modules = include_modules;
            let out_dir = default_out_dir(&input);
            let artifacts = ryupy_driver::build(
                sess,
                &BuildOptions {
                    input,
                    out_dir,
                    aot: false,
                    search_paths,
                },
            )?;
            // 公开run与交付使用同一apphost；继承终端stdin/stdout，保留真实退出码。
            let mut command = if let Some(executable) = artifacts.native_exe {
                std::process::Command::new(executable)
            } else {
                let mut command = std::process::Command::new(dotnet::dotnet_exe());
                command.arg(&artifacts.dll);
                command
            };
            let status = command.status()?;
            Ok(ExitCode::from(status.code().unwrap_or(1) as u8))
        }
        Command::Dump { input, emit } => {
            if !sess.cpython_modules.is_empty()
                || sess.cpython_entry
                || !sess.cpython_dynamic_modules.is_empty()
            {
                anyhow::bail!(
                    "dump 不支持 --cpython-module / --cpython-entry / --cpython-dynamic-module"
                );
            }
            print!("{}", ryupy_driver::dump(sess, &input, emit.into())?);
            Ok(ExitCode::SUCCESS)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stock_thin_flag_is_explicit_for_every_command() {
        for command in ["build", "run", "dump"] {
            let default = Cli::try_parse_from(["ryupy", command, "input.py"]).unwrap();
            assert!(!default.experimental_stock_thin_functions);
            for args in [
                vec![
                    "ryupy",
                    "--experimental-stock-thin-functions",
                    command,
                    "input.py",
                ],
                vec![
                    "ryupy",
                    command,
                    "input.py",
                    "--experimental-stock-thin-functions",
                ],
            ] {
                assert!(
                    Cli::try_parse_from(args)
                        .unwrap()
                        .experimental_stock_thin_functions
                );
            }
        }
    }

    #[test]
    fn direct_accumulator_is_explicit_for_every_command() {
        for command in ["build", "run", "dump"] {
            let default = Cli::try_parse_from(["ryupy", command, "input.py"]).unwrap();
            assert!(!default.experimental_direct_accumulator);
            for arguments in [
                vec![
                    "ryupy",
                    "--experimental-direct-accumulator",
                    command,
                    "input.py",
                ],
                vec![
                    "ryupy",
                    command,
                    "input.py",
                    "--experimental-direct-accumulator",
                ],
            ] {
                let enabled = Cli::try_parse_from(arguments).unwrap();
                assert!(enabled.experimental_direct_accumulator);
            }
        }
    }

    #[test]
    fn direct_accumulator_flag_rejects_unrecognized_values() {
        // 它是明确的布尔开关，不接受可能被误读为其它优化模式的字符串。
        assert!(
            Cli::try_parse_from([
                "ryupy",
                "--experimental-direct-accumulator=unknown",
                "build",
                "input.py",
            ])
            .is_err()
        );
    }
}

#[cfg(test)]
mod leaf_flag_tests {
    use super::*;
    #[test]
    fn leaf_inline_is_explicit_independent_and_composable() {
        for command in ["build", "run", "dump"] {
            let default = Cli::try_parse_from(["ryupy", command, "input.py"]).unwrap();
            assert!(!default.experimental_leaf_inline && !default.experimental_direct_accumulator);
            for arguments in [
                vec!["ryupy", "--experimental-leaf-inline", command, "input.py"],
                vec!["ryupy", command, "input.py", "--experimental-leaf-inline"],
            ] {
                let leaf = Cli::try_parse_from(arguments).unwrap();
                assert!(leaf.experimental_leaf_inline && !leaf.experimental_direct_accumulator);
            }
            let both = Cli::try_parse_from([
                "ryupy",
                "--experimental-direct-accumulator",
                command,
                "input.py",
                "--experimental-leaf-inline",
            ])
            .unwrap();
            assert!(both.experimental_leaf_inline && both.experimental_direct_accumulator);
        }
        assert!(
            Cli::try_parse_from([
                "ryupy",
                "--experimental-leaf-inline=unknown",
                "build",
                "input.py"
            ])
            .is_err()
        );
    }
}

#[cfg(test)]
mod slp_flag_tests {
    use super::*;

    #[test]
    fn scalar_slp_control_is_explicit_and_does_not_enable_other_experiments() {
        for command in ["build", "run", "dump"] {
            let default = Cli::try_parse_from(["ryupy", command, "input.py"]).unwrap();
            assert!(!default.diagnostic_scalar_slp && !default.experimental_packed_slp);
            let selected =
                Cli::try_parse_from(["ryupy", command, "input.py", "--diagnostic-scalar-slp"])
                    .unwrap();
            assert!(selected.diagnostic_scalar_slp);
            assert!(
                !selected.experimental_direct_accumulator && !selected.experimental_leaf_inline
            );
        }
        assert!(
            Cli::try_parse_from([
                "ryupy",
                "--diagnostic-scalar-slp=unknown",
                "build",
                "input.py",
            ])
            .is_err()
        );
    }
}

#[cfg(test)]
mod packed_slp_flag_tests {
    use super::*;
    #[test]
    fn packed_slp_is_explicit_and_exclusive_with_scalar_control() {
        for command in ["build", "run", "dump"] {
            let selected =
                Cli::try_parse_from(["ryupy", command, "input.py", "--experimental-packed-slp"])
                    .unwrap();
            assert!(selected.experimental_packed_slp && !selected.diagnostic_scalar_slp);
            assert!(
                Cli::try_parse_from([
                    "ryupy",
                    command,
                    "input.py",
                    "--experimental-packed-slp",
                    "--diagnostic-scalar-slp",
                ])
                .is_err()
            );
        }
    }
}

#[cfg(test)]
mod include_module_tests {
    use super::*;
    #[test]
    fn resources_and_binding_compose_only_with_aot() {
        let args = [
            "ryupy",
            "build",
            "app.py",
            "--resources",
            "resources.json",
            "--native-binding",
            "binding.json",
        ];
        assert!(Cli::try_parse_from(args).is_err());
        assert!(Cli::try_parse_from(args.into_iter().chain(["--aot"])).is_ok());
        assert!(Cli::try_parse_from(args.into_iter().chain(["--onefile"])).is_ok());
        assert!(Cli::try_parse_from(args.into_iter().chain(["--aot", "--onefile"])).is_ok());
    }
    #[test]
    fn include_module_is_repeatable_for_build_and_run() {
        for command in ["build", "run"] {
            let cli = Cli::try_parse_from([
                "ryupy",
                command,
                "main.py",
                "--include-module",
                "pkg.fonts",
                "--include-module",
                "other",
            ])
            .unwrap();
            let names = match cli.command.unwrap() {
                Command::Build {
                    include_modules, ..
                }
                | Command::Run {
                    include_modules, ..
                } => include_modules,
                _ => panic!("build/run expected"),
            };
            assert_eq!(names, ["pkg.fonts", "other"]);
        }
    }
    #[test]
    fn include_does_not_enable_dump_or_jit_resource_copy() {
        assert!(
            Cli::try_parse_from(["ryupy", "dump", "main.py", "--include-module", "pkg"]).is_err()
        );
        assert!(
            Cli::try_parse_from([
                "ryupy",
                "build",
                "main.py",
                "--include-module",
                "pkg",
                "--resources",
                "data.json"
            ])
            .is_err()
        );
    }
}

#[cfg(test)]
mod instance_module_tests {
    use super::*;
    #[test]
    fn instance_module_is_explicit_repeatable_and_separate_from_include() {
        let cli = Cli::try_parse_from([
            "ryupy",
            "run",
            "main.py",
            "--instance-module",
            "a",
            "--instance-module",
            "b",
            "--include-module",
            "c",
        ])
        .unwrap();
        assert_eq!(cli.instance_modules, ["a", "b"]);
        let Command::Run {
            include_modules, ..
        } = cli.command.unwrap()
        else {
            panic!("run");
        };
        assert_eq!(include_modules, ["c"]);
    }
}

#[cfg(test)]
mod records_flag_tests {
    use super::*;
    #[test]
    fn records_flag_is_explicit_and_false_by_default() {
        for command in ["build", "run", "dump"] {
            let default = Cli::try_parse_from(["ryupy", command, "input.py"]).unwrap();
            assert!(!default.experimental_records_increment);
            let selected = Cli::try_parse_from([
                "ryupy",
                command,
                "input.py",
                "--experimental-records-increment",
            ])
            .unwrap();
            assert!(selected.experimental_records_increment);
            assert!(
                !selected.experimental_direct_accumulator && !selected.experimental_leaf_inline
            );
        }
    }
}
