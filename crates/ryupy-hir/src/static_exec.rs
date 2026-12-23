//! 显式命名空间的字面量 exec：Ruff 只在构建时解析，逐条产生普通 CIL 调用，不传操作码表。
use crate::expr::ExprLowerCtx;
use crate::{Builtin, CallArg, Expr, ExprId, ExprKind, Literal, Name};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ast;

impl ExprLowerCtx<'_> {
    pub(crate) fn static_exec(&mut self, call: &ast::ExprCall) -> Option<ExprKind> {
        #[cfg(feature = "native-compile-units")]
        if self.imported_builtin_kind(&call.func).is_some() {
            return None;
        }
        let ast::Expr::Name(target) = &*call.func else {
            return None;
        };
        let key = Name::from("exec");
        if target.id.as_str() != "exec"
            || crate::generator_scan::call_suspends(call)
            || self.class_names.is_some()
            || self.global_scope.instance_globals
            || self.global_scope.foreign_class_construction
            || self.func_scope.locals.contains_key(&key)
            || self.func_scope.free.contains_key(&key)
            || self.global_scope.names.contains_key(&key)
            || !call.arguments.keywords.is_empty()
        {
            return None;
        }
        let [ast::Expr::StringLiteral(literal), tail @ ..] = &*call.arguments.args else {
            return None;
        };
        if !(1..=2).contains(&tail.len()) || tail.iter().any(|e| matches!(e, ast::Expr::Starred(_)))
        {
            return None;
        }
        let source = literal.value.to_str();
        if source.len() > 16384 || !source.is_ascii() || source.contains(['\r', '\0']) {
            return None;
        }
        let (parsed, errors) = ryupy_syntax::parse(self.file, source);
        if !errors.is_empty() || parsed.module.body.len() > 64 {
            return None;
        }
        // 先完整核验，再登记节点；被拒的语法不得留下已编译的前缀或提前写入。
        let mut steps = Vec::new();
        for stmt in &parsed.module.body {
            if matches!(stmt, ast::Stmt::Pass(_)) {
                continue;
            }
            let ast::Stmt::Assign(assign) = stmt else {
                return None;
            };
            let [ast::Expr::Name(dst)] = &*assign.targets else {
                return None;
            };
            if dst.id.as_str() == "__debug__" {
                return None;
            }
            let (op, operand) = match &*assign.value {
                ast::Expr::Name(src) if src.id.as_str() != "__debug__" => {
                    ("@exec-copy", Literal::Str(src.id.as_str().into()))
                }
                ast::Expr::NumberLiteral(n) => {
                    let ast::Number::Int(i) = &n.value else {
                        return None;
                    };
                    // 小整数在两个运行时均为同一对象；其它常量的跨语句共享暂缓。
                    let value = i.as_i64().filter(|v| (0..=256).contains(v))?;
                    ("@exec-store", Literal::Int(value.into()))
                }
                ast::Expr::BooleanLiteral(b) => ("@exec-store", Literal::Bool(b.value)),
                ast::Expr::NoneLiteral(_) => ("@exec-store", Literal::None),
                _ => return None,
            };
            let offset = stmt.start().to_usize();
            let line = 1 + source
                .as_bytes()
                .get(..offset)?
                .iter()
                .filter(|&&c| c == b'\n')
                .count();
            steps.push((op, dst.id.as_str(), operand, line));
        }
        let at = call.range();
        // 真正的定义模块槽先取值，再求实参。外部模块写 owner.exec 也必须可见。
        let current = self.body.exprs.alloc(Expr {
            kind: self.module_vars.get(&key).map_or_else(
                || ExprKind::UnresolvedGlobal(key.clone()),
                |&slot| ExprKind::ModuleVar(slot),
            ),
            range: call.func.range(),
        });
        let source = self.static_exec_literal(Literal::Str(source.into()), at);
        let mut args = vec![current, source];
        for expr in tail {
            args.push(self.lower_expr(expr));
        }
        let mut state = self.static_exec_call("@exec-begin", args, at);
        for (op, dst, operand, line) in steps {
            let key = self.static_exec_literal(Literal::Str(dst.into()), at);
            let value = self.static_exec_literal(operand, at);
            let line = self.static_exec_literal(Literal::Int(line as i128), at);
            state = self.static_exec_call(op, vec![state, key, value, line], at);
        }
        let result = self.static_exec_call("@exec-end", vec![state], at);
        Some(self.body.exprs[result].kind.clone())
    }

    pub(crate) fn lower_scoped_name(&mut self, expr: &ast::ExprName) -> Option<ExprKind> {
        #[cfg(feature = "native-exec-units")]
        if (expr.id.as_str() == "exec"
            || (cfg!(feature = "native-compile-units")
                && matches!(expr.id.as_str(), "compile" | "eval")))
            && let Some(kind) = self.exec_callable_value(expr, &Name::from(expr.id.as_str()))
        {
            return Some(kind);
        }
        self.lower_lexical_name(expr)
    }
    // 仅真实的普通模块裸名读取签发身份标记，局部/闭包/类体继续原词法路径。
    // 保留真实模块槽，运行时逐次解析，不能把读取直接折叠成固定的内建对象。
    #[cfg(feature = "native-exec-units")]
    pub(crate) fn exec_callable_value(
        &mut self,
        expr: &ast::ExprName,
        name: &Name,
    ) -> Option<ExprKind> {
        if !(name.as_str() == "exec"
            || (cfg!(feature = "native-compile-units")
                && matches!(name.as_str(), "compile" | "eval")))
            || expr.ctx != ast::ExprContext::Load
            || !self.global_scope.exec_values_enabled
            || self.class_names.is_some()
            || self.func_scope.locals.contains_key(name)
            || self.func_scope.free.contains_key(name)
            || self.global_scope.names.contains_key(name)
        {
            return None;
        }
        #[cfg(feature = "native-forward")]
        if self.global_scope.forward_sites.as_ref().is_some_and(|s| {
            s.exec == expr.start().to_usize() || s.compile == expr.start().to_usize()
        }) {
            return None;
        }
        let got = self.module_vars.get(name).map_or_else(
            || ExprKind::UnresolvedGlobal(name.clone()),
            |slot| ExprKind::ModuleVar(*slot),
        );
        let target = self.body.exprs.alloc(Expr {
            kind: got,
            range: expr.range,
        });
        let op = match name.as_str() {
            "compile" => "@compile-callable-value",
            "eval" => "@eval-callable-value",
            _ => "@exec-callable-value",
        };
        let site = self.static_exec_call(op, vec![target], expr.range);
        Some(self.body.exprs[site].kind.clone())
    }

    #[cfg(feature = "native-exec-units")]
    pub(crate) fn exec_unit_site(&mut self, call: &ast::ExprCall) -> Option<ExprKind> {
        if !self.global_scope.exec_units_enabled {
            return None;
        }
        if let ast::Expr::Name(callee) = &*call.func
            && self.global_scope.module_top_sites.contains(&call.range())
            && let [ast::Expr::StringLiteral(lit)] = &*call.arguments.args
        {
            let at = call.range();
            let target = if callee.id.as_str() == "exec" {
                let current = self.lower_name(callee);
                self.body.exprs.alloc(Expr {
                    kind: current,
                    range: callee.range,
                })
            } else {
                #[cfg(feature = "native-compile-units")]
                {
                    self.persistent_alias_read(&call.func, "exec")?
                }
                #[cfg(not(feature = "native-compile-units"))]
                {
                    return None;
                }
            };
            let raw = self.static_exec_literal(Literal::Str(lit.value.to_str().into()), at);
            let site = self.static_exec_call("@exec-module-unit", vec![raw, target, raw], at);
            return Some(self.body.exprs[site].kind.clone());
        }
        let [ast::Expr::StringLiteral(lit), rest @ ..] = &*call.arguments.args else {
            return None;
        };
        #[cfg(feature = "native-compile-units")]
        let persistent = self.persistent_alias_kind(&call.func) == Some("exec");
        #[cfg(not(feature = "native-compile-units"))]
        let persistent = false;
        if !(1..=2).contains(&rest.len())
            || !call.arguments.keywords.is_empty()
            || self.class_names.is_some()
            || (self.global_scope.instance_globals && !persistent)
            || self.global_scope.foreign_class_construction
            || self.global_scope.postponed_annotations
            || crate::generator_scan::call_suspends(call)
            || rest.iter().any(|v| matches!(v, ast::Expr::Starred(_)))
        {
            return None;
        }
        let source = lit.value.to_str();
        if !source.is_ascii() || source.len() > 16384 || source.contains(['\r', '\0']) {
            return None;
        }
        #[cfg(feature = "native-compile-units")]
        let reflected = self.getattr_code_kind(&call.func) == Some("exec");
        #[cfg(not(feature = "native-compile-units"))]
        let reflected = false;
        #[cfg(feature = "native-compile-units")]
        let imported = self.imported_builtin_kind(&call.func) == Some("exec");
        #[cfg(not(feature = "native-compile-units"))]
        let imported = false;
        let at = call.range();
        let target = if persistent {
            #[cfg(feature = "native-compile-units")]
            {
                self.persistent_alias_read(&call.func, "exec")?
            }
            #[cfg(not(feature = "native-compile-units"))]
            {
                return None;
            }
        } else if reflected {
            #[cfg(feature = "native-compile-units")]
            {
                self.capture_getattr_code(&call.func)?
            }
            #[cfg(not(feature = "native-compile-units"))]
            {
                return None;
            }
        } else if imported {
            self.lower_expr(&call.func)
        } else {
            let ast::Expr::Name(callee) = &*call.func else {
                return None;
            };
            let name = Name::from(callee.id.as_str());
            let builtin = name.as_str() == "exec"
                && !self.global_scope.names.contains_key(&name)
                && !self.func_scope.locals.contains_key(&name)
                && !self.func_scope.free.contains_key(&name);
            // 其它可调用对象只守卫参数；模块中的大批普通字符串调用不进入冻结集合。
            if !builtin
                && !self
                    .func_scope
                    .locals
                    .get(&name)
                    .is_some_and(|id| self.body.locals[*id].is_param)
            {
                return None;
            }
            let target = if builtin {
                self.module_vars.get(&name).map_or_else(
                    || ExprKind::UnresolvedGlobal(name.clone()),
                    |slot| ExprKind::ModuleVar(*slot),
                )
            } else {
                self.lower_name(callee)
            };
            self.body.exprs.alloc(Expr {
                kind: target,
                range: call.func.range(),
            })
        };
        let token = self.static_exec_literal(Literal::Str(source.into()), at);
        let raw = self.static_exec_literal(Literal::Str(source.into()), at);
        let mut args = vec![token, target, raw];
        for value in rest {
            args.push(self.lower_expr(value));
        }
        let result = self.static_exec_call("@exec-unit", args, at);
        Some(self.body.exprs[result].kind.clone())
    }

    /// 固定文件名、模式与所有可能的源叶；原调用目标及普通条件保持运行期求值。
    #[cfg(feature = "native-compile-units")]
    pub(crate) fn named_compile_site(&mut self, call: &ast::ExprCall) -> Option<ExprKind> {
        #[cfg(feature = "native-source-generator-proof")]
        if let Some(site) = self.generated_compile_candidate(call) {
            return Some(site);
        }
        #[cfg(feature = "native-forward")]
        if self.global_scope.forward_sites.is_some() {
            return None;
        }
        let persistent = self.persistent_alias_kind(&call.func) == Some("compile");
        if !self.global_scope.exec_units_enabled
            || (!self.global_scope.exec_values_enabled && !persistent)
            || self.global_scope.postponed_annotations
            || self.class_names.is_some()
            || !call.arguments.keywords.is_empty()
            || crate::generator_scan::call_suspends(call)
        {
            return None;
        }
        let [
            body,
            ast::Expr::StringLiteral(file),
            ast::Expr::StringLiteral(mode),
        ] = &*call.arguments.args
        else {
            return None;
        };
        let mut budget = (7u8, 32768usize);
        let filename = file.value.to_str();
        if !matches!(mode.value.to_str(), "exec" | "eval")
            || !frozen_source(body, &mut budget)
            || filename.is_empty()
            || filename.len() > 1024
            || !filename.bytes().all(|b| (32..127).contains(&b))
        {
            return None;
        }
        let range = call.range();
        let target = if persistent {
            self.persistent_alias_read(&call.func, "compile")?
        } else if self.getattr_code_kind(&call.func) == Some("compile") {
            self.capture_getattr_code(&call.func)?
        } else if self.imported_builtin_kind(&call.func) == Some("compile") {
            self.lower_expr(&call.func)
        } else {
            let ast::Expr::Name(expr) = &*call.func else {
                return None;
            };
            let name = Name::from(expr.id.as_str());
            let is_builtin = name.as_str() == "compile"
                && !self.global_scope.names.contains_key(&name)
                && !self.func_scope.locals.contains_key(&name)
                && !self.func_scope.free.contains_key(&name);
            if !is_builtin
                && !self
                    .func_scope
                    .locals
                    .get(&name)
                    .is_some_and(|id| self.body.locals[*id].is_param)
            {
                return None;
            }
            let target = if is_builtin {
                self.module_vars.get(&name).map_or_else(
                    || ExprKind::UnresolvedGlobal(name.clone()),
                    |slot| ExprKind::ModuleVar(*slot),
                )
            } else {
                self.lower_name(expr)
            };
            self.body.exprs.alloc(Expr {
                kind: target,
                range: call.func.range(),
            })
        };
        let source = self.lower_expr(body);
        let path = self.static_exec_literal(Literal::Str(filename.into()), range);
        let mode = self.static_exec_literal(Literal::Str(mode.value.to_str().into()), range);
        let site = self.static_exec_call("@compile-unit", vec![target, source, path, mode], range);
        Some(self.body.exprs[site].kind.clone())
    }

    // 这里只保留候选的实际调用形状；是否存在真实FuncId/有限数据来源由MIR独立证明。
    // 不因源码文本、生成器名称或字面字符串授予compile权限。
    #[cfg(feature = "native-source-generator-proof")]
    fn generated_compile_candidate(&mut self, call: &ast::ExprCall) -> Option<ExprKind> {
        if !self.global_scope.exec_units_enabled
            || !self.global_scope.exec_values_enabled
            || self.global_scope.instance_globals
            || self.global_scope.postponed_annotations
            || self.class_names.is_some()
            || !call.arguments.keywords.is_empty()
            || crate::generator_scan::call_suspends(call)
        {
            return None;
        }
        #[cfg(feature = "native-forward")]
        if self.global_scope.forward_sites.is_some() {
            return None;
        }
        let [
            body @ ast::Expr::Call(source),
            ast::Expr::StringLiteral(file),
            ast::Expr::StringLiteral(mode),
        ] = &*call.arguments.args
        else {
            return None;
        };
        let ast::Expr::Name(target) = &*call.func else {
            return None;
        };
        let key = Name::from(target.id.as_str());
        let builtin = key.as_str() == "compile"
            && !self.global_scope.names.contains_key(&key)
            && !self.func_scope.locals.contains_key(&key)
            && !self.func_scope.free.contains_key(&key);
        let parameter = self
            .func_scope
            .locals
            .get(&key)
            .is_some_and(|id| self.body.locals[*id].is_param);
        let filename = file.value.to_str();
        if !(builtin || parameter)
            || !matches!(&*source.func, ast::Expr::Name(_))
            || !source.arguments.keywords.is_empty()
            || source
                .arguments
                .args
                .iter()
                .any(|arg| matches!(arg, ast::Expr::Starred(_)))
            || mode.value.to_str() != "exec"
            || filename.is_empty()
            || filename.len() > 1024
            || !filename.bytes().all(|b| (32..127).contains(&b))
        {
            return None;
        }
        let range = call.range();
        // 普通内建值降低保原实际槽/AdmitCompiledSites；未证明时MIR退回普通调用。
        let target = self.lower_expr(&call.func);
        let source = self.lower_expr(body);
        let path = self.static_exec_literal(Literal::Str(filename.into()), range);
        let mode = self.static_exec_literal(Literal::Str("exec".into()), range);
        let site = self.static_exec_call(
            "@compile-generator-candidate",
            vec![target, source, path, mode],
            range,
        );
        Some(self.body.exprs[site].kind.clone())
    }

    fn static_exec_literal(&mut self, value: Literal, range: TextRange) -> ExprId {
        self.body.exprs.alloc(Expr {
            kind: ExprKind::Literal(value),
            range,
        })
    }

    fn static_exec_call(
        &mut self,
        name: &'static str,
        args: Vec<ExprId>,
        range: TextRange,
    ) -> ExprId {
        let callee = self.body.exprs.alloc(Expr {
            kind: ExprKind::Builtin(Builtin::Dynamic(name)),
            range,
        });
        let args = args.into_iter().map(CallArg::Positional).collect();
        self.body.exprs.alloc(Expr {
            kind: ExprKind::Call { callee, args },
            range,
        })
    }
}

