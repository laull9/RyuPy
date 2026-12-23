//! 仅对实际源码实例生成器签发。协议来自 HIR 计划，身份来自分裂时的两个 ID；
//! 不从函数名、已有 MakeGenerator 或包装指令倒推。角色不发射到 CIL。
use crate::*;
use la_arena::Arena;
use rustc_hash::{FxHashMap, FxHashSet};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Protocol {
    Generator,
    Coroutine,
    AsyncGenerator,
    Invalid,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) struct Issuer {
    factory: FnId,
    source: GlobalId,
    signature: GlobalId,
    protocol: Protocol,
    arity: usize,
    env: Option<LocalId>,
    state: LocalId,
    owner: LocalId,
    nlocals: usize,
    initial_pc: BlockId,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Binding {
    issued: Issuer,
    resume: FnId,
}

fn index(local: LocalId) -> usize {
    local.into_raw().into_u32() as usize
}

impl Issuer {
    // 必须在拆分之前读取原函数，不从降级后的语句重建权限。
    pub(super) fn capture(
        f: &Function,
        factory: FnId,
        source: GlobalId,
        asynchronous: Option<bool>,
    ) -> Option<Self> {
        let issued = Self {
            factory,
            source,
            signature: f.signature_global?,
            protocol: match asynchronous {
                None => Protocol::Generator,
                Some(false) => Protocol::Coroutine,
                Some(true) => Protocol::AsyncGenerator,
            },
            arity: f.param_meta.len(),
            env: f.env,
            state: f.module_state?,
            owner: f.dynamic_origin?.owner,
            nlocals: f.body.locals.len(),
            initial_pc: f.body.entry,
        };
        issued.parameters(f).then_some(issued)
    }

    // lower_fn 首先顺序分配 Python 参数；普通局部后才分配 env?/state/owner。
    // 密集顺序在签发和消费处各验一次，不需要复制完整参数表。
    fn parameters(self, f: &Function) -> bool {
        f.module_state_source == Some(InstanceStateSource::FunctionParameter)
            && f.core == FunctionCore::Ordinary
            && f.signature_global == Some(self.signature)
            && f.module_state == Some(self.state)
            && f.dynamic_origin
                .is_some_and(|o| o.owner == self.owner && o.source_global.is_none())
            && f.env == self.env
            && f.param_meta.len() == self.arity
            && f.params.len() == self.arity + usize::from(self.env.is_some()) + 2
            && f.params[..self.arity]
                .iter()
                .enumerate()
                .all(|(i, id)| index(*id) == i)
            && f.params.ends_with(&[self.state, self.owner])
            && index(self.state) >= self.arity + usize::from(self.env.is_some())
            && index(self.owner) == index(self.state) + 1
            && index(self.owner) < self.nlocals
            && self.env.is_none_or(|env| {
                f.params[self.arity] == env && index(env) + 1 == index(self.state)
            })
            && f.params.iter().enumerate().all(|(i, arg)| {
                crate::validate::local_decl(&f.body.locals, *arg)
                    .is_some_and(|d| d.ty == MirType::Dynamic && (i < self.arity || !d.is_cell))
            })
    }

    pub(super) fn bind(self, resume: FnId) -> FunctionCore {
        FunctionCore::InstanceResume(Binding {
            issued: self,
            resume,
        })
    }
}

impl Binding {
    pub(crate) fn rebase(
        mut self,
        functions: &FxHashMap<FnId, FnId>,
        globals: &FxHashMap<GlobalId, GlobalId>,
    ) -> Self {
        let src = &mut self.issued;
        if let (Some(&factory), Some(&resume), Some(&source), Some(&signature)) = (
            functions.get(&src.factory),
            functions.get(&self.resume),
            globals.get(&src.source),
            globals.get(&src.signature),
        ) {
            src.factory = factory;
            self.resume = resume;
            src.source = source;
            src.signature = signature;
        } else {
            src.protocol = Protocol::Invalid;
        }
        self
    }
}

// 单 unit 和链接后使用同一检查。无来源的手写 MIR 不由此获得源码授权。
pub(crate) fn validate(
    functions: &Arena<Function>,
    globals: &Arena<GlobalDecl>,
    owners: &FxHashMap<FnId, GlobalId>,
    errors: &mut Vec<String>,
) {
    let mut roles = FxHashMap::default();
    for (id, f) in functions.iter() {
        let frame = matches!(
            f.module_state_source,
            Some(InstanceStateSource::GeneratorFrame { .. })
        );
        if let FunctionCore::InstanceResume(binding) = f.core {
            if !frame
                || binding.issued.protocol == Protocol::Invalid
                || binding.resume != id
                || owners.contains_key(&id)
            {
                errors.push("实例恢复角色与实际恢复函数不一致".into());
            }
            roles.insert(id, (binding, f));
        } else if frame {
            errors.push("源码实例恢复入口缺失分裂角色".into());
        }
    }
    let mut seen = FxHashSet::default();
    for (id, f) in functions.iter() {
        // 实例身份来自当前单元的真实来源表，不能依赖仍可能被一同擦除的工厂字段。
        let instance = owners.get(&id).is_some_and(|&source| {
            matches!(
                globals[source].storage,
                GlobalStorage::CodeSource {
                    legacy_entry: None,
                    ..
                }
            )
        });
        for (_, block) in f.body.blocks.iter() {
            for statement in &block.stmts {
                let (Statement::Assign { value, .. } | Statement::Eval(value)) = statement else {
                    continue;
                };
                let foreign = match value {
                    Rvalue::MakeFunction { func, .. }
                    | Rvalue::MakeStockThinFunction { func, .. } => roles.contains_key(func),
                    Rvalue::Call {
                        callee: Callee::Fn(id),
                        ..
                    } => roles.contains_key(id),
                    Rvalue::MakeStateGenerator {
                        resume, sum_resume, ..
                    } => {
                        roles.contains_key(resume)
                            || sum_resume.is_some_and(|r| roles.contains_key(&r))
                    }
                    _ => false,
                };
                if foreign {
                    errors.push("实例恢复角色不得替代普通调用目标或其它协议入口".into());
                }
                let Rvalue::MakeGenerator { resume, .. } = value else {
                    continue;
                };
                let Some(&(binding, target)) = roles.get(resume) else {
                    if instance || f.module_state.is_some() {
                        errors.push("实例工厂引用了未签发的恢复入口".into());
                    }
                    continue;
                };
                if !instance
                    || !seen.insert(*resume)
                    || binding.issued.factory != id
                    || owners.get(&id) != Some(&binding.issued.source)
                    || !valid_factory(f, target, binding)
                {
                    errors.push(format!(
                        "函数 `{}` 的实例工厂/恢复身份或发布协议不一致",
                        f.name
                    ));
                }
            }
        }
    }
    if seen.len() != roles.len() {
        errors.push("实例恢复入口缺少唯一同源工厂".into());
    }
}

fn valid_restore(t: &Function, f: &Function, src: Issuer) -> bool {
    let Some(InstanceStateSource::GeneratorFrame { frame, slot }) = t.module_state_source else {
        return false;
    };
    let Some((_, block)) = t.body.blocks.iter().find(|(id, _)| *id == t.body.entry) else {
        return false;
    };
    if t.module_state != Some(src.state)
        || t.instance_capabilities != f.instance_capabilities
        || slot != index(src.state) + 4
        || t.params != [frame]
        || index(frame) != src.nlocals
        || !crate::validate::local_decl(&t.body.locals, frame)
            .is_some_and(|d| d.ty == MirType::Dynamic && !d.is_cell)
        || t.definition.is_some()
        || t.signature_global.is_some()
        || t.dynamic_origin.is_some()
        || t.env.is_some()
        || t.ret != MirType::Dynamic
    {
        return false;
    }
    // 一次扫描全部实参和隐藏槽。恢复后用户代码仍可按原语义重绑形参。
    let mut loaded: FxHashMap<_, _> = f.params.iter().map(|&id| (id, false)).collect();
    for statement in &block.stmts {
        let Statement::Assign { dest, value } = statement else {
            continue;
        };
        if *dest == frame {
            return false;
        }
        let Some(seen) = loaded.get_mut(dest) else {
            continue;
        };
        if std::mem::replace(seen, true) {
            return false;
        }
        if !crate::validate::local_decl(&t.body.locals, *dest)
            .is_some_and(|d| d.ty == MirType::Dynamic && d.is_cell == f.body.locals[*dest].is_cell)
            || !matches!(value, Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::ArrayGet), args
            } if matches!(args.as_slice(), [Operand::Local(x), Operand::Const(Constant::I64(i))]
                if *x == frame && *i == index(*dest) as i64 + 4))
        {
            return false;
        }
    }
    loaded.values().all(|v| *v)
}

