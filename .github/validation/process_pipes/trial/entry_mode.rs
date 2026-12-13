//! 系统入口只在源码准入、显式目标和独立宿主构建都满足时才可切换。
//! 普通源码、手工 MIR、转储与固定绑定都不从 Cargo 功能自动取得这项能力。
use crate::system_refs::SystemRefs;
use dotnetdll::prelude::*;

pub(crate) enum EmissionMode {
    Plain,
    Report,
    #[cfg(feature = "process-pipes-cp31213-v1")]
    ProcessPipesV1(CheckedPipes),
}

impl EmissionMode {
    /// 复用固定签名与原始 EH 布局，保持其余引用序号不变。返回本次是否需要发射报告。
    pub(crate) fn prepare(self, res: &mut Resolution<'static>, system: &SystemRefs) -> bool {
        #[cfg(not(feature = "process-pipes-cp31213-v1"))]
        let _ = (res, system);
        match self {
            Self::Plain => false,
            Self::Report => true,
            #[cfg(feature = "process-pipes-cp31213-v1")]
            Self::ProcessPipesV1(CheckedPipes(())) => {
                res[system.initialize].name = "InitializeProcessPipesV1".into();
                res[system.initialize_compiled_base].name =
                    "InitializeCompiledBaseProcessPipesV1".into();
                res[system.exit_flush].name = "FinishProcessPipesV1".into();
                true
            }
        }
    }
}

#[cfg(feature = "process-pipes-cp31213-v1")]
pub(crate) struct CheckedPipes(());

#[cfg(feature = "process-pipes-cp31213-v1")]
fn check(target_rid: &str, provider: bool, trace: bool) -> Result<CheckedPipes, crate::CodegenError> {
    if target_rid != "linux-x64" || provider || trace {
        return Err(crate::CodegenError::Unsupported(
            "进程管道 V1 仅限 Linux x64 的无 provider、无 trace 独立原生产物".into(),
        ));
    }
    Ok(CheckedPipes(()))
}

/// 只为能承担启动端点所有权的独立宿主发射。PE 自身不能签发或猜测该能力。
#[cfg(feature = "process-pipes-cp31213-v1")]
pub fn emit_process_pipes_cp31213_v1(
    program: &ryupy_mir::LinkedProgram,
    opts: &crate::EmitOptions,
    target_rid: &str,
) -> Result<crate::EmissionArtifact, crate::CodegenError> {
    // provider.start 与 trace.enter 都在原 Initialize 之后，不能推迟到运行时才判断。
    let grant = check(
        target_rid,
        program.external_provider.is_some(),
        program.trace_product.is_some(),
    )?;
    crate::source_provenance::require(program)?;
    crate::emit_with_report(program, opts, EmissionMode::ProcessPipesV1(grant))
}

#[cfg(all(test, feature = "process-pipes-cp31213-v1"))]
mod tests {
    use super::*;

    #[test]
    fn no_inferred_target_and_no_mixed_protocol() {
        for rid in ["", "linux-arm64", "linux-musl-x64", "win-x64", "osx-x64"] {
            assert!(check(rid, false, false).is_err());
        }
        for flags in [(true, false), (false, true), (true, true)] {
            assert!(check("linux-x64", flags.0, flags.1).is_err());
        }
    }

    #[test]
    fn only_named_entry_and_exit_calls_change_in_serialized_main() {
        // 手工 MIR 只检查机械 PE 合同，不视为源码准入或真实应用运行证据。
        let opts = crate::EmitOptions {
            assembly_name: "PipeShape".into(),
            entry_source_path: None,
        };
        for inspect in [false, true] {
            let mut p = crate::exact_i64_tests::program();
            p.native_modules.inspect = inspect;
            let mut bodies = Vec::new();
            for opted in [false, true] {
                let mode = if opted {
                    EmissionMode::ProcessPipesV1(check("linux-x64", false, false).unwrap())
                } else {
                    EmissionMode::Report
                };
                let (res, _, _) = crate::assembly::build_resolution_with_report(&p, &opts, mode);
                let bytes = res
                    .write(WriteOptions {
                        is_32_bit: true,
                        is_executable: false,
                    })
                    .unwrap();
                let pe = Resolution::parse(&bytes, ReadOptions::default()).unwrap();
                let method = pe
                    .type_definitions
                    .iter()
                    .flat_map(|ty| &ty.methods)
                    .find(|method| method.name == "Main")
                    .unwrap();
                let body = method.body.as_ref().unwrap();
                for (i, expected) in [
                    (4, if inspect { "Initialize" } else { "InitializeCompiledBase" }),
                    (21, if opted { "FinishProcessPipesV1" } else { "FinishExit" }),
                ] {
                    let Instruction::Call {
                        param0: MethodSource::User(UserMethod::Reference(id)),
                        ..
                    } = body.instructions[i]
                    else {
                        panic!("入口 ABI 必须为直接静态调用");
                    };
                    let name = if i == 4 && opted {
                        format!("{expected}ProcessPipesV1")
                    } else {
                        expected.to_owned()
                    };
                    assert_eq!(pe[id].name.as_ref(), name.as_str());
                }
                bodies.push((
                    body.instructions.clone(),
                    format!("{:?}", body.data_sections),
                    format!("{:?}", body.header),
                ));
            }
            assert_eq!(bodies[0], bodies[1]);
        }
    }
}