/// 只访问可产生原文的叶；条件本身可以运行任意普通 Python 表达式，不在构建时求值。
/// 逐节点支付预算，深度/节点数亦有界，不把长的左倾条件树递归到栈溢出。
#[cfg(feature = "native-compile-units")]
fn frozen_source(expr: &ast::Expr, budget: &mut (u8, usize)) -> bool {
    match expr {
        ast::Expr::StringLiteral(lit) => {
            let text = lit.value.to_str();
            if !text.is_ascii()
                || text.len() > 16384
                || text.len() > budget.1
                || text.contains(['\r', '\0'])
            {
                return false;
            }
            budget.1 -= text.len();
            true
        }
        ast::Expr::If(choose) if budget.0 > 0 => {
            budget.0 -= 1;
            frozen_source(&choose.body, budget) && frozen_source(&choose.orelse, budget)
        }
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use crate::{Builtin, ExprKind, ModuleInfo};

    #[cfg(feature = "native-compile-units")]
    #[test]
    fn finite_source_requires_every_leaf_with_branch_and_byte_limits() {
        let eligible = |expr: &str| {
            let code = format!("x=({expr})");
            let mut db = ryupy_base::SourceDb::default();
            let (parsed, errors) = ryupy_syntax::parse(db.add("budget.py", code.as_str()), &code);
            assert!(errors.is_empty(), "{errors:?}");
            let [ryupy_syntax::ast::Stmt::Assign(a)] = parsed.module.body.as_slice() else {
                return false;
            };
            super::frozen_source(&a.value, &mut (7, 32768))
        };
        let mut expr = "'ok'".to_owned();
        for _ in 0..7 {
            expr = format!("({expr}) if condition() else 'other'");
        }
        assert!(eligible(&expr));
        assert!(!eligible(&format!("({expr}) if condition() else 'extra'")));
        let large = format!("'{}'", "a".repeat(16384));
        assert!(eligible(&format!("{large} if flag else {large}")));
        assert!(!eligible(&format!(
            "{large} if first else ({large} if other else 'x')"
        )));
        assert!(!eligible(&format!("'{}'", "a".repeat(16385))));
        for unknown in [
            "runtime",
            "'pre' + suffix",
            "f'{value}'",
            "str('text')",
            "b'x'",
        ] {
            assert!(!eligible(&format!("'known' if True else {unknown}")));
        }
    }

    fn inspect(source: &str) -> (Vec<&'static str>, bool) {
        let mut db = ryupy_base::SourceDb::default();
        let (parsed, errors) = ryupy_syntax::parse(db.add("owner.py", source), source);
        assert!(errors.is_empty());
        let (module, errors) = crate::lower_module(&parsed, &ModuleInfo::default(), source);
        let ops = module
            .functions
            .iter()
            .flat_map(|(_, f)| f.body.exprs.iter())
            .filter_map(|(_, e)| match e.kind {
                ExprKind::Builtin(Builtin::Dynamic(op)) if op.starts_with("@exec-") => Some(op),
                _ => None,
            })
            .collect();
        (ops, errors.is_empty())
    }

    #[test]
    fn compiles_literal_as_ordered_cil_calls_not_a_runtime_source_parser() {
        let (ops, ok) = inspect("def f(g, l):\n    return exec('x = 1; other = x', g, l)\n");
        assert!(ok);
        assert_eq!(
            ops,
            ["@exec-begin", "@exec-store", "@exec-copy", "@exec-end"]
        );
        for unsupported in [
            "exec(text, g)",
            "exec('x = 1')",
            "exec('x = 1; run()', g)",
            "exec('x = 1; def', g)",
            "exec('x = 1', *args)",
            "exec('x = 1', g, locals=l)",
            "exec('x = 1; __debug__ = 2', g)",
        ] {
            let (ops, ok) = inspect(unsupported);
            assert!(!ok && ops.is_empty(), "{unsupported}");
        }
        for shadowed in [
            "def f(exec, g):\n    return exec('x = 1', g)\n",
            "def exec(text, g): return 3\nprint(exec('x = 1', {}))\n",
            "def outer(exec):\n    def inner(g): return exec('x = 1', g)\n    return inner\n",
        ] {
            let (ops, ok) = inspect(shadowed);
            assert!(ok && ops.is_empty(), "{shadowed}");
        }
    }
}