fn valid_factory(f: &Function, target: &Function, binding: Binding) -> bool {
    let src = binding.issued;
    if !src.parameters(f)
        || !valid_restore(target, f, src)
        || f.ret != MirType::Dynamic
        || !f.body.regions.is_empty()
        || f.body.blocks.len() != 1
    {
        return false;
    }
    let Some((id, block)) = f.body.blocks.iter().next() else {
        return false;
    };
    let Terminator::Return(Some(Operand::Local(returned))) = &block.terminator else {
        return false;
    };
    // 精确单块、唯一入口和尾部直返。即使有闲置的正确包装器，也不允许返回原生成器。
    let (prefix, raw) = match src.protocol {
        Protocol::Generator => (block.stmts.as_slice(), returned),
        // HIR 即使启用独立 async-generators 也不批准实例异步生成器。
        Protocol::AsyncGenerator | Protocol::Invalid => return false,
        Protocol::Coroutine => {
            let [
                prefix @ ..,
                Statement::Assign {
                    dest,
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(op),
                            args,
                        },
                },
            ] = block.stmts.as_slice()
            else {
                return false;
            };
            let [Operand::Local(raw)] = args.as_slice() else {
                return false;
            };
            if dest != returned || dest == raw || *op != RuntimeFn::CoroutineCreate {
                return false;
            }
            (prefix, raw)
        }
    };
    let [
        init @ ..,
        Statement::Assign {
            dest,
            value:
                Rvalue::MakeGenerator {
                    resume,
                    frame: values,
                    origin: saved,
                },
        },
    ] = prefix
    else {
        return false;
    };
    id == f.body.entry
        && dest == raw
        && *resume == binding.resume
        && *saved == Some(Operand::Local(src.owner))
        && values.len() == src.nlocals + 4
        && matches!(values.get(1..4), Some(slots) if slots.iter().all(|op|
            matches!(op, Operand::Const(Constant::None))))
        && [*raw, *returned].into_iter().all(|id| {
            index(id) >= src.nlocals && crate::validate::local_decl(&f.body.locals, id)
                .is_some_and(|d| d.ty == MirType::Dynamic && !d.is_cell)
        })
        && header(f, init, values, src, *raw, *returned)
        && f.params.iter().all(|arg| {
            matches!(values.get(index(*arg) + 4), Some(Operand::Local(value)) if value == arg)
        })
}

fn header(
    f: &Function,
    init: &[Statement],
    values: &[Operand],
    src: Issuer,
    raw: LocalId,
    ret: LocalId,
) -> bool {
    let Some(Operand::Local(pc)) = values.first() else {
        return false;
    };
    let mut written = FxHashSet::default();
    for s in init {
        if matches!(s, Statement::Line(_)) {
            continue;
        }
        let Statement::Assign {
            dest,
            value:
                Rvalue::Box {
                    value: Operand::Const(c),
                    from,
                },
        } = s
        else {
            return false;
        };
        if index(*dest) < src.nlocals || *dest == raw || *dest == ret || !written.insert(*dest) {
            return false;
        }
        if dest == pc
            && (*from != MirType::I64
                || !matches!(c, Constant::I64(i) if *i == i64::from(src.initial_pc.into_raw().into_u32())))
        {
            return false;
        }
    }
    written.contains(pc)
        && crate::validate::local_decl(&f.body.locals, *pc)
            .is_some_and(|d| d.ty == MirType::Dynamic && !d.is_cell)
}
