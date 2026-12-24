//! 有限静态原生注册根的链接后复验。只描述入口注册选择，不授予运行时导入权限。
use crate::{
    Callee, ClosedGraphNode, Constant, LinkedProgram, ModuleExecutionKind, ModuleLocation, Operand,
    RuntimeFn, Rvalue, Statement, Terminator,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ClosedNativeRoots {
    Core,
    CoreMath,
}
impl ClosedNativeRoots {
    pub fn names(self) -> &'static [&'static str] {
        match self {
            Self::Core => &["core"],
            Self::CoreMath => &["core", "math"],
        }
    }
}

pub fn closed_numeric_builtin(name: &str) -> bool {
    matches!(
        name,
        "print" | "range" | "len" | "int" | "float" | "bool" | "str" | "round" | "abs"
    )
}
pub fn closed_math_function(name: &str) -> bool {
    matches!(
        name,
        "sqrt"
            | "fabs"
            | "exp"
            | "sin"
            | "cos"
            | "tan"
            | "isfinite"
            | "isinf"
            | "isnan"
            | "floor"
            | "ceil"
            | "trunc"
            | "log10"
            | "log"
            | "pow"
    )
}
pub fn closed_math_constant(name: &str) -> bool {
    matches!(name, "pi" | "e" | "tau" | "inf" | "nan")
}

/// 真实单源码入口通过 driver 域检查后签发；字段私有，发射前重验已链接实际导入。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClosedNativeRegistrationPlan {
    entry: u32,
    roots: ClosedNativeRoots,
    graph: Option<Vec<ClosedGraphNode>>,
    package: Option<crate::ClosedNativePackagePlan>,
}
impl ClosedNativeRegistrationPlan {
    pub fn check_linked_source(
        roots: ClosedNativeRoots,
        program: &LinkedProgram,
    ) -> Result<Self, String> {
        let plan = Self {
            entry: program.entry.into_raw().into_u32(),
            roots,
            graph: None,
            package: None,
        };
        plan.validate(program)?;
        Ok(plan)
    }
    pub fn check_linked_graph(
        roots: ClosedNativeRoots,
        graph: Vec<ClosedGraphNode>,
        program: &LinkedProgram,
    ) -> Result<Self, String> {
        let plan = Self {
            entry: program.entry.into_raw().into_u32(),
            roots,
            graph: Some(graph),
            package: None,
        };
        plan.validate(program)?;
        Ok(plan)
    }
    pub fn check_linked_package(
        package: crate::ClosedNativePackagePlan,
        program: &LinkedProgram,
    ) -> Result<Self, String> {
        let plan = Self {
            entry: program.entry.into_raw().into_u32(),
            roots: ClosedNativeRoots::Core,
            graph: None,
            package: Some(package),
        };
        plan.validate(program)?;
        Ok(plan)
    }
    pub fn package(&self) -> Option<&crate::ClosedNativePackagePlan> {
        self.package.as_ref()
    }
    pub fn graph(&self) -> Option<&[ClosedGraphNode]> {
        self.graph.as_deref()
    }
    pub fn roots(&self) -> ClosedNativeRoots {
        self.roots
    }

    // 当前已证源码域仍只有旧Core/CoreMath；候选集合不能自行签发计划。
    pub fn registrar_set(&self) -> crate::ClosedRegistrarSet {
        if let Some(package) = &self.package {
            return package.registrars();
        }
        match self.roots {
            ClosedNativeRoots::Core => crate::ClosedRegistrarSet::from_required([]),
            ClosedNativeRoots::CoreMath => {
                crate::ClosedRegistrarSet::from_required([crate::ClosedRegistrarId::Math])
            }
        }
    }

