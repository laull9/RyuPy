//! 对真实模块初始化器做小型抽象解释。类和函数须是本次定义的对象；普通函数体由统一编译器检查。
//! 只对已知内建列表允许 __all__ +=；从其它源码读来的未知值不能变成执行运算符的许可。
use super::*;
use crate::{FnId, GlobalId, LocalId};
#[derive(Clone, Copy, PartialEq, Eq)]
enum Kind {
    Value,
    List,
    Tuple,
    Context,
    Name,
    Class,
    Function,
    TraceOrigin,
    TraceMark,
    Unit,
}
pub(super) struct Flow<'a> {
    p: &'a LinkedProgram,
    source: GlobalId,
    locals: BTreeMap<LocalId, Kind>,
    main: LocalId,
    all_list: bool,
}
impl<'a> Flow<'a> {
    pub(super) fn new(p: &'a LinkedProgram, init: FnId, main: LocalId) -> Option<Self> {
        Some(Self {
            p,
            source: crate::source_provenance::for_function(&p.globals, init)?,
            locals: BTreeMap::from([(main, Kind::Context)]),
            main,
            all_list: false,
        })
    }
    fn get(&self, o: &Operand) -> Option<Kind> {
        match o {
            Operand::Local(i) => self.locals.get(i).copied(),
            Operand::Const(_) => Some(Kind::Value),
            _ => None,
        }
    }
    pub(super) fn after_import(&mut self) {
        self.all_list = false;
    }
    pub(super) fn assign(&mut self, d: LocalId, value: &Rvalue) -> Option<()> {
        let k = self.value(value)?;
        if k == Kind::Unit || d == self.main {
            return None;
        }
        self.locals.insert(d, k);
        Some(())
    }
    pub(super) fn eval(&mut self, value: &Rvalue) -> Option<()> {
        self.value(value).map(|_| ())
    }
    fn value(&mut self, v: &Rvalue) -> Option<Kind> {
        use Kind::*;
        use RuntimeFn::*;
        let simple = |x: &Operand| matches!(self.get(x), Some(Value | List | Tuple));
        let actual = |x: &Operand| matches!(x,Operand::Local(id) if *id==self.main);
        let name = |x: &Operand| {
            if let Operand::Const(Constant::Str(s)) = x {
                !s.is_empty()
            } else {
                false
            }
        };
        Some(match v {
            Rvalue::Use(o) => self.get(o)?,
            Rvalue::Box { value, .. } if self.get(value) == Some(Value) => Value,
            Rvalue::CallWithArgs {
                callee,
                prefix,
                args,
            } if prefix.is_empty() && args.iter().all(simple) => match callee {
                MakeList => List,
                MakeTuple => Tuple,
                _ => return None,
            },
            Rvalue::DynBinary {
                op: crate::DynOp::Add,
                lhs,
                rhs,
                inplace: true,
            } if self.get(lhs) == Some(List) && self.get(rhs) == Some(List) => List,
            Rvalue::MakeFunction {
                instance_context: Some(c),
                func,
                env,
                defaults,
            } if self.get(c) == Some(Context)
                && env.is_empty()
                && defaults
                    .iter()
                    .all(|d| matches!(d, Operand::Const(Constant::Null)))
                && crate::source_provenance::for_function(&self.p.globals, *func)
                    == Some(self.source)
                && self.p.functions.iter().any(|(i, f)| {
                    i == *func
                        && f.module_state_source == Some(InstanceStateSource::FunctionParameter)
                }) =>
            {
                Function
            }
            Rvalue::Call {
                callee: Callee::Runtime(op),
                args,
            } => match (op, &args[..]) {
                (ModuleExecutionSourceWithCode, [Operand::Global(g), c])
                    if *g == self.source && actual(c) =>
                {
                    TraceOrigin
                }
                (TracePushWithOrigin, [file, Operand::Const(Constant::Str(method)), o])
                    if name(file) && method == "<module>" && self.get(o) == Some(TraceOrigin) =>
                {
                    TraceMark
                }
                (DynNone, []) => Value,
                (TracePopTo, [mark]) if self.get(mark) == Some(TraceMark) => Unit,
                (InstanceCaptureDefinitionContext, [c]) if self.get(c) == Some(Context) => Context,
                (InstanceDefinitionModule, [c]) if self.get(c) == Some(Context) => Name,
                (InstanceClassGuard, [c]) if actual(c) => Unit,
                (InstanceMakeClass, [c, n, Operand::Array(bases)])
                    if self.get(c) == Some(Context) && name(n) && bases.is_empty() =>
                {
                    Class
                }
                (FinalizeOrdinaryClass | InstanceClassCellGuard, [c])
                    if self.get(c) == Some(Class) =>
                {
                    Unit
                }
                (FunctionModule, [f, n])
                    if self.get(f) == Some(Function) && self.get(n) == Some(Name) =>
                {
                    Unit
                }
                (SetAttr, [c, Operand::Const(Constant::Str(n)), f])
                    if self.get(c) == Some(Class)
                        && !n.starts_with("__")
                        && self.get(f) == Some(Function) =>
                {
                    Unit
                }
                (InstanceLoadName, [c, Operand::Const(Constant::Str(n))])
                    if actual(c) && n == "__all__" && self.all_list =>
                {
                    List
                }
                (InstanceStoreName, [c, Operand::Const(Constant::Str(n)), v])
                    if actual(c)
                        && !n.is_empty()
                        && matches!(self.get(v), Some(Value | List | Tuple | Function | Class)) =>
                {
                    if n == "__all__" {
                        self.all_list = self.get(v) == Some(List);
                    }
                    Unit
                }
                _ => return None,
            },
            _ => return None,
        })
    }
}
