//! 独立代码单元的 AOT 清单：不产生虚假的源文件，不放宽真实模块数和委托证明。
use super::{check_method, method};
use anyhow::{Result, ensure};
use ryupy_codegen_cil::EmissionReport;
use serde_json::{Value, json};
pub(super) fn validate(report: &EmissionReport) -> Result<()> {
    let refs: Vec<_> = report
        .delegate_references
        .iter()
        .filter(|r| r.role == "compiled_exec_init")
        .collect();
    ensure!(
        refs.len() == report.exec_units.len(),
        "独立正文与实际委托数不符"
    );
    for (n, u) in report.exec_units.iter().enumerate() {
        ensure!(u.slot as usize == n, "代码单元编号不连续");
        check_method(&u.init)?;
        ensure!(
            !report.exec_units[..n]
                .iter()
                .any(|old| old.function_id == u.function_id || old.init == u.init),
            "独立代码单元不得共用函数定义"
        );
        ensure!(
            report
                .function_definitions
                .iter()
                .filter(|f| f.function_id == u.function_id
                    && f.core_slot == u.init_slot
                    && f.core == u.init)
                .count()
                == 1,
            "代码单元缺少真实函数定义"
        );
        ensure!(
            refs.iter()
                .filter(|r| r.module_id.is_none()
                    && r.class_id.is_none()
                    && r.function_id == Some(u.function_id)
                    && r.target.as_ref() == Some(&u.init)
                    && r.target_slot == Some(u.init_slot))
                .count()
                == 1,
            "代码单元缺少唯一指向其真实方法的委托"
        );
        ensure!(
            !report.modules.iter().any(|m| m.init == u.init),
            "代码单元不得重复登记为源码模块"
        );
    }
    Ok(())
}
pub(super) fn extend(mut value: Value, report: &EmissionReport) -> Value {
    if !report.exec_units.is_empty() {
        #[cfg(feature = "native-compile-units")]
        let filenames: Vec<_> = report
            .exec_units
            .iter()
            .map(|u| json!({"id":u.slot,"filename":u.filename}))
            .collect();
        value["compiled_exec_units"] = json!({"schema":1,"target_python":"3.12.13","inherited_flags":0,
            "units":report.exec_units.iter().map(|u|json!({"id":u.slot,"source_sha256":hex(&u.source_sha256),
                "init":method(&u.init),"init_slot":u.init_slot,"function_id":u.function_id})).collect::<Vec<_>>()});
        #[cfg(feature = "native-compile-units")]
        {
            value["compiled_exec_units"]["source_filenames"] = json!(filenames);
            let expressions: Vec<_> = report
                .exec_units
                .iter()
                .filter(|u| u.expression)
                .map(|u| u.slot)
                .collect();
            if !expressions.is_empty() {
                value["compiled_exec_units"]["expression_slots"] = json!(expressions);
            }
        }
    }
    value
}

fn hex(bytes: &[u8; 32]) -> String {
    use std::fmt::Write as _;
    let mut text = String::with_capacity(64);
    for byte in bytes {
        write!(text, "{byte:02x}").expect("写入 String 不会失败");
    }
    text
}
