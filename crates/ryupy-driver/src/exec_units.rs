//! 独立预编译 exec 源单元的第一阶段：目标语法、普通 HIR/类型/MIR、结构校验。
//! 不解析运行期文本，不导入模块，不向运行时发布，不将 Ruff 诊断冒充 Python 异常。
use ryupy_base::{Diagnostic, FileId, SourceDb};
use ryupy_syntax::ast::{PySourceType, PythonVersion};

/// 来源和作用域仍分离：链接器不得将这里的暂存体当普通导入模块注册或执行。
#[derive(Debug)]
pub struct UnlinkedUnit {
    pub source: FileId,
    pub target: PythonVersion,
    /// 含真实函数、词法作用域与操作的普通 MIR；尚未分配 exec 顶层/函数所有者。
    mir: ryupy_mir::Program,
}

impl UnlinkedUnit {
    /// 只读检查，不提供移走暂存体/按普通模块自动注册的接口。
    #[cfg(feature = "native-exec-units")]
    pub(crate) fn into_link_input(self) -> ryupy_mir::Program {
        self.mir
    }
    pub fn mir(&self) -> &ryupy_mir::Program {
        &self.mir
    }
}

/// 解析错误不会阻断外层项目并且不产生任何可执行前缀；诊断仍引用独立源码。
#[derive(Debug)]
pub enum Staging {
    Unlinked(Box<UnlinkedUnit>),
    ParseRejected {
        source: FileId,
        diagnostics: Vec<Diagnostic>,
    },
}

/// 合法输入但现有编译器/目标不足。不应伪造调用时 SyntaxError，更不能回退解释器。
#[derive(Debug)]
pub enum NotStaged {
    SourceTooLarge,
    UnsupportedConstant,
    InheritedFlags(u32),
    Compiler(Vec<Diagnostic>),
    InvalidMir(Vec<String>),
}

/// 仅供实验性链接器消费。调用者必须传真实目标语法和外层编译标志，而不是默认猜测。
/// 目前不继承非零 future flags；在接线之前保守拒绝。源码必须可由 UTF-8 表示。
pub fn stage_literal_exec(
    db: &mut SourceDb,
    text: &str,
    target: PythonVersion,
    inherited_flags: u32,
) -> Result<Staging, NotStaged> {
    stage_named(db, text, target, inherited_flags, "<string>")
}
pub(super) fn stage_named(
    db: &mut SourceDb,
    text: &str,
    target: PythonVersion,
    inherited_flags: u32,
    filename: &str,
) -> Result<Staging, NotStaged> {
    stage_mode(db, text, target, inherited_flags, filename, false)
}

pub(super) fn stage_mode(
    db: &mut SourceDb,
    text: &str,
    target: PythonVersion,
    inherited_flags: u32,
    filename: &str,
    expression: bool,
) -> Result<Staging, NotStaged> {
    if inherited_flags != 0 {
        return Err(NotStaged::InheritedFlags(inherited_flags));
    }
    if text.len() > 1 << 20 {
        return Err(NotStaged::SourceTooLarge);
    }
    let source = db.add(filename, text);
    let (parsed, diagnostics) = if expression {
        let parsed = ryupy_syntax::eval_expression_module(source, text, target)
            .ok_or(NotStaged::UnsupportedConstant)?;
        (parsed, Vec::new())
    } else {
        ryupy_syntax::parse_for_version(source, text, PySourceType::Python, target)
    };
    if !diagnostics.is_empty() {
        return Ok(Staging::ParseRejected {
            source,
            diagnostics,
        });
    }
    // 借用现有动态名称/函数所有者的 HIR 和 MIR 形状。不合并两个字典，不创建 __main__。
    let info = ryupy_hir::ModuleInfo {
        instance_globals: true,
        file: filename.into(),
        ..Default::default()
    };
    let (hir, diagnostics) = ryupy_hir::lower_module(&parsed, &info, text);
    check(diagnostics)?;
    #[cfg(feature = "native-exec-units")]
    let hir = {
        let mut hir = crate::exec_owned_literals::mark(hir)?;
        if expression {
            crate::eval_expression::mark_result(&mut hir)?;
        }
        hir
    };
    let (types, diagnostics) = ryupy_ty::check_module(&hir);
    check(diagnostics)?;
    let (mir, exports, diagnostics) = ryupy_mir::build_program(&hir, &types);
    check(diagnostics)?;
    if !exports.is_empty() {
        return Err(NotStaged::InvalidMir(vec![
            "独立代码单元不允许静态模块导出表".into(),
        ]));
    }
    ryupy_mir::validate::validate(&mir).map_err(NotStaged::InvalidMir)?;
    ryupy_mir::source_provenance::require_program(&mir).map_err(NotStaged::InvalidMir)?;
    Ok(Staging::Unlinked(Box::new(UnlinkedUnit {
        source,
        target,
        mir,
    })))
}

