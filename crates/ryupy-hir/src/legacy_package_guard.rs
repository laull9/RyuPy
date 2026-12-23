//! 只接包初始化 if 的单一字面量成员测试。绝不制造、缓存或暴露 globals 字典。
use crate::lower::StmtLowerCtx;
use crate::{Expr, ExprId, ExprKind, Name};
use ryupy_syntax::ast;

impl StmtLowerCtx<'_> {
    pub(crate) fn package_key_guard(&mut self, test: &ast::Expr) -> Option<ExprId> {
        if !self.module_scope || !self.global_scope.package_key_guards {
            return None;
        }
        let ast::Expr::Compare(cmp) = test else {
            return None;
        };
        let [ast::Expr::StringLiteral(literal), ast::Expr::Call(call)] = &cmp.operands[..] else {
            return None;
        };
        let negated = match &cmp.ops[..] {
            [ast::CmpOp::In] => false,
            [ast::CmpOp::NotIn] => true,
            _ => return None,
        };
        if !matches!(&*call.func, ast::Expr::Name(n) if n.id.as_str() == "globals")
            || !call.arguments.args.is_empty()
            || !call.arguments.keywords.is_empty()
        {
            return None;
        }
        let key = literal.value.to_str();
        if !key.starts_with(|c: char| c.is_ascii_alphabetic())
            || !key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
        {
            return None;
        }
        // 不用静态定义身份代替实际绑定；调用者显式遮蔽时沿普通调用路径。
        for name in ["globals", "__builtins__"].map(Name::from) {
            if self.module_vars.contains_key(&name) || self.global_scope.names.contains_key(&name) {
                return None;
            }
        }
        let name = Name::from(key);
        if self.global_scope.names.contains_key(&name) {
            return None;
        }
        let slot = *self.module_vars.get(&name)?;
        Some(self.body.exprs.alloc(Expr {
            kind: ExprKind::PackageKeyGuard { slot, negated },
            range: cmp.range,
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ModuleInfo;

    fn package() -> ModuleInfo {
        ModuleInfo {
            name: "p".into(),
            package: "p".into(),
            resolve_file_at_runtime: true,
            ..Default::default()
        }
    }

    fn guards(src: &str, info: &ModuleInfo, enabled: bool) -> Vec<(String, bool)> {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("p/__init__.py", src);
        let (parsed, errors) = ryupy_syntax::parse(file, src);
        assert!(errors.is_empty(), "{errors:?}");
        let (module, d) = crate::lower::lower_legacy_source(
            &parsed,
            info,
            src,
            &[],
            &Default::default(),
            enabled,
        );
        let mut result = Vec::new();
        for (id, f) in module.functions.iter() {
            for (_, expr) in f.body.exprs.iter() {
                if let ExprKind::PackageKeyGuard { slot, negated } = expr.kind {
                    assert_eq!(id, module.main);
                    assert!(d.is_empty(), "{d:?}");
                    result.push((module.vars[slot].name.to_string(), negated));
                }
            }
        }
        result
    }

    #[test]
    fn guard_requires_both_a_package_and_the_driver_contract() {
        let src = "if 'x' not in globals(): x = None\nif 'x' in globals(): print(x)";
        assert_eq!(
            guards(src, &package(), true),
            [("x".into(), true), ("x".into(), false)]
        );
        assert!(guards(src, &package(), false).is_empty());
        for info in [
            ModuleInfo {
                name: "p.plain".into(),
                ..package()
            },
            ModuleInfo {
                resolve_file_at_runtime: false,
                ..package()
            },
            ModuleInfo {
                foreign_class_construction: true,
                ..package()
            },
            ModuleInfo {
                instance_globals: true,
                ..package()
            },
        ] {
            assert!(guards(src, &info, true).is_empty());
        }
    }

    #[test]
    fn no_dictionary_escape_dynamic_keys_nonmodule_or_shadowed_calls() {
        for src in [
            "if '__doc__' in globals(): pass",
            "if '__spec__' in globals(): pass",
            "if 'other' in globals(): pass",
            "x = True\nif 'x' in globals(1): pass",
            "x = True\nif 'x' in globals(extra=1): pass",
            "x = True\nif 'x' in obj.globals(): pass",
            "x = True\nif 'x' in globals() == {}: pass",
            "x = True\nkey = 'x'\nif key in globals(): pass",
            "x = True\nprint('x' in globals())",
            "x = True\ndef f():\n    if 'x' in globals(): pass",
            "x = True\ndef globals(): return {}\nif 'x' in globals(): pass",
            "x = True\nglobals = g\nif 'x' in globals(): pass",
            "x = True\nif 'x' in globals(): pass\nglobals = g",
            "x = True\n__builtins__ = {}\nif 'x' in globals(): pass",
            "def x(): pass\nif 'x' in globals(): pass",
        ] {
            assert!(guards(src, &package(), true).is_empty(), "{src}");
        }
    }
}
