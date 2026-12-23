//! 仅读编译器实际来源证明的独立实验入口，不运行应用代码，不改变 run/build 的授权。
#[cfg(all(feature = "native-ordinary-star", target_os = "linux"))]
fn main() -> anyhow::Result<()> {
    let v: Vec<_> = std::env::args().skip(1).collect();
    anyhow::ensure!(v.len() == 2, "需要 ENTRY ROOT");
    let report = ryupy_driver::origin_graph::inspect(std::path::Path::new(&v[0]), &v[1])?;
    println!("{}", serde_json::to_string(&report)?);
    Ok(())
}
#[cfg(not(all(feature = "native-ordinary-star", target_os = "linux")))]
fn main() {
    eprintln!("此实验需要原生 Linux 功能");
    std::process::exit(2);
}
