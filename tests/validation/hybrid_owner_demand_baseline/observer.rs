//! Isolated diagnostic observer; executes real default driver compile, not source execution.
use ryupy_driver::{BuildOptions, Session, TraceEntry};
use std::path::PathBuf;

fn main() {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    assert_eq!(args.len(), 5);
    let mut session = Session {
        trace_entry: TraceEntry::StandaloneMain,
        experimental_native_star_receiver: args[4] == "on",
        ..Session::default()
    };
    let opts = BuildOptions {
        input: PathBuf::from(&args[0]),
        out_dir: PathBuf::from(&args[1]),
        aot: args[3] == "aot",
        search_paths: Vec::new(),
    };
    let result = ryupy_driver::build(&mut session, &opts);
    std::fs::write(
        PathBuf::from(&args[2]),
        session.module_environment_report_json().unwrap(),
    )
    .unwrap();
    eprint!("{}", session.render_diagnostics(false));
    if let Err(error) = result {
        eprintln!("{error:#}");
        std::process::exit(1);
    }
}