fn check(diagnostics: Vec<Diagnostic>) -> Result<(), NotStaged> {
    if diagnostics.is_empty() {
        Ok(())
    } else {
        Err(NotStaged::Compiler(diagnostics))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ordinary_compiler_lowers_arithmetic_function_and_dynamic_names() {
        let mut db = SourceDb::default();
        let text = "out = scale + 1\ndef calculate(n):\n    return n * scale + magic\n";
        let Staging::Unlinked(unit) =
            stage_literal_exec(&mut db, text, PythonVersion::PY312, 0).unwrap()
        else {
            panic!("合法源码不能按解析错误处理")
        };
        use ryupy_mir::{Callee, Constant, Function, Operand, RuntimeFn, Rvalue, Statement};
        fn calls(f: &Function, operation: RuntimeFn, expected: &str) -> bool {
            f.body.blocks.iter().flat_map(|(_,block)| &block.stmts).any(|stmt| {
                let (Statement::Assign {value,..}| Statement::Eval(value)) = stmt else {return false;};
                matches!(value, Rvalue::Call{callee:Callee::Runtime(op),args}
                    if *op==operation && matches!(&args[..], [Operand::Local(owner), Operand::Const(Constant::Str(key)),..]
                        if Some(*owner)==f.module_state && key==expected))
            })
        }
        let mir = unit.mir();
        let top = &mir.functions[mir.entry];
        let (_, f) = mir
            .functions
            .iter()
            .find(|(_, f)| f.name == "calculate")
            .unwrap();
        assert!(calls(top, RuntimeFn::InstanceLoadName, "scale"));
        assert!(calls(top, RuntimeFn::InstanceStoreName, "out"));
        assert!(calls(f, RuntimeFn::InstanceLoadName, "scale"));
        assert!(calls(f, RuntimeFn::InstanceLoadName, "magic"));
        assert!(!calls(f, RuntimeFn::InstanceLoadName, "n")); // n 是词法参数，不是字典读取。
        assert_eq!(db.get(unit.source).text, text);
        assert_eq!(unit.mir.source_name, "<string>");
    }

    #[test]
    fn recovered_prefix_is_never_lowered_and_each_parse_has_its_own_origin() {
        let mut db = SourceDb::default();
        let mut origins = vec![];
        for text in ["before = 1\nbad =", "def ("] {
            let Staging::ParseRejected {
                source,
                diagnostics,
            } = stage_literal_exec(&mut db, text, PythonVersion::PY312, 0).unwrap()
            else {
                panic!("错误的程序不得产生部分正文")
            };
            assert!(!diagnostics.is_empty());
            assert!(diagnostics.iter().all(|d| d.primary.span.file == source));
            origins.push(source);
        }
        assert_ne!(origins[0], origins[1]);
    }

    #[test]
    fn inherited_flags_and_legal_unsupported_features_are_not_syntax_errors() {
        let mut db = SourceDb::default();
        assert!(matches!(
            stage_literal_exec(&mut db, "x=1", PythonVersion::PY312, 1),
            Err(NotStaged::InheritedFlags(1))
        ));
        assert!(matches!(
            stage_literal_exec(
                &mut db,
                "match value:\n    case 1: pass\n",
                PythonVersion::PY312,
                0
            ),
            Err(NotStaged::Compiler(_))
        ));
        // 同一源码在 3.9 语法下确实被前端拒绝；不是一份未标版本的错误记录。
        assert!(matches!(
            stage_literal_exec(
                &mut db,
                "match value:\n    case 1: pass\n",
                PythonVersion::PY39,
                0
            ),
            Ok(Staging::ParseRejected { .. })
        ));
    }
}
