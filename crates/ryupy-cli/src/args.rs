//! 命令行意图模型：入口文件＋发布形态，普通调用自动选择兼容环境；旧子命令保留行为。
use anyhow::{Context, Result};
use clap::{Args, CommandFactory, Parser, ValueEnum};
#[path = "args_commands.rs"]
mod commands;
pub(super) use commands::Command;
use std::path::PathBuf;

#[derive(Parser)]
#[command(
    name = "ryupy",
    version,
    about = "将 Python 项目编译为独立应用",
    override_usage = "ryupy [OPTIONS] <ENTRY.py>\n       ryupy <COMMAND> [ARGS]",
    subcommand_negates_reqs = true,
    arg_required_else_help = true,
    after_help = "常用：ryupy main.py --onefile\n目录发布：ryupy main.py --mode standalone\nmacOS 应用：ryupy main.py --mode app --app-name MyApp\n原生执行域：ryupy main.py --native\n高级参数：ryupy --help-advanced"
)]
pub(super) struct Cli {
    /// CPython provider 声明路径，或 auto 自动匹配当前 Python 环境
    #[arg(long, global = true, hide = true)]
    pub(super) cpython_provider: Option<PathBuf>,
    /// 自动 provider 构建时仅压紧审计报告 JSON 排版，保留完整目录和全部字段
    #[arg(long, global = true, conflicts_with = "native")]
    pub(super) compact_provider_report: bool,
    /// Linux glibc x64 自动 PBS AOT：移除随包 libpython 的 DWARF；旧 build 需 --cpython-provider auto
    #[arg(long, global = true, conflicts_with_all = ["native", "licenses", "help_advanced"])]
    pub(super) strip_libpython_debug: bool,
    /// 仅 Linux glibc x64 单文件：balanced 用更长打包时间换取更小体积（Brotli 6）
    #[arg(long, global = true, value_parser = ["balanced"])]
    onefile_compression: Option<String>,
    /// 仅 Linux glibc x64，须显式 --onefile。新建不可覆盖的 .detached 套件；仅分发 onefile/ 中的程序。
    #[arg(long, value_parser = ["detached"])]
    pub(super) onefile_symbols: Option<String>,
    /// 显式原生组件来源、许可证与ABI清单（需CPython provider）
    #[arg(long, global = true, conflicts_with = "native")]
    pub(super) cpython_native_components: Option<PathBuf>,
    /// 排除一个已审计的启动钩子：发行名==版本:文件名.pth:sha256（仅自动应用入口）
    #[arg(long, conflicts_with = "native")]
    pub(super) exclude_site_hook: Option<String>,
    /// 显式随包非 Python 应用数据清单（部署到随包编译源码根，JIT/AOT/OneFile 共用）
    #[arg(long, global = true, conflicts_with = "native")]
    pub(super) bundle_data: Option<PathBuf>,
    /// 显式冻结的 AST 转发输入，仅限实验性 native 源码编译。
    #[cfg(feature = "native-forward")]
    #[arg(long, global = true, hide = true)]
    pub(super) frozen_forward_plan: Option<PathBuf>,
    /// 纯原生 gettext 目录清单，随应用静态冻结，无宿主目录搜索
    #[arg(long, global = true, hide = true)]
    pub(super) native_locales: Option<PathBuf>,
    /// 显式封闭分发快照请求（JIT/AOT）；不改变sys.path
    #[arg(long, global = true, hide = true)]
    pub(super) distribution_metadata: Option<PathBuf>,
    /// 强制有限trace V1：域外整产物编译拒绝；普通build/run无flag自动检查有限域
    #[arg(long, global = true, hide = true)]
    pub(super) trace_product_v1: bool,
    /// 显式启用已发现源码模块的真实实例全局；不会自动包含模块（可重复）
    #[arg(long = "instance-module", global = true, hide = true)]
    pub(super) instance_modules: Vec<String>,
    /// 显式普通Instance的直接globals冷路；不支持推导式或间接builtin调用
    #[arg(long, global = true, hide = true)]
    pub(super) instance_direct_globals: bool,
    /// 显式一份普通硬源码的嵌套公开cell；不授予直接globals。
    #[arg(long, global = true, hide = true)]
    pub(super) instance_owned_closures: bool,
    /// 显式冷证明普通工厂返回值的命名空间需求，不接受手选模块或直接globals。
    #[arg(long, global = true, hide = true)]
    pub(super) discover_owned_closures: bool,
    /// 仅选择实际源码图中的原生JIT包，启用权威字典和急切推导式环境。
    #[arg(long, global = true, hide = true)]
    pub(super) experimental_package_globals: bool,
    /// 只允许显式实例包的直系单个源码文件。
    #[arg(
        long,
        global = true,
        hide = true,
        requires = "experimental_package_globals"
    )]
    pub(super) experimental_instance_star_source: Option<String>,
    /// 隔离普通原生动态字典星号接收站点；仅显式 native run/build。
    #[arg(long, global = true, hide = true, requires = "native")]
    pub(super) experimental_native_star_receiver: bool,
    /// 隔离实验：同一包边的纯字面量前序及安全覆盖。仍仅限原生 JIT。
    #[arg(
        long,
        global = true,
        hide = true,
        requires = "experimental_instance_star_source"
    )]
    pub(super) experimental_instance_star_overlap: bool,
    /// 显式有序实例实验：直系来源逗号序列；末项可加 :私有键 请求一次经证明的父包回读。
    #[arg(
        long,
        global = true,
        hide = true,
        requires = "experimental_package_globals"
    )]
    pub(super) experimental_instance_star_plan: Option<String>,
    /// 单一顶层源码包的静态 NativeAOT，必须具备完整显式资源锚点。
    #[arg(long, global = true, hide = true)]
    pub(super) native_aot_package: bool,
    /// 实验：将受守卫循环累加展开成直接 CIL（不保证更快；默认使用 holder）
    #[arg(long, global = true, hide = true)]
    pub(super) experimental_direct_accumulator: bool,
    /// 实验：records已物化key守卫（需专用构建，默认关闭，不保证收益）
    #[arg(long, global = true, hide = true)]
    pub(super) experimental_records_increment: bool,
    /// 实验：受守卫纯叶调用内联（默认关闭，不保证更快）
    #[arg(long, global = true, hide = true)]
    pub(super) experimental_leaf_inline: bool,
    /// 候选：单源码入口的静态薄函数。
    #[arg(long, global = true)]
    pub(super) experimental_stock_thin_functions: bool,
    /// 实验：本次源码图使用provider权威模块字典，正文仍编译为CIL
    #[arg(long, global = true, conflicts_with_all = ["native", "experimental_stock_thin_functions", "instance_modules", "instance_direct_globals", "cpython_entry", "cpython_modules"])]
    pub(super) experimental_stock_module_namespaces: bool,
    /// 静态导入门：权威模块字典下仅接受已编译源码和冻结解释器的内建模块；不证明动态执行
    #[arg(long, global = true, conflicts_with_all = ["native", "cpython_entry", "cpython_modules", "cpython_dynamic_modules"])]
    pub(super) require_cil_import_plan: bool,
    /// 仅在受限导入门下不复制已编译应用的 .py 正文；保留虚拟位置，不保证源码反射
    #[arg(long, global = true)]
    pub(super) omit_compiled_sources: bool,
    /// 诊断：保SLP守卫/物化，以标量运算作为packed SIMD的公平控制组
    #[arg(
        long,
        global = true,
        hide = true,
        conflicts_with = "experimental_packed_slp"
    )]
    pub(super) diagnostic_scalar_slp: bool,
    /// 实验：真正packed两lane SLP（相对同守卫标量未获净收益，默认关闭）
    #[arg(
        long,
        global = true,
        hide = true,
        conflicts_with = "diagnostic_scalar_slp"
    )]
    pub(super) experimental_packed_slp: bool,
    /// 实验：在原生执行域只解析真实文本布局和已缓存 UTF-8，不安装模块 provider。
    #[cfg(feature = "native-text-abi")]
    #[arg(long, global=true, requires="native", conflicts_with_all=["omit_compiled_sources","require_cil_import_plan","native_aot_package","experimental_package_globals","native_locales","instance_modules","trace_product_v1"])]
    pub(super) experimental_native_text_abi: bool,
    /// 强制使用纯 RyuPy 执行域
    #[arg(long, global = true, conflicts_with = "cpython_provider")]
    pub(super) native: bool,
    /// 显式将本地整模块/包委派给随包 CPython 解释执行（可重复，禁止静默回退）
    #[arg(long = "cpython-module", global = true, conflicts_with = "native")]
    pub(super) cpython_modules: Vec<String>,
    /// 显式将应用入口（__main__）委派给随包 CPython 解释执行（禁止静默回退）
    #[arg(long = "cpython-entry", global = true, conflicts_with = "native")]
    pub(super) cpython_entry: bool,
    /// 显式补充动态导入的第三方 CPython 模块（如 aiosqlite、httpx；可重复）
    #[arg(
        long = "cpython-dynamic-module",
        global = true,
        conflicts_with = "native"
    )]
    pub(super) cpython_dynamic_modules: Vec<String>,
    /// 显示兼容参数与实验诊断选项
    #[arg(long, global = true)]
    pub(super) help_advanced: bool,
    /// 显示内嵌运行时组件的第三方许可证
    #[arg(long, global = true)]
    pub(super) licenses: bool,
    #[command(flatten)]
    pub(super) application: Application,
    /// 保留旧构建、运行、探测与IR诊断入口
    #[command(subcommand)]
    pub(super) command: Option<Command>,
}

