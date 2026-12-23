//! Python 语法前端：对 `ruff_python_parser` 的薄封装。
//!
//! 设计约束：
//! - 整个工作区里**只有本 crate 直接依赖 ruff 解析器**。下游通过 [`ast`] 重导出访问 AST，
//!   这样升级 ruff 版本时影响面可控（见 ADR-0001）。
//! - 解析总是「容错」的：即使有语法错误也返回 AST + 诊断，由 driver 决定是否继续。

use ryupy_base::{Diagnostic, FileId, Span};

/// 下游使用的 AST 类型，统一从这里拿。
pub use ruff_python_ast as ast;
mod string_codepoints;
pub use string_codepoints::{fstring_codepoints, string_codepoints};

/// 一个解析完成的模块。
#[derive(Debug)]
pub struct ParsedModule {
    pub file: FileId,
    pub module: ast::ModModule,
}

/// 解析一个 Python 源文件。
///
/// 返回值总是包含 AST；`diagnostics` 非空时 AST 中可能含有错误恢复节点。
pub fn parse(file: FileId, source: &str) -> (ParsedModule, Vec<Diagnostic>) {
    let parsed = ruff_python_parser::parse_unchecked_source(source, ast::PySourceType::Python);
    finish(file, parsed)
}

/// 按实际目标版本解析源码或接口声明；保留容错AST与版本诊断供调用方审计覆盖范围。
/// `.pyi`的声明消费者与普通编译器共用此入口，解析器选项只在语法层构造。
pub fn parse_for_version(
    file: FileId,
    source: &str,
    source_type: ast::PySourceType,
    version: ast::PythonVersion,
) -> (ParsedModule, Vec<Diagnostic>) {
    let options = ruff_python_parser::ParseOptions::from(source_type).with_target_version(version);
    if let Some(parsed) = ruff_python_parser::parse_unchecked(source, options).try_into_module() {
        return finish(file, parsed);
    }
    // 所有PySourceType都是模块模式；仍以Diagnostic处理解析器合同异常，避免panic。
    let (module, mut diagnostics) = parse(file, source);
    diagnostics.push(
        Diagnostic::error(Span::new(file, Default::default()), "解析器未返回模块AST")
            .with_code("E0001")
            .with_deferred_failure(ryupy_base::diagnostic::DeferredFailure::ParseRejected),
    );
    (module, diagnostics)
}

fn finish(
    file: FileId,
    parsed: ruff_python_parser::Parsed<ast::ModModule>,
) -> (ParsedModule, Vec<Diagnostic>) {
    let mut diagnostics: Vec<Diagnostic> = parsed
        .errors()
        .iter()
        .map(|e| {
            Diagnostic::error(Span::new(file, e.location), e.error.to_string())
                .with_code("E0001")
                .with_deferred_failure(ryupy_base::diagnostic::DeferredFailure::ParseRejected)
                .with_primary_label("语法错误")
        })
        .collect();
    diagnostics.extend(parsed.unsupported_syntax_errors().iter().map(|e| {
        Diagnostic::error(Span::new(file, e.range), e.to_string())
            .with_code("E0002")
            .with_deferred_failure(ryupy_base::diagnostic::DeferredFailure::ParseRejected)
            .with_primary_label("目标 Python 版本不支持该语法")
    }));

    let module = parsed.into_syntax();
    (ParsedModule { file, module }, diagnostics)
}

#[cfg(test)]
mod tests {
    use super::*;
    use ryupy_base::SourceDb;

    #[test]
    fn parses_simple_function() {
        let mut db = SourceDb::default();
        let src = "def add(a: int, b: int) -> int:\n    return a + b\n";
        let file = db.add("t.py", src);
        let (parsed, diags) = parse(file, src);
        assert!(diags.is_empty());
        assert_eq!(parsed.module.body.len(), 1);
    }

    #[test]
    fn reports_syntax_error() {
        let mut db = SourceDb::default();
        let src = "def f(:\n    pass\n";
        let file = db.add("t.py", src);
        let (_, diags) = parse(file, src);
        assert!(!diags.is_empty());
    }

    #[test]
    fn interface_and_source_use_the_requested_grammar_version() {
        let source = "type Items[T] = list[T]\ndef identity[T](x: T, /) -> T: ...\n";
        for kind in [ast::PySourceType::Python, ast::PySourceType::Stub] {
            let mut db = SourceDb::default();
            let file = db.add("generic_interface.pyi", source);
            let (module, diagnostics) =
                parse_for_version(file, source, kind, ast::PythonVersion::PY312);
            assert!(diagnostics.is_empty(), "{diagnostics:?}");
            assert_eq!(module.module.body.len(), 2);
            let (_, diagnostics) = parse_for_version(file, source, kind, ast::PythonVersion::PY311);
            assert!(diagnostics.iter().any(|d| d.code == Some("E0002")));
        }
    }

    #[test]
    fn invalid_interface_still_returns_ast_and_diagnostics() {
        let source = "def broken(: ...\n";
        let mut db = SourceDb::default();
        let file = db.add("broken.pyi", source);
        let (_, diagnostics) = parse_for_version(
            file,
            source,
            ast::PySourceType::Stub,
            ast::PythonVersion::PY313,
        );
        assert!(diagnostics.iter().any(|d| d.code == Some("E0001")));
    }
}

/// 真正的表达式语法解析。只将 AST 放入已有模块作用域分析，不拼接源文本或制造 Python 赋值键。
pub fn eval_expression_module(
    file: FileId,
    text: &str,
    version: ast::PythonVersion,
) -> Option<ParsedModule> {
    if text.contains(['\n', '\r', '\0']) || text.trim_start() != text {
        return None;
    }
    let options = ruff_python_parser::ParseOptions::from(ruff_python_parser::Mode::Expression)
        .with_target_version(version);
    let parsed = ruff_python_parser::parse_unchecked(text, options);
    if !parsed.errors().is_empty() || !parsed.unsupported_syntax_errors().is_empty() {
        return None;
    }
    let ast::Mod::Expression(e) = parsed.into_syntax() else {
        return None;
    };
    if !certified_expression(&e.body) || matches!(&*e.body, ast::Expr::StringLiteral(_)) {
        return None;
    }
    // 直接字符串会在普通模块分析被当成 docstring；留作独立后续，不伪造其运行语义。
    let stmt = ast::Stmt::Expr(ast::StmtExpr {
        range: e.range,
        node_index: Default::default(),
        value: e.body,
    });
    Some(ParsedModule {
        file,
        module: ast::ModModule {
            node_index: Default::default(),
            range: e.range,
            body: std::iter::once(stmt).collect(),
        },
    })
}

/// 当前结果通道只支持一个急切的普通表达式。不授权闭包、隐式子作用域或目标写入。
pub fn certified_expression(expr: &ast::Expr) -> bool {
    use ast::visitor::{Visitor, walk_expr};
    struct Check(bool);
    impl<'a> Visitor<'a> for Check {
        fn visit_expr(&mut self, e: &'a ast::Expr) {
            if matches!(
                e,
                ast::Expr::Named(_)
                    | ast::Expr::Lambda(_)
                    | ast::Expr::ListComp(_)
                    | ast::Expr::SetComp(_)
                    | ast::Expr::DictComp(_)
                    | ast::Expr::Generator(_)
                    | ast::Expr::Await(_)
                    | ast::Expr::Yield(_)
                    | ast::Expr::YieldFrom(_)
            ) {
                self.0 = false;
            }
            walk_expr(self, e);
        }
    }
    let mut check = Check(true);
    check.visit_expr(expr);
    check.0
}