    pub fn validate(&self, program: &LinkedProgram) -> Result<(), String> {
        if let Some(package) = &self.package {
            return package.validate(program);
        }
        if let Some(graph) = &self.graph {
            crate::closed_graph_plan::validate_linked_graph_structure(self.roots, graph, program)?;
            return crate::closed_graph_plan::validate_linked_graph_values(self, graph, program);
        }
        let require = |ok: bool, message: &str| {
            if ok {
                Ok(())
            } else {
                Err(format!("静态原生注册根：{message}"))
            }
        };
        require(
            program.modules.len() == 1
                && program.entry.into_raw().into_u32() == self.entry
                && self.entry == 0
                && program.external_provider.is_none()
                && program.optional_sources.is_none()
                && program.candidate_modules.is_empty()
                && program.native_locales.is_none()
                && program.distribution_metadata.is_none()
                && program.metadata_unavailable.is_none()
                && program.trace_product.is_none()
                && program.classes.is_empty()
                && program.native_modules.interfaces.is_none()
                && !program.native_modules.inspect
                && program.warm_source_pairs.is_empty()
                && program.ordered_parent_read.is_none(),
            "实际链接图不是本次唯一原生硬入口",
        )?;
        let m = &program.modules[program.entry];
        require(
            m.name == "__main__"
                && m.package.is_empty()
                && !m.is_package
                && m.execution == ModuleExecutionKind::LegacySingleton
                && m.location == ModuleLocation::LegacyDiagnostic,
            "链接入口身份或位置发生变化",
        )?;
        crate::source_provenance::require_linked(program)
            .map_err(|errors| format!("静态原生注册根：{}", errors.join("; ")))?;
        let mut imports = 0;
        let mut problems = std::collections::BTreeSet::new();
        for (_, f) in program.functions.iter() {
            require(
                f.env.is_none() && f.module_state.is_none(),
                "函数存在闭包或外部模块状态",
            )?;
            for (_, block) in f.body.blocks.iter() {
                require(
                    !matches!(block.terminator, Terminator::Suspend { .. }),
                    "不接受暂停函数",
                )?;
                for stmt in &block.stmts {
                    let value = match stmt {
                        Statement::Assign { value, .. } | Statement::Eval(value) => value,
                        Statement::SetField { .. } => {
                            return Err("静态原生注册根：未知对象成员写入".into());
                        }
                        _ => continue,
                    };
                    if let Err(error) = self.check_value(program, value, &mut imports) {
                        problems.insert(error);
                    }
                }
            }
        }
        if !problems.is_empty() {
            return Err(problems.into_iter().collect::<Vec<_>>().join("; "));
        }
        require(
            imports
                == if self.roots == ClosedNativeRoots::CoreMath {
                    1
                } else {
                    0
                },
            "实际静态导入与注册根不一致",
        )
    }

    fn check_value(
        &self,
        program: &LinkedProgram,
        value: &Rvalue,
        imports: &mut usize,
    ) -> Result<(), String> {
        match value {
            Rvalue::Call {
                callee: Callee::Runtime(callee),
                args,
            } => self.check_runtime(*callee, args, imports),
            Rvalue::CallWithArgs { callee, prefix, .. } => {
                self.check_runtime(*callee, prefix, imports)
            }
            Rvalue::DynCallMethod { name, .. } => {
                if self.roots == ClosedNativeRoots::CoreMath && closed_math_function(name) {
                    Ok(())
                } else {
                    Err(format!("静态原生注册根：未证方法调用 {name}"))
                }
            }
            Rvalue::MakeFunction {
                instance_context: None,
                func,
                env,
                defaults,
            } => {
                // 实际lowering为无默认参数也逐槽发出CLR Null占位；binder据HasDefault读取。
                // 仅真实同源码owner、无闭包/实例环境、无默认mask且逐槽Null准入。
                let owner = crate::source_provenance::for_function(
                    &program.globals,
                    program.modules[program.entry].init,
                );
                let target = program.functions.iter().find(|(id, _)| id == func);
                let valid = env.is_empty()
                    && owner.is_some()
                    && owner == crate::source_provenance::for_function(&program.globals, *func)
                    && target.is_some_and(|(_, f)| {
                        f.env.is_none()
                            && f.module_state.is_none()
                            && f.param_meta.len() == defaults.len()
                            && f.param_meta.iter().all(|p| !p.has_default)
                            && defaults
                                .iter()
                                .all(|arg| matches!(arg, Operand::Const(Constant::Null)))
                    });
                if valid {
                    Ok(())
                } else {
                    Err("静态原生注册根：函数默认槽或源码owner未证".into())
                }
            }
            Rvalue::Call {
                callee: Callee::Fn(_),
                ..
            }
            | Rvalue::Use(_)
            | Rvalue::Binary { .. }
            | Rvalue::Unary { .. }
            | Rvalue::Cast { .. }
            | Rvalue::Box { .. }
            | Rvalue::Unbox { .. }
            | Rvalue::IsBoxedF64 { .. }
            | Rvalue::UnboxExactF64 { .. }
            | Rvalue::IsBoxedI64 { .. }
            | Rvalue::UnboxExactI64 { .. }
            | Rvalue::DynBinary { .. }
            | Rvalue::DynCompare { .. }
            | Rvalue::DynUnary { .. }
            | Rvalue::DynTruthy { .. }
            | Rvalue::DynCallValue { .. }
            | Rvalue::CatchException => Ok(()),
            _ => Err(format!("静态原生注册根：未证MIR值 {value:?}")),
        }
    }