/// 应用发布的最小输入；依赖、Python版本和AOT接线由驱动推导。
#[derive(Args, Default)]
pub(super) struct Application {
    /// Python 项目入口文件；本地导入自动进入编译图
    #[arg(required_unless_present_any = ["help_advanced", "licenses"])]
    pub input: Option<PathBuf>,
    /// 发布形态，默认 onefile
    #[arg(long, value_enum, conflicts_with_all = ["onefile", "standalone"])]
    pub mode: Option<Mode>,
    /// macOS .app 显示名（默认采用入口文件名）
    #[arg(long, requires = "mode")]
    pub app_name: Option<String>,
    /// 发布单一原生可执行文件（默认）
    #[arg(long, conflicts_with = "standalone")]
    pub onefile: bool,
    /// 发布独立运行目录
    #[arg(long)]
    pub standalone: bool,
    /// 输出根目录，默认 ./dist
    #[arg(short, long, visible_alias = "output-dir")]
    pub out_dir: Option<PathBuf>,
    /// 额外源码搜索根，可重复
    #[arg(short = 'I', long = "search-path")]
    pub search_paths: Vec<PathBuf>,
    /// 显式补充动态导入的本地模块，可重复
    #[arg(long = "include-module")]
    pub include_modules: Vec<String>,
    /// 显式原生目录发布资源清单（与旧 build --resources 相同）。
    #[arg(long, requires = "native", conflicts_with_all = ["licenses", "help_advanced"])]
    pub resources: Option<PathBuf>,
    /// 显式同根原wheel库存及精确字节资源schema2（Linux glibc x64或macOS arm64）。
    #[arg(long, requires = "native", conflicts_with_all = ["resources", "licenses", "help_advanced"])]
    pub wheel_resources: Option<PathBuf>,
}

