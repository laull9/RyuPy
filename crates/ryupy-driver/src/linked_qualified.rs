//! 只在已选类定义的真实父表达式位置冻结模块与对象；MIR核销确保不是字符串推测。
use crate::modules::SourceModule;
use std::collections::BTreeMap;
pub(crate) fn mark(
    source: &SourceModule,
    hir: &mut ryupy_hir::Module,
    family: &BTreeMap<String, String>,
) -> anyhow::Result<()> {
    let body = &hir.functions[hir.main].body;
    for (span, alias, module, member) in
        ryupy_hir::linked_qualified_base_sites(&source.package, &source.parsed.module.body, family)
    {
        let mut found=hir.classes.iter().filter(|(_,c)|c.lexical.is_none()).flat_map(|(_,c)|{
            c.ordinary_mi_bases.clone().unwrap_or_else(||match c.base {
                Some(ryupy_hir::ClassBase::Runtime(e)|ryupy_hir::ClassBase::Expr(e))=>vec![e],_=>vec![]
            })
        }).filter(|&id| {
            let expr=&body.exprs[id];
            expr.range==span &&
            matches!(&expr.kind,ryupy_hir::ExprKind::Attribute{base,name} if name.as_str()==member &&
                matches!(&body.exprs[*base].kind,ryupy_hir::ExprKind::ModuleVar(var) if hir.vars[*var].name.as_str()==alias))
        });
        anyhow::ensure!(
            found.next().is_some() && found.next().is_none(),
            "缺少准确父表达式及其模块绑定"
        );
        anyhow::ensure!(
            hir.linked_class_sites
                .qualified_bases
                .insert(span, (module, member))
                .is_none(),
            "重复的模块父表达式"
        );
    }
    Ok(())
}

pub(crate) fn finish(hir: &ryupy_hir::Module, program: &ryupy_mir::Program) -> anyhow::Result<()> {
    use ryupy_mir::{Callee, Constant, Operand, RuntimeFn, Rvalue, Statement};
    let mut expected: Vec<_> = hir
        .linked_class_sites
        .qualified_bases
        .values()
        .cloned()
        .collect();
    let mut found = vec![];
    for (id, f) in program.functions.iter() {
        for (_, b) in f.body.blocks.iter() {
            for st in &b.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::CaptureLinkedQualifiedBase),
                            args,
                        },
                    ..
                } = st
                {
                    let [
                        _,
                        Operand::Const(Constant::Str(module)),
                        Operand::Const(Constant::Str(member)),
                    ] = args.as_slice()
                    else {
                        anyhow::bail!("模块父表达式缺少真实来源");
                    };
                    anyhow::ensure!(id == program.entry, "模块父表达式不在真实定义执行入口");
                    found.push((module.clone(), member.clone()));
                }
            }
        }
    }
    expected.sort_unstable();
    found.sort_unstable();
    anyhow::ensure!(expected == found, "未核销全部模块父表达式");
    Ok(())
}