    pub(crate) fn check_runtime(
        &self,
        callee: RuntimeFn,
        args: &[Operand],
        imports: &mut usize,
    ) -> Result<(), String> {
        use RuntimeFn::*;
        let string = |n: usize| match args.get(n) {
            Some(Operand::Const(Constant::Str(s))) => Some(s.as_str()),
            _ => None,
        };
        let allowed = match callee {
            ImportModule => {
                *imports += 1;
                self.roots == ClosedNativeRoots::CoreMath
                    && args.len() == 1
                    && string(0) == Some("math")
            }
            DynBuiltin | LoadDefaultBuiltin | BuiltinFunction | TypeObject => {
                string(0).is_some_and(closed_numeric_builtin)
            }
            DynGetAttr | PrepareMethod | CaptureModuleTarget | CallMethod => {
                self.roots == ClosedNativeRoots::CoreMath
                    && string(1).is_some_and(|name| {
                        closed_math_function(name) || closed_math_constant(name)
                    })
            }
            IsModule | CallCapturedMethod => self.roots == ClosedNativeRoots::CoreMath,
            // 以下为闭源数值/集合/普通函数的机械ABI，不授权反射、文件或动态模块查找。
            PrintTarget
            | WriteI64
            | WriteF64
            | WriteBool
            | WriteStr
            | WriteSep
            | WriteNewline
            | WriteObject
            | StrConcat
            | StrConcat3
            | FloorDivI64
            | ModI64
            | TrueDivF64
            | FloorDivF64
            | ModF64
            | PowI64
            | PowF64
            | F64ToI64
            | AbsI64
            | AbsF64
            | ShlI64
            | ShrI64
            | DynBinary
            | DynCompare
            | DynRichCompareValue
            | DynUnary
            | DynTruthy
            | DynNone
            | DynFromDecimal
            | UnicodeFromCodePoints
            | DynToInt
            | DynToFloat
            | DynAbs
            | RangeStep
            | CastToI64
            | CastToF64
            | CastToBool
            | CastToStr
            | DynStr
            | MakeException
            | WithCause
            | RaisePrepare
            | RaisePrepareExplicit
            | Reraise
            | HandlerEnter
            | HandlerEnterGuard
            | HandlerLeave
            | ExceptionMatch
            | TracebackReceive
            | TracebackOf
            | TracebackHandled
            | TracePush
            | TracePushWithOrigin
            | TraceCheckDepth
            | TraceLine
            | TracePopTo
            | TraceAttach
            | ModuleExecutionSource
            | ModuleExecutionSourceWithCode
            | LoadChecked
            | MakeUnbound
            | LoadName
            | CheckGlobalBound
            | MakeList
            | MakeTuple
            | GetItem
            | SetItem
            | Contains
            | Len
            | IsSame
            | ReprValue
            | ListAppend
            | ListExtend
            | GuardedListSetFalseLoop
            | UnpackCheck
            | UnpackSequence
            | IterStart
            | IterNextOk
            | IterValue
            | ArraySet
            | ArrayGet
            | CallValue
            | CallValueGeneric
            | FunctionModule
            | FunctionDefaults
            | FunctionDefaultsUnobserved
            | FunctionMetadata
            | ModuleFile
            | ModuleMetadata
            | ArgError => true,
            _ => false,
        };
        if allowed {
            Ok(())
        } else {
            Err(format!("静态原生注册根：未证运行时ABI {callee:?}"))
        }
    }
}