#[derive(Clone, Copy, ValueEnum)]
pub(super) enum Mode {
    Onefile,
    Standalone,
    App,
    Jit,
}

impl Cli {
    pub(super) fn compression(&self) -> ryupy_driver::onefile::Compression {
        if self.onefile_compression.is_some() {
            ryupy_driver::onefile::Compression::Balanced
        } else {
            ryupy_driver::onefile::Compression::Optimal
        }
    }

    /// 新入口以交付应用为默认；旧子命令继续使用原执行域和输出约定。
    pub(super) fn take_command(&mut self) -> Result<Command> {
        self.take_checked_command(std::env::args_os().skip(1))
    }

    fn take_checked_command(
        &mut self,
        argv: impl IntoIterator<Item = std::ffi::OsString>,
    ) -> Result<Command> {
        let legacy = self.command.is_some();
        if self.application.wheel_resources.is_some() {
            anyhow::ensure!(
                cfg!(any(
                    all(
                        target_os = "linux",
                        target_arch = "x86_64",
                        target_env = "gnu"
                    ),
                    all(target_os = "macos", target_arch = "aarch64")
                )),
                "--wheel-resources 仅支持 Linux glibc x64 或 macOS arm64"
            );
            anyhow::ensure!(
                self.cpython_provider.is_none()
                    && self.cpython_native_components.is_none()
                    && self.bundle_data.is_none()
                    && !self.cpython_entry
                    && self.cpython_modules.is_empty()
                    && self.cpython_dynamic_modules.is_empty()
                    && !self.require_cil_import_plan
                    && !self.omit_compiled_sources
                    && !self.experimental_native_star_receiver
                    && self.experimental_instance_star_source.is_none()
                    && !self.experimental_instance_star_overlap
                    && self.experimental_instance_star_plan.is_none(),
                "--wheel-resources 不接受provider/额外数据或实验性来源权限"
            );
        }
        if self.application.resources.is_some() || self.application.wheel_resources.is_some() {
            anyhow::ensure!(
                !legacy
                    && self.native
                    && !self.application.onefile
                    && (self.application.standalone
                        || matches!(self.application.mode, Some(Mode::Standalone)))
                    && self.onefile_symbols.is_none()
                    && self.onefile_compression.is_none()
                    && self.instance_modules.is_empty()
                    && !self.instance_direct_globals
                    && !self.instance_owned_closures
                    && !self.discover_owned_closures
                    && !self.native_aot_package
                    && !self.experimental_package_globals
                    && !self.experimental_stock_thin_functions
                    && !self.experimental_stock_module_namespaces
                    && !self.trace_product_v1
                    && self.native_locales.is_none()
                    && self.distribution_metadata.is_none()
                    && !self.experimental_direct_accumulator
                    && !self.experimental_records_increment
                    && !self.experimental_leaf_inline
                    && !self.diagnostic_scalar_slp
                    && !self.experimental_packed_slp,
                "--resources 应用入口仅支持普通显式 --native --standalone 或 --mode standalone；其它资源构建仍使用旧 build 入口"
            );
            #[cfg(feature = "native-forward")]
            anyhow::ensure!(
                self.frozen_forward_plan.is_none(),
                "--resources 应用入口不支持实验性转发"
            );
            #[cfg(feature = "native-text-abi")]
            anyhow::ensure!(
                !self.experimental_native_text_abi,
                "--resources 应用入口不支持实验性文本ABI"
            );
        }
        if self.onefile_symbols.is_some() {
            anyhow::ensure!(
                !legacy
                    && (self.application.onefile
                        || matches!(self.application.mode, Some(Mode::Onefile))),
                "--onefile-symbols detached 仅支持应用入口显式 --onefile 或 --mode onefile"
            );
            anyhow::ensure!(
                cfg!(all(
                    target_os = "linux",
                    target_arch = "x86_64",
                    target_env = "gnu"
                )),
                "--onefile-symbols detached 仅支持 Linux glibc x64"
            );
        }
        let command = self.resolve_command()?;
        if let Command::Run { script_args, .. } = &command {
            // .NET Main(string[]) 未认证的非Unicode系统参数不能被替换后悄悄传进Python业务。
            anyhow::ensure!(
                script_args.iter().all(|arg| arg.to_str().is_some()),
                "run 应用参数必须为有效 Unicode（无效 UTF-8/UTF-16 不支持）"
            );
        }
        let argv: Vec<_> = argv.into_iter().collect();
        anyhow::ensure!(
            !self.omit_compiled_sources || self.require_cil_import_plan,
            "--omit-compiled-sources 需要 --require-cil-import-plan"
        );
        if self.require_cil_import_plan {
            anyhow::ensure!(
                self.experimental_stock_module_namespaces
                    && self.cpython_provider.as_deref() == Some(std::path::Path::new("auto"))
                    && matches!(
                        &command,
                        Command::Build {
                            native_binding: None,
                            ..
                        } | Command::Run { .. }
                    ),
                "--require-cil-import-plan 仅支持 --experimental-stock-module-namespaces、自动 provider 和无绑定 build/run"
            );
        }
        if self.strip_libpython_debug {
            let mut flags = 0;
            let mut providers = 0;
            for arg in argv.iter().take_while(|arg| *arg != "--") {
                match arg.to_str() {
                    Some("--strip-libpython-debug") => flags += 1,
                    Some(s)
                        if s == "--cpython-provider" || s.starts_with("--cpython-provider=") =>
                    {
                        providers += 1
                    }
                    _ => {}
                }
            }
            let app = &self.application;
            anyhow::ensure!(
                flags == 1
                    && providers <= 1
                    && !self.native
                    && self.onefile_symbols.is_none()
                    && (!legacy
                        || (app.mode.is_none()
                            && !app.standalone
                            && !app.onefile
                            && app.app_name.is_none()
                            && app.input.is_none()))
                    && matches!(
                        &command,
                        Command::Build {
                            aot,
                            onefile,
                            native_binding: None,
                            macos_app: None,
                            ..
                        } if *aot || *onefile
                    ),
                "--strip-libpython-debug 仅限目录或单文件 AOT，禁止重复、绑定或分离符号"
            );
            anyhow::ensure!(
                self.cpython_provider.as_deref() == Some(std::path::Path::new("auto")),
                "--strip-libpython-debug 需要自动 provider；旧 build 请显式添加 --cpython-provider auto"
            );
            anyhow::ensure!(
                cfg!(all(
                    target_os = "linux",
                    target_arch = "x86_64",
                    target_env = "gnu"
                )),
                "--strip-libpython-debug 仅支持 Linux glibc x64"
            );
            anyhow::ensure!(
                std::env::var_os("RYUPY_CPYTHON_STRIP_DEBUG").is_none(),
                "--strip-libpython-debug 与已设置的 RYUPY_CPYTHON_STRIP_DEBUG 互斥"
            );
        }
        if self.instance_owned_closures {
            let mut counts = [0usize; 3];
            for arg in argv.iter().take_while(|arg| *arg != "--") {
                match arg.to_str().and_then(|s| s.split('=').next()) {
                    Some("--instance-owned-closures") => counts[0] += 1,
                    Some("--instance-module") => counts[1] += 1,
                    Some("--native") => counts[2] += 1,
                    _ => {}
                }
            }
            anyhow::ensure!(
                cfg!(target_os = "linux")
                    && legacy
                    && counts == [1, 1, 1]
                    && self.native
                    && self.instance_modules.len() == 1
                    && !self.discover_owned_closures
                    && !self.instance_direct_globals
                    && !self.native_aot_package
                    && !self.experimental_package_globals
                    && !self.experimental_stock_module_namespaces
                    && !self.experimental_stock_thin_functions
                    && !self.trace_product_v1
                    && self.cpython_provider.is_none()
                    && self.native_locales.is_none()
                    && self.distribution_metadata.is_none()
                    && self.onefile_symbols.is_none()
                    && (matches!(
                        &command,
                        Command::Run {
                            search_paths,
                            include_modules,
                            ..
                        } if search_paths.is_empty() && include_modules.is_empty()
                    ) || matches!(
                        &command,
                        Command::Build {
                            aot,
                            onefile,
                            resources: Some(_),
                            native_binding: None,
                            macos_app: None,
                            search_paths,
                            include_modules,
                            ..
                        } if (*aot || *onefile) && search_paths.is_empty() && include_modules.is_empty()
                    )),
                "--instance-owned-closures 需要原生单一普通硬源码"
            );
        }
        if self.discover_owned_closures {
            let mut counts = [0usize; 2];
            for arg in argv.iter().take_while(|arg| *arg != "--") {
                match arg.to_str().and_then(|s| s.split('=').next()) {
                    Some("--discover-owned-closures") => counts[0] += 1,
                    Some("--native") => counts[1] += 1,
                    _ => {}
                }
            }
            anyhow::ensure!(
                cfg!(target_os = "linux")
                    && legacy
                    && counts == [1, 1]
                    && self.native
                    && self.instance_modules.is_empty()
                    && !self.instance_owned_closures
                    && !self.instance_direct_globals
                    && !self.native_aot_package
                    && !self.experimental_package_globals
                    && !self.experimental_stock_module_namespaces
                    && !self.experimental_stock_thin_functions
                    && !self.trace_product_v1
                    && self.cpython_provider.is_none()
                    && self.native_locales.is_none()
                    && self.distribution_metadata.is_none()
                    && self.onefile_symbols.is_none()
                    && (matches!(
                        &command,
                        Command::Run {
                            search_paths,
                            include_modules,
                            ..
                        } if search_paths.is_empty() && include_modules.is_empty()
                    ) || matches!(
                        &command,
                        Command::Build {
                            aot,
                            onefile,
                            resources: Some(_),
                            native_binding: None,
                            macos_app: None,
                            search_paths,
                            include_modules,
                            ..
                        } if (*aot || *onefile) && search_paths.is_empty() && include_modules.is_empty()
                    )),
                "--discover-owned-closures 需要原生普通硬源码图，不能混用手选模块"
            );
        }
        if self.native_aot_package {
            let mut counts = [0; 3];
            for arg in argv.iter().take_while(|arg| *arg != "--") {
                match arg.to_str() {
                    Some("--native-aot-package") => counts[0] += 1,
                    Some("--native") => counts[1] += 1,
                    Some(s) if s == "--instance-module" || s.starts_with("--instance-module=") => {
                        counts[2] += 1
                    }
                    _ => {}
                }
            }
            anyhow::ensure!(
                counts == [1, 1, 1]
                    && self.native
                    && self.instance_modules.len() == 1
                    && self.onefile_symbols.is_none()
                    && !self.experimental_package_globals
                    && self.cpython_provider.is_none()
                    && matches!(
                        &command,
                        Command::Build {
                            aot,
                            onefile,
                            resources: Some(_),
                            native_binding: None,
                            macos_app: None,
                            search_paths,
                            include_modules,
                            ..
                        } if (*aot || *onefile) && search_paths.is_empty() && include_modules.is_empty()
                    ),
                "--native-aot-package 仅限显式 --native build --aot/--onefile，单个 --instance-module 和完整 --resources"
            );
        }
        if self.onefile_compression.is_some() {
            let count = argv
                .iter()
                .take_while(|arg| *arg != "--")
                .filter(|arg| {
                    *arg == "--onefile-compression"
                        || arg.to_string_lossy().starts_with("--onefile-compression=")
                })
                .count();
            let app = &self.application;
            anyhow::ensure!(
                count == 1
                    && matches!(&command, Command::Build { onefile: true, .. })
                    && (!legacy
                        || (app.mode.is_none()
                            && !app.standalone
                            && !app.onefile
                            && app.app_name.is_none()
                            && app.input.is_none())),
                "--onefile-compression 仅限单文件发布，禁止重复或混用发布形态"
            );
            self.compression().validate()?;
        }
        // subcommand_negates_reqs 会跳过子命令前全局参数的 requires；只看最终解析结果。
        if self.native_locales.is_some() {
            let declarations = argv
                .into_iter()
                .take_while(|arg| arg != "--")
                .filter(|arg| {
                    let arg = arg.to_string_lossy();
                    arg == "--native-locales" || arg.starts_with("--native-locales=")
                })
                .count();
            anyhow::ensure!(
                declarations == 1
                    && self.native
                    && self.cpython_provider.is_none()
                    && !self.experimental_package_globals
                    && !self.compact_provider_report
                    && matches!(
                        &command,
                        Command::Build {
                            native_binding: None,
                            ..
                        } | Command::Run { .. }
                    ),
                "--native-locales 仅限原生 --native build/run，翻译声明不可重复"
            );
        } else if self.compact_provider_report {
            // 最终环境已解析；跨子命令重复的 global 参数可能被 clap 合并覆盖。
            let mut providers = 0;
            let mut flags = 0;
            for arg in argv.into_iter().take_while(|arg| arg != "--") {
                match arg.to_str() {
                    Some("--compact-provider-report") => flags += 1,
                    Some(s)
                        if s == "--cpython-provider" || s.starts_with("--cpython-provider=") =>
                    {
                        providers += 1
                    }
                    _ => {}
                }
            }
            anyhow::ensure!(
                flags <= 1
                    && providers <= 1
                    && matches!(&command, Command::Build { .. })
                    && !self.native
                    && !self.experimental_package_globals
                    && self.cpython_provider.as_deref() == Some(std::path::Path::new("auto")),
                "--compact-provider-report 仅适用于自动 CPython provider 构建，选项不可重复"
            );
        } else if self.experimental_package_globals {
            // clap 合并子命令两侧的 global 参数时可能覆盖整组值，包括重复/空值。
            // 不二次绑定参数，只对照实际出现次数，发生丢失即拒绝，避免选择错误的包。
            let mut counts = [0usize; 6];
            for arg in argv.into_iter().take_while(|arg| arg != "--") {
                match arg.to_str().and_then(|s| s.split('=').next()) {
                    Some("--experimental-package-globals") => counts[0] += 1,
                    Some("--native") => counts[1] += 1,
                    Some("--instance-module") => counts[2] += 1,
                    Some("--experimental-instance-star-source") => counts[3] += 1,
                    Some("--experimental-instance-star-overlap") => counts[4] += 1,
                    Some("--experimental-instance-star-plan") => counts[5] += 1,
                    _ => {}
                }
            }
            let star = usize::from(self.experimental_instance_star_source.is_some());
            anyhow::ensure!(
                counts
                    == [
                        1,
                        1,
                        self.instance_modules.len(),
                        star,
                        usize::from(self.experimental_instance_star_overlap),
                        usize::from(self.experimental_instance_star_plan.is_some()),
                    ]
                    && (!self.experimental_instance_star_overlap || star == 1)
                    && (self.experimental_instance_star_plan.is_none() || star == 0),
                "实验包模式要求显式 --native，标志不可重复，全部 --instance-module 请放在子命令同一侧"
            );
            anyhow::ensure!(
                self.native
                    && self.cpython_provider.is_none()
                    && !self.cpython_entry
                    && self.cpython_modules.is_empty()
                    && self.cpython_dynamic_modules.is_empty()
                    && self.cpython_native_components.is_none()
                    && self.bundle_data.is_none()
                    && !self.experimental_stock_module_namespaces
                    && !self.experimental_stock_thin_functions,
                "--experimental-package-globals 必须显式使用 --native，不能混用 provider"
            );
            anyhow::ensure!(
                matches!(
                    &command,
                    Command::Run { .. }
                        | Command::Build {
                            aot: false,
                            onefile: false,
                            macos_app: None,
                            resources: None,
                            native_binding: None,
                            ..
                        }
                ),
                "--experimental-package-globals 仅支持原生 JIT build/run"
            );
            anyhow::ensure!(
                ryupy_driver::Session::valid_package_selection(&self.instance_modules),
                "--experimental-package-globals 需要非空且不重复的 --instance-module 包名"
            );
        }
        Ok(command)
    }

