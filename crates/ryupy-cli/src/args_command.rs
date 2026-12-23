//! 旧 CLI 子命令的稳定参数与发射类型。
use clap::{Subcommand, ValueEnum};
use ryupy_driver::Stage;
use std::path::PathBuf;

#[derive(Subcommand)]
pub(crate) enum Command {
    /// 静态探测来源闭包并输出 JSON；解析源码与环境，不执行应用代码
    Probe {
        input: PathBuf,
        /// 报告及已授权 catalog 部署目录；默认入口旁 __pycache__/<入口>/probe
        #[arg(short, long)]
        out_dir: Option<PathBuf>,
        #[arg(short = 'I', long = "search-path")]
        search_paths: Vec<PathBuf>,
        /// 按现有默认 AOT 策略探测，不启动 ILC
        #[arg(long)]
        aot: bool,
    },
    /// 编译为 .dll，或通过 --aot / --onefile 发布原生应用
    #[command(group(clap::ArgGroup::new("native_publication").args(["aot", "onefile"]).multiple(true)))]
    Build {
        input: PathBuf,
        /// 诊断：逐阶段写 stderr（编译至产物写出，不含 AOT publish；默认关闭）
        #[arg(long, conflicts_with = "native_binding")]
        diagnostic_stages: bool,
        /// 输出根；AOT使用<入口>.build/.dist，单文件发布到<入口>.onefile，JIT默认__pycache__/
        #[arg(short, long)]
        out_dir: Option<PathBuf>,
        #[arg(long)]
        aot: bool,
        /// 将完整 NativeAOT 依赖封装为唯一可执行文件（隐含 --aot）
        #[arg(long)]
        onefile: bool,
        /// 新入口的 macOS 应用显示名；旧子命令不改变原交付形态。
        #[arg(skip)]
        macos_app: Option<String>,
        /// 显式资源清单（AOT / onefile；目标相对路径首切限 ASCII）
        #[arg(long, requires = "native_publication")]
        resources: Option<PathBuf>,
        /// 显式可信纯 wheel 锁 SHA256、资源根及可选入口元数据（仅 Linux glibc x64 / macOS arm64）。
        #[arg(long, requires = "native_publication", conflicts_with_all = ["resources","native_binding","search_paths","include_modules"])]
        wheel_resources: Option<PathBuf>,
        /// 显式固定签名 C ABI 声明；AOT 可同时发布显式资源
        #[arg(long)]
        native_binding: Option<PathBuf>,
        /// 额外的模块搜索根（可重复；入口文件所在目录始终最优先）
        #[arg(short = 'I', long = "search-path")]
        search_paths: Vec<PathBuf>,
        /// 显式包含ASCII点分源码模块（可重复；仍按import惰性初始化，不复制资源）
        #[arg(long = "include-module")]
        include_modules: Vec<String>,
    },
    /// 编译并立即用 dotnet 运行
    Run {
        input: PathBuf,
        /// 诊断：逐阶段写 stderr（仅编译，不含 dotnet 运行；默认关闭）
        #[arg(long)]
        diagnostic_stages: bool,
        /// 额外的模块搜索根（可重复；入口文件所在目录始终最优先）
        #[arg(short = 'I', long = "search-path")]
        search_paths: Vec<PathBuf>,
        /// 显式包含ASCII点分源码模块（可重复；仍按import惰性初始化，不复制资源）
        #[arg(long = "include-module")]
        include_modules: Vec<String>,
    },
    /// 打印某一阶段的中间表示
    Dump {
        input: PathBuf,
        #[arg(long, value_enum, default_value_t = EmitArg::Hir)]
        emit: EmitArg,
    },
}

#[derive(Clone, Copy, ValueEnum)]
pub(crate) enum EmitArg {
    Ast,
    Hir,
    Types,
    Mir,
    Cil,
}

impl From<EmitArg> for Stage {
    fn from(e: EmitArg) -> Self {
        match e {
            EmitArg::Ast => Stage::Ast,
            EmitArg::Hir => Stage::Hir,
            EmitArg::Types => Stage::Types,
            EmitArg::Mir => Stage::Mir,
            EmitArg::Cil => Stage::Cil,
        }
    }
}
