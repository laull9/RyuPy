//! 有限来源的具名编译：先捕获真实目标，普通条件控制流每次仅运行一个已独立编译的叶。
//! 没有“字符串相等即可执行”的运行期匹配表，也不在编译器里执行用户的选择逻辑。
use crate::expr_builder::ExprBuilder;
use crate::mir::{Constant, MirType, Operand, RuntimeFn};
use ryupy_hir::{Body, CallArg, ExprId, ExprKind, Literal};
use ryupy_ty::Ty;

enum Source {
    Text(String),
    Choose(ExprId, Box<(Source, Source)>),
}

fn literal(body: &Body, id: ExprId) -> Option<&str> {
    match &body.exprs[id].kind {
        ExprKind::Literal(Literal::Str(s)) => Some(s.as_ref()),
        _ => None,
    }
}
impl Source {
    // 保守独立验证实际 HIR，而不是相信动态调用名。未获证明的分支一侧也不能执行。
    fn prove(body: &Body, id: ExprId, branches: &mut u8, bytes: &mut usize) -> Option<Self> {
        if let Some(s) = literal(body, id) {
            if !s.is_ascii() || s.len() > 16384 || s.len() > *bytes || s.contains(['\r', '\0']) {
                return None;
            }
            *bytes -= s.len();
            return Some(Self::Text(s.to_owned()));
        }
        if let ExprKind::IfExp { cond, then_, else_ } = &body.exprs[id].kind
            && *branches > 0
        {
            *branches -= 1;
            return Some(Self::Choose(
                *cond,
                Box::new((
                    Self::prove(body, *then_, branches, bytes)?,
                    Self::prove(body, *else_, branches, bytes)?,
                )),
            ));
        }
        None
    }
    fn emit(self, b: &mut ExprBuilder<'_>, target: &Operand, file: &str, mode: &str) -> Operand {
        match self {
            Self::Choose(cond, arms) => b.select_if(cond, *arms, MirType::Dynamic, |b, arm| {
                (arm.emit(b, target, file, mode), Ty::Dynamic)
            }),
            Self::Text(text) => {
                let string = |s| Operand::Const(Constant::Str(s));
                b.runtime_call(
                    RuntimeFn::DynBuiltin,
                    vec![
                        string("@compile-unit".into()),
                        Operand::Array(vec![
                            string(text.clone()),
                            target.clone(),
                            string(text),
                            string(file.into()),
                            string(mode.into()),
                        ]),
                        Operand::Array(vec![]),
                        Operand::Array(vec![]),
                    ],
                    MirType::Dynamic,
                )
            }
        }
    }
}
impl ExprBuilder<'_> {
    pub(crate) fn build_persistent_alias(&mut self, tag: &str, args: &[CallArg]) -> Operand {
        let (target, key, mode) = match args {
            [target, CallArg::Positional(key), CallArg::Positional(mode)]
                if tag == "@persistent-alias-store" =>
            {
                (Some(target), *key, *mode)
            }
            [CallArg::Positional(key), CallArg::Positional(mode)]
                if tag == "@persistent-alias-read" =>
            {
                (None, *key, *mode)
            }
            _ => return self.call_builtin_by_name("@invalid-persistent-alias", args),
        };
        let body = &self.hir.functions[self.current_hir_fn].body;
        let (Some(key), Some(mode @ ("exec" | "compile" | "eval"))) =
            (literal(body, key), literal(body, mode))
        else {
            return self.call_builtin_by_name("@invalid-persistent-alias", args);
        };
        let key = key.to_owned();
        let mode = mode.to_owned();
        let mut pos = vec![];
        if let Some(target) = target {
            let (p, _, _) = self.build_call_arrays(std::slice::from_ref(target));
            let [value] = p.as_slice() else {
                return self.call_builtin_by_name("@invalid-persistent-alias", args);
            };
            pos.push(value.clone());
        }
        pos.extend([
            Operand::Const(Constant::Str(key)),
            Operand::Const(Constant::Str(mode)),
        ]);
        self.runtime_call(
            RuntimeFn::DynBuiltin,
            vec![
                Operand::Const(Constant::Str(tag.to_owned())),
                Operand::Array(pos),
                Operand::Array(vec![]),
                Operand::Array(vec![]),
            ],
            MirType::Dynamic,
        )
    }
    pub(crate) fn build_getattr_capture(&mut self, args: &[CallArg]) -> Operand {
        if let [target, receiver, CallArg::Positional(name)] = args
            && let Some(kind @ ("exec" | "compile" | "eval")) =
                literal(&self.hir.functions[self.current_hir_fn].body, *name)
        {
            let kind = kind.to_owned();
            let (a, _, _) = self.build_call_arrays(std::slice::from_ref(target));
            if let [getter] = a.as_slice() {
                let getter = self.snapshot_argument(getter.clone());
                let (b, _, _) = self.build_call_arrays(std::slice::from_ref(receiver));
                if let [r] = b.as_slice() {
                    return self.runtime_call(
                        RuntimeFn::DynBuiltin,
                        vec![
                            Operand::Const(Constant::Str("@getattr-code-target".into())),
                            Operand::Array(vec![
                                getter,
                                r.clone(),
                                Operand::Const(Constant::Str(kind)),
                            ]),
                            Operand::Array(vec![]),
                            Operand::Array(vec![]),
                        ],
                        MirType::Dynamic,
                    );
                }
            }
        }
        self.call_builtin_by_name("@invalid-getattr-code-target", args)
    }
    pub(crate) fn build_named_compile(&mut self, args: &[CallArg]) -> Operand {
        if let [
            target,
            CallArg::Positional(source),
            CallArg::Positional(file),
            CallArg::Positional(mode),
        ] = args
        {
            let body = &self.hir.functions[self.current_hir_fn].body;
            if let Some(mode @ ("exec" | "eval")) = literal(body, *mode)
                && let Some(file) = literal(body, *file)
                && !file.is_empty()
                && file.len() <= 1024
                && file.bytes().all(|b| (32..127).contains(&b))
                && let Some(plan) = Source::prove(body, *source, &mut 7, &mut 32768)
            {
                let file = file.to_owned();
                let mode = mode.to_owned();
                let (pos, _, _) = self.build_call_arrays(std::slice::from_ref(target));
                let [target] = pos.as_slice() else {
                    return self.call_builtin_by_name("@invalid-compile-site", args);
                };
                // 条件中运行的任意回调可以重绑原目标。只在存在这样的条件时冻结一次。
                let target = match &plan {
                    Source::Choose(..) => self.snapshot_argument(target.clone()),
                    Source::Text(_) => target.clone(),
                };
                return plan.emit(self, &target, &file, &mode);
            }
        }
        self.call_builtin_by_name("@invalid-compile-site", args)
    }
}
