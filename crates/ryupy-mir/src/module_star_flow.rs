//! 仅认证控制流叶子：在实际导出值写入（或真实绑定位写入）后追加发布收据。
//! 初始化重置和未绑定哨兵不代表 Python 键首次写入。
use crate::mir::*;
use rustc_hash::FxHashMap;

fn call(op: RuntimeFn, names: &[&str]) -> Statement {
    Statement::Eval(Rvalue::Call {
        callee: Callee::Runtime(op),
        args: names
            .iter()
            .map(|n| Operand::Const(Constant::Str((*n).to_owned())))
            .collect(),
    })
}

pub(crate) fn instrument(
    program: &mut Program,
    owner: &str,
    exports: &[ModuleExport],
    hidden: bool,
    annotation: bool,
) -> Option<()> {
    // 不能破坏已有来源表对合成 name 与帧前言的实际顺序校验。
    let open_at = crate::source_provenance::legacy_name_publication(program, exports)?;

    let mut values = FxHashMap::default();
    let mut flags = FxHashMap::default();
    for e in exports.iter().filter(|e| !e.name.starts_with('_')) {
        match e.guard {
            ExportGuard::BoundFlag(flag) => {
                flags.insert(flag, e.name.as_str());
            }
            ExportGuard::ValueSentinel | ExportGuard::None => {
                values.insert(e.value, e.name.as_str());
            }
        }
    }
    for (_, function) in program.functions.iter_mut() {
        for (_, block) in function.body.blocks.iter_mut() {
            let mut new = Vec::new();
            for statement in std::mem::take(&mut block.stmts) {
                let key = match &statement {
                    Statement::SetGlobal {
                        dest,
                        value: Operand::Const(Constant::Bool(true)),
                    } if flags.contains_key(dest) => flags.get(dest),
                    Statement::SetGlobal {
                        value: Operand::Const(Constant::Null),
                        ..
                    } => None,
                    Statement::SetGlobal { dest, .. } => values.get(dest),
                    _ => None,
                };
                new.push(statement);
                if let Some(key) = key {
                    new.push(call(RuntimeFn::RecordFlowStar, &[owner, key]));
                }
            }
            block.stmts = new;
        }
    }
    let body = &mut program.functions[program.entry].body;
    body.blocks[body.entry].stmts.insert(
        open_at,
        call(
            if annotation {
                RuntimeFn::OpenAnnotationFlowStar
            } else if hidden {
                RuntimeFn::OpenHiddenFlowStar
            } else {
                RuntimeFn::OpenFlowStar
            },
            &[owner],
        ),
    );
    Some(())
}