    fn resolve_command(&mut self) -> Result<Command> {
        anyhow::ensure!(
            self.exclude_site_hook.is_none() || self.command.is_none(),
            "--exclude-site-hook 仅适用于自动应用入口"
        );
        if let Some(command) = self.command.take() {
            return Ok(command);
        }
        if !self.native && self.cpython_provider.is_none() {
            self.cpython_provider = Some(PathBuf::from("auto"));
        }
        let app = std::mem::take(&mut self.application);
        let mode = app.mode.unwrap_or(if app.standalone {
            Mode::Standalone
        } else {
            Mode::Onefile
        });
        anyhow::ensure!(
            app.app_name.is_none() || matches!(mode, Mode::App),
            "--app-name 仅可与 --mode app 同用"
        );
        let input = app.input.context("请提供Python入口文件")?;
        let macos_app = matches!(mode, Mode::App).then(|| {
            app.app_name.unwrap_or_else(|| {
                input
                    .file_stem()
                    .unwrap_or_default()
                    .to_string_lossy()
                    .into_owned()
            })
        });
        Ok(Command::Build {
            input,
            diagnostic_stages: false,
            out_dir: Some(app.out_dir.unwrap_or(std::env::current_dir()?.join("dist"))),
            aot: !matches!(mode, Mode::Jit),
            onefile: matches!(mode, Mode::Onefile),
            macos_app,
            resources: app.resources.or(app.wheel_resources),
            native_binding: None,
            search_paths: app.search_paths,
            include_modules: app.include_modules,
        })
    }
}

pub(super) fn print_advanced_help() -> Result<()> {
    Cli::command()
        .mut_args(|argument| argument.hide(false))
        .print_long_help()?;
    println!();
    Ok(())
}

#[cfg(test)]
#[path = "args_tests.rs"]
mod tests;

#[cfg(test)]
#[path = "args_run_tests.rs"]
mod run_tests;
