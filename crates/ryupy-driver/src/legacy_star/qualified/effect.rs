//! 新限定叶子专用真实 linked MIR 闭合值／副作用证书。没有证明的值不是安全底值；
//! 循环合流只传播已知能力，最终逐条重验。旧普通发布、具名导入与运行时不使用此证书。
use ryupy_mir::*;
use std::collections::{HashMap, HashSet};

#[derive(Clone, Debug, PartialEq, Eq)]
enum Value {
    Null,
    None,
    Data,
    Text(String),
    Module(ModuleId),
    Sys,
    Registry,
    Metadata(ModuleId, String),
    Code(FnId),
    Origin,
    Depth,
    Output,
    Error,
    Handler,
    ExceptionType,
    Receipt(ModuleId, Vec<String>),
    Unit,
}
type Values = Vec<Value>;
type Proof<T> = Result<T, &'static str>;

fn one(v: Value) -> Values {
    vec![v]
}
fn data(v: &Value) -> bool {
    matches!(v, Value::Data | Value::Text(_) | Value::None)
}
fn modules(v: &Value) -> bool {
    matches!(v, Value::Module(_))
}
fn identity(v: &Value) -> bool {
    data(v) || modules(v) || matches!(v, Value::Sys)
}
fn text(v: &Values) -> Option<&str> {
    if let [Value::Text(s)] = v.as_slice() {
        Some(s)
    } else {
        None
    }
}
fn string(v: &Operand) -> Option<&str> {
    if let Operand::Const(Constant::Str(s)) = v {
        Some(s)
    } else {
        None
    }
}
fn protocol(key: &str) -> bool {
    matches!(
        key,
        "__name__"
            | "__package__"
            | "__file__"
            | "__spec__"
            | "__loader__"
            | "__cached__"
            | "__path__"
            | "__dict__"
            | "__class__"
            | "__all__"
            | "__getattr__"
            | "__getattribute__"
            | "__setattr__"
            | "__delattr__"
            | "__dir__"
            | "__builtins__"
            | "__annotations__"
            | "__doc__"
            | "__repr__"
            | "__new__"
            | "__init__"
    )
}
fn merge(target: &mut Values, values: Values) -> Proof<bool> {
    let mut change = false;
    for v in values {
        if !target.contains(&v) {
            if target.len() == 64 {
                return Err("闭合值预算");
            }
            target.push(v);
            change = true;
        }
    }
    Ok(change)
}
fn without_null(mut facts: Values) -> Values {
    facts.retain(|v| *v != Value::Null);
    facts
}

struct Check<'a> {
    p: &'a LinkedProgram,
    names: HashMap<&'a str, ModuleId>,
    exports: HashMap<GlobalId, (ModuleId, &'a str)>,
    flags: HashMap<GlobalId, ModuleId>,
    owners: HashMap<FnId, ModuleId>,
    globals: HashMap<GlobalId, Values>,
    locals: HashMap<(FnId, LocalId), Values>,
    metadata_writes: HashSet<GlobalId>,
    metadata_resets: HashSet<GlobalId>,
    changed: bool,
    strict: bool,
}

impl Check<'_> {
    fn operand(&self, f: FnId, o: &Operand) -> Proof<Values> {
        Ok(match o {
            Operand::Const(Constant::Null) => one(Value::Null),
            Operand::Const(Constant::None) => one(Value::None),
            Operand::Const(Constant::Str(s)) => one(Value::Text(s.clone())),
            Operand::Const(_) => one(Value::Data),
            Operand::Local(l) => self.locals.get(&(f, *l)).cloned().unwrap_or_default(),
            Operand::Global(g) => {
                if let GlobalStorage::CodeSource { entry, .. } = &self.p.globals[*g].storage {
                    one(Value::Code(*entry))
                } else {
                    self.globals.get(g).cloned().unwrap_or_default()
                }
            }
            Operand::Array(_) => return Err("数组不能作为任意值逃逸"),
        })
    }

    fn args(&self, f: FnId, args: &[Operand]) -> Proof<Vec<Values>> {
        args.iter().map(|o| self.operand(f, o)).collect()
    }

    fn complete(&self, facts: &Values) -> Proof<()> {
        if self.strict && facts.is_empty() {
            Err("值尚未闭合")
        } else {
            Ok(())
        }
    }

    fn store(&mut self, g: GlobalId, v: Values) -> Proof<()> {
        self.complete(&v)?;
        self.changed |= merge(self.globals.entry(g).or_default(), v)?;
        Ok(())
    }

    fn real_module(&self, name: &str) -> Proof<ModuleId> {
        self.names
            .get(name)
            .copied()
            .ok_or("模块没有实际普通源码身份")
    }

    fn slot(&self, owner: ModuleId, key: &str) -> Option<GlobalId> {
        self.p.modules[owner]
            .exports
            .iter()
            .find(|e| e.name == key)
            .map(|e| e.value)
    }

    fn attr(&self, owner: ModuleId, key: &str) -> Proof<Values> {
        if protocol(key) {
            return Err("模块协议对象不能读入发布域");
        }
        let mut facts = Vec::new();
        let field = self.slot(owner, key);
        if let Some(g) = field {
            merge(
                &mut facts,
                without_null(self.globals.get(&g).cloned().unwrap_or_default()),
            )?;
        }
        let child = format!("{}.{}", self.p.modules[owner].name, key);
        let child = self.names.get(child.as_str()).copied();
        if self.p.modules[owner].is_package
            && let Some(child) = child
        {
            merge(&mut facts, one(Value::Module(child)))?;
        } else if field.is_none() {
            return Err("属性无实际导出槽或子模块");
        }
        Ok(facts)
    }

    fn get_attr(&self, receivers: &Values, key: &str) -> Proof<Values> {
        let mut values = Vec::new();
        for receiver in receivers {
            let found = match receiver {
                Value::Module(owner) => self.attr(*owner, key)?,
                Value::Sys if key == "modules" => one(Value::Registry),
                _ => return Err("属性接收者没有闭合模块身份"),
            };
            merge(&mut values, found)?;
        }
        Ok(values)
    }

    // 真实文件入口可有 CP 脚本初值 None；不是任意槽或一般 Data 的许可。
    fn entry_package(&self, f: FnId, owner: ModuleId, global: GlobalId) -> bool {
        let module = &self.p.modules[owner];
        if owner != self.p.entry
            || module.init != f
            || module.name != "__main__"
            || !module.package.is_empty()
            || self.slot(owner, "__package__") != Some(global)
        {
            return false;
        }
        let Some(name_global) = self.slot(owner, "__name__") else {
            return false;
        };
        let mut sources = self.p.globals.iter().filter_map(|(_, g)| match &g.storage {
            GlobalStorage::CodeSource {
                entry,
                legacy_entry,
                ..
            } if *entry == f => Some(legacy_entry),
            _ => None,
        });
        matches!(sources.next(), Some(Some(entry)) if entry.initial_name=="__main__" && entry.name_global == name_global)
            && sources.next().is_none()
    }

    fn entry_none(&self, f: FnId, value: &Operand) -> bool {
        let Operand::Local(local) = value else {
            return false;
        };
        let body = &self.p.functions[f].body;
        let mut writes = body.blocks.iter().flat_map(|(b, block)| {
            block.stmts.iter().filter_map(move |s| match s {
                Statement::Assign { dest, value } if dest == local => Some((b, value)),
                _ => None,
            })
        });
        matches!(writes.next(), Some((block,Rvalue::Call { callee:Callee::Runtime(RuntimeFn::DynNone), args })) if block==body.entry && args.is_empty())
            && writes.next().is_none()
    }

    fn runtime(&mut self, f: FnId, op: RuntimeFn, a: &[Operand]) -> Proof<Values> {
        let owner = self.owners[&f];
        let module = &self.p.modules[owner];
        let unit = || one(Value::Unit);
        // 真实常量导入及有限站点收据是独立链接合同，不把任意动态名称降成这里的权限。
        match (op, a) {
            (RuntimeFn::ImportModule, [name]) => {
                let name = string(name).ok_or("动态模块名")?;
                return Ok(if let Some(id) = self.names.get(name) {
                    one(Value::Module(*id))
                } else if name == "sys" {
                    one(Value::Sys)
                } else {
                    return Err("模块不是实际闭合源码或只读系统缓存协议");
                });
            }
            (RuntimeFn::ImportAttr, [name, key]) => {
                return self.attr(
                    self.real_module(string(name).ok_or("动态模块名")?)?,
                    string(key).ok_or("动态属性名")?,
                );
            }
            (
                RuntimeFn::PrepareHardRelativeFromList,
                [
                    caller,
                    raw,
                    Operand::Const(Constant::I64(level)),
                    Operand::Array(members),
                    table,
                ],
            ) => {
                if string(caller) != Some(module.name.as_str())
                    || !self.p.hard_named_sources.contains(&module.name)
                {
                    return Err("真实相对调用者");
                }
                let raw = string(raw).ok_or("动态相对名")?;
                let level = u32::try_from(*level).map_err(|_| "相对层级")?;
                if level == 0 {
                    return Err("相对层级");
                }
                let lexical = ryupy_hir::imports::absolute_module(
                    (!raw.is_empty()).then_some(raw),
                    level,
                    &module.package,
                )
                .ok_or("相对来源")?;
                let target = self.real_module(&lexical)?;
                if !self.p.hard_named_sources.contains(&lexical)
                    || !string(table)
                        .ok_or("相对目标表")?
                        .lines()
                        .any(|row| row.split('\t').next() == Some(lexical.as_str()))
                {
                    return Err("实际相对目标未签发");
                }
                let names = members
                    .iter()
                    .map(|m| {
                        string(m)
                            .map(str::to_owned)
                            .filter(|k| !protocol(k))
                            .ok_or("相对成员")
                    })
                    .collect::<Proof<Vec<_>>>()?;
                return Ok(one(Value::Receipt(target, names)));
            }
            (
                RuntimeFn::ImportFlowStar,
                [
                    caller,
                    source,
                    package,
                    Operand::Const(Constant::Bool(false)),
                    Operand::Array(keys),
                ],
            ) => {
                if string(caller) != Some(module.name.as_str()) || string(package) != Some("") {
                    return Err("非普通绝对站点");
                }
                let source = self.real_module(string(source).ok_or("动态星号源")?)?;
                if source == owner {
                    return Err("来源回入");
                }
                let mut pending = false;
                for key in keys {
                    let key = string(key).ok_or("动态导出键")?;
                    let values = self.attr(source, key)?;
                    if values.iter().any(|v| !data(v)) {
                        return Err("公开发布对象外逃");
                    }
                    pending |= values.is_empty();
                    self.store(self.slot(owner, key).ok_or("接收槽缺失")?, values)?;
                }
                return Ok(if pending { Vec::new() } else { unit() });
            }
            (RuntimeFn::OpenFlowStar, [caller]) if string(caller) == Some(module.name.as_str()) => {
                return Ok(unit());
            }
            (RuntimeFn::RecordFlowStar, [caller, key])
                if string(caller) == Some(module.name.as_str())
                    && string(key)
                        .is_some_and(|k| !protocol(k) && self.slot(owner, k).is_some()) =>
            {
                return Ok(unit());
            }
            (RuntimeFn::ModuleFile, [name]) if string(name) == Some(module.name.as_str()) => {
                return Ok(one(Value::Metadata(owner, "__file__".into())));
            }
            (RuntimeFn::ModuleMetadata, [name, key])
                if string(name) == Some(module.name.as_str())
                    && matches!(
                        string(key),
                        Some("__spec__" | "__loader__" | "__cached__" | "__path__")
                    ) =>
            {
                return Ok(one(Value::Metadata(owner, string(key).unwrap().into())));
            }
            (RuntimeFn::TypeObject, [name])
                if string(name)
                    .is_some_and(|n| !n.contains('.') && EXCEPTION_TYPE_NAMES.contains(&n)) =>
            {
                return Ok(one(Value::ExceptionType));
            }
            (RuntimeFn::DynNone, []) => return Ok(one(Value::None)),
            (RuntimeFn::PrintTarget, []) => return Ok(one(Value::Output)),
            (
                RuntimeFn::DynBuiltin,
                [
                    builtin,
                    Operand::Array(pos),
                    Operand::Array(kw),
                    Operand::Array(vals),
                ],
            ) if string(builtin) == Some("hasattr")
                && pos.len() == 2
                && kw.is_empty()
                && vals.is_empty() =>
            {
                let p = self.args(f, pos)?;
                if p.iter().any(Vec::is_empty) {
                    return Ok(Vec::new());
                }
                if p[0].iter().all(modules) && text(&p[1]).is_some_and(|k| !protocol(k)) {
                    return Ok(one(Value::Data));
                }
                return Err("hasattr接收者未证明");
            }
            (RuntimeFn::LoadName | RuntimeFn::LoadChecked, [Operand::Global(g), name]) => {
                if let Some((owner, key)) = self.exports.get(g)
                    && protocol(key)
                    && !(*key == "__package__"
                        && string(name) == Some("__package__")
                        && self.entry_package(f, *owner, *g))
                {
                    return Err("模块元数据读外逃");
                }
            }
            _ => {}
        }
        let v = self.args(f, a)?;
        if v.iter().any(Vec::is_empty) {
            return Ok(Vec::new());
        }
        let data_only = |v: &Values| v.iter().all(data);
        let identity_only = |v: &Values| v.iter().all(identity);
        match (op, v.as_slice()) {
            (RuntimeFn::LoadName | RuntimeFn::LoadChecked, [x, k]) if text(k).is_some() => {
                Ok(without_null(x.clone()))
            }
            (RuntimeFn::ReadHardNamedFromList, [receipt, key]) => {
                let key = text(key).ok_or("动态相对成员")?;
                let mut out = Vec::new();
                for v in receipt {
                    let Value::Receipt(target, names) = v else {
                        return Err("未证具名收据");
                    };
                    if !names.iter().any(|n| n == key) {
                        return Err("非收据成员");
                    }
                    merge(&mut out, self.attr(*target, key)?)?;
                }
                Ok(out)
            }
            (RuntimeFn::DynGetAttr, [r, k]) => self.get_attr(r, text(k).ok_or("动态属性键")?),
            (RuntimeFn::SetAttr, [r, k, data_values]) if data_only(data_values) => {
                let key = text(k)
                    .filter(|k| !protocol(k))
                    .ok_or("元数据或动态属性写入")?;
                for r in r {
                    let Value::Module(target) = r else {
                        return Err("属性写目标无普通模块身份");
                    };
                    self.store(
                        self.slot(*target, key).ok_or("属性写无实际公开槽")?,
                        data_values.clone(),
                    )?;
                }
                Ok(unit())
            }
            (RuntimeFn::GetItem, [r, k]) if r == &[Value::Registry] => Ok(one(Value::Module(
                self.real_module(text(k).ok_or("动态缓存键")?)?,
            ))),
            (RuntimeFn::Contains, [r, k]) if r == &[Value::Registry] && text(k).is_some() => {
                Ok(one(Value::Data))
            }
            (RuntimeFn::IsSame, [a, b]) if identity_only(a) && identity_only(b) => {
                Ok(one(Value::Data))
            }
            (RuntimeFn::DynRichCompareValue, [op, a, b])
                if data_only(op) && data_only(a) && data_only(b) =>
            {
                Ok(one(Value::Data))
            }
            (RuntimeFn::DynTruthy, [a]) if data_only(a) => Ok(one(Value::Data)),
            (RuntimeFn::ModuleExecutionSourceWithCode, [code, null])
                if code == &[Value::Code(f)] && null == &[Value::Null] =>
            {
                Ok(one(Value::Origin))
            }
            (RuntimeFn::TracePushWithOrigin, [file, name, origin])
                if text(file).is_some() && text(name).is_some() && origin == &[Value::Origin] =>
            {
                Ok(one(Value::Depth))
            }
            (RuntimeFn::TracePopTo, [depth]) if depth == &[Value::Depth] => Ok(unit()),
            (RuntimeFn::TracebackReceive, [error, depth])
                if error == &[Value::Error] && depth == &[Value::Depth] =>
            {
                Ok(unit())
            }
            (RuntimeFn::RaisePrepareExplicit, [error]) if error == &[Value::Error] => {
                Ok(error.clone())
            }
            (RuntimeFn::HandlerEnter | RuntimeFn::HandlerEnterGuard, [error])
                if error
                    .iter()
                    .all(|v| matches!(v, Value::Error | Value::None)) =>
            {
                Ok(one(Value::Handler))
            }
            (RuntimeFn::HandlerLeave, [ctx])
                if ctx
                    .iter()
                    .all(|v| matches!(v, Value::Handler | Value::Null)) =>
            {
                Ok(unit())
            }
            (RuntimeFn::WriteObject | RuntimeFn::WriteStr, [output, value])
                if output == &[Value::Output] && data_only(value) =>
            {
                Ok(unit())
            }
            (RuntimeFn::WriteSep | RuntimeFn::WriteNewline, [output])
                if output == &[Value::Output] =>
            {
                Ok(unit())
            }
            _ => Err("未证实际Runtime effect"),
        }
    }

    fn eval(&mut self, f: FnId, r: &Rvalue) -> Proof<Values> {
        match r {
            Rvalue::Use(o) | Rvalue::Box { value: o, .. } => self.operand(f, o),
            Rvalue::Call {
                callee: Callee::Runtime(op),
                args,
            } => self.runtime(f, *op, args),
            Rvalue::CallWithArgs {
                callee: RuntimeFn::MakeList,
                prefix,
                args,
            } if prefix.is_empty() => {
                let v = self.args(f, args)?;
                if v.iter().any(Vec::is_empty) {
                    return Ok(Vec::new());
                }
                if v.iter().all(|v| v.iter().all(data)) {
                    Ok(one(Value::Data))
                } else {
                    Err("对象逃入容器")
                }
            }
            Rvalue::DynCallValue { callee, args } => {
                let target = self.operand(f, callee)?;
                let args = self.args(f, args)?;
                if target.is_empty() || args.iter().any(Vec::is_empty) {
                    return Ok(Vec::new());
                }
                if target == [Value::ExceptionType] && args.iter().all(|v| v.iter().all(data)) {
                    Ok(one(Value::Error))
                } else {
                    Err("不透明callable或对象逃逸")
                }
            }
            Rvalue::Binary { op: _, lhs, rhs }
            | Rvalue::DynBinary {
                op: _,
                lhs,
                rhs,
                inplace: false,
            } => {
                let a = self.operand(f, lhs)?;
                let b = self.operand(f, rhs)?;
                if a.is_empty() || b.is_empty() {
                    return Ok(Vec::new());
                }
                if matches!(
                    r,
                    Rvalue::Binary {
                        op: ryupy_mir::BinOp::Add,
                        ..
                    }
                ) && a == [Value::Depth]
                    && matches!(rhs, Operand::Const(Constant::I64(1)))
                {
                    return Ok(one(Value::Depth));
                }
                if a.iter().all(data) && b.iter().all(data) {
                    Ok(one(Value::Data))
                } else {
                    Err("非封闭值运算")
                }
            }
            Rvalue::CatchException => Ok(one(Value::Error)),
            _ => Err("未证实际MIR effect"),
        }
    }

    fn step(&mut self, f: FnId, s: &Statement) -> Proof<()> {
        let owner = self.owners[&f];
        match s {
            Statement::Line(_) => {}
            Statement::Assign { dest, value } => {
                let x = self.eval(f, value)?;
                self.complete(&x)?;
                self.changed |= merge(self.locals.entry((f, *dest)).or_default(), x)?;
            }
            Statement::Eval(value) => {
                let x = self.eval(f, value)?;
                self.complete(&x)?;
                if !x.is_empty() && x != [Value::Unit] {
                    return Err("未证副作用结果");
                }
            }
            Statement::SetGlobal { dest, value } => {
                let v = self.operand(f, value)?;
                if let Some(&(m, key)) = self.exports.get(dest) {
                    if m != owner {
                        return Err("跨模块静态槽写");
                    }
                    if protocol(key) {
                        if matches!(value, Operand::Const(Constant::Null)) {
                            if self.strict && !self.metadata_resets.insert(*dest) {
                                return Err("重复模块协议重置");
                            }
                        } else {
                            let expected = match key {
                                "__name__" => Value::Text(self.p.modules[m].name.clone()),
                                "__package__"
                                    if self.entry_package(f, m, *dest)
                                        && self.entry_none(f, value) =>
                                {
                                    Value::None
                                }
                                "__package__" => Value::Text(self.p.modules[m].package.clone()),
                                "__file__" | "__spec__" | "__loader__" | "__cached__"
                                | "__path__" => Value::Metadata(m, key.into()),
                                _ => return Err("额外模块协议存储"),
                            };
                            if v.iter().any(|v| v != &expected)
                                || (self.strict && !self.metadata_writes.insert(*dest))
                            {
                                return Err("非初始模块协议写");
                            }
                        }
                    } else if !v.iter().all(|v| identity(v) || *v == Value::Null) {
                        return Err("模块/元数据值逃逸");
                    }
                } else if self.flags.get(dest) != Some(&owner) || !v.iter().all(data) {
                    return Err("未证全局存储");
                }
                self.store(*dest, v)?;
            }
            _ => return Err("未证存储effect"),
        }
        Ok(())
    }

    fn terminal(&self, f: FnId, t: &Terminator) -> Proof<()> {
        match t {
            Terminator::Branch { cond, .. } => {
                let v = self.operand(f, cond)?;
                self.complete(&v)?;
                if !v.iter().all(data) {
                    return Err("未知真值");
                }
            }
            Terminator::Raise {
                value: Some(v),
                cause: None,
            } => {
                let v = self.operand(f, v)?;
                self.complete(&v)?;
                if v != [Value::Error] {
                    return Err("未知异常值");
                }
            }
            Terminator::Goto(_) | Terminator::Return(None) | Terminator::Unreachable => {}
            _ => return Err("未证终结/逃逸"),
        }
        Ok(())
    }
}

pub(crate) fn verify(p: &LinkedProgram) -> Result<(), String> {
    if !p.classes.is_empty()
        || p.external_provider.is_some()
        || !p.candidate_modules.is_empty()
        || p.source_fn_ranges.len() != p.modules.iter().count()
        || p.functions.iter().count() != p.modules.iter().count()
    {
        return Err("限定叶子尚无非普通入口函数效果证明".into());
    }
    let mut check = Check {
        p,
        names: HashMap::new(),
        exports: HashMap::new(),
        flags: HashMap::new(),
        owners: HashMap::new(),
        globals: HashMap::new(),
        locals: HashMap::new(),
        metadata_writes: HashSet::new(),
        metadata_resets: HashSet::new(),
        changed: false,
        strict: false,
    };
    for (i, (id, m)) in p.modules.iter().enumerate() {
        if m.execution != ModuleExecutionKind::LegacySingleton
            || p.source_fn_ranges[i] != (i..i + 1)
            || p.functions.iter().nth(i).map(|(f, _)| f) != Some(m.init)
            || check.names.insert(&m.name, id).is_some()
            || check.owners.insert(m.init, id).is_some()
        {
            return Err("真实普通模块入口身份".into());
        }
        for e in &m.exports {
            if check.exports.insert(e.value, (id, &e.name)).is_some() {
                return Err("重复导出槽".into());
            }
            if let ExportGuard::BoundFlag(g) = &e.guard {
                if check.flags.insert(*g, id).is_some() {
                    return Err("重复绑定标志".into());
                }
            }
        }
    }
    // 此域没有任意方法调用；在求解前保留真实已发射的不透明调用证据，
    // 而不是让它被更早的其他未证值掩盖。
    for (f, fun) in p.functions.iter() {
        for (_, block) in fun.body.blocks.iter() {
            for stmt in &block.stmts {
                if matches!(
                    stmt,
                    Statement::Assign {
                        value: Rvalue::DynCallMethod { .. },
                        ..
                    } | Statement::Eval(Rvalue::DynCallMethod { .. })
                ) {
                    return Err(format!(
                        "{}: 未证不透明方法调用 ({stmt:?})",
                        p.modules[check.owners[&f]].name
                    ));
                }
            }
        }
    }
    let size: usize = p
        .functions
        .iter()
        .map(|(_, f)| {
            f.body
                .blocks
                .iter()
                .map(|(_, b)| b.stmts.len())
                .sum::<usize>()
        })
        .sum();
    if size > 20000 {
        return Err("限定效果预算".into());
    }
    for _ in 0..128 {
        check.changed = false;
        for (f, fun) in p.functions.iter() {
            if !fun.params.is_empty() || fun.core != FunctionCore::Ordinary {
                return Err("非普通入口".into());
            }
            for (_, b) in fun.body.blocks.iter() {
                for s in &b.stmts {
                    check.step(f, s).map_err(|e| {
                        format!("{}: {e} ({s:?})", p.modules[check.owners[&f]].name)
                    })?;
                }
            }
        }
        if !check.changed {
            check.strict = true;
            for (f, fun) in p.functions.iter() {
                for (_, b) in fun.body.blocks.iter() {
                    for s in &b.stmts {
                        check.step(f, s)?;
                    }
                    check
                        .terminal(f, &b.terminator)
                        .map_err(|e| format!("{}: {e}", p.modules[check.owners[&f]].name))?;
                }
            }
            if check.changed {
                return Err("终验仍有未知值".into());
            }
            if check.exports.iter().any(|(g, (_, key))| {
                protocol(key)
                    && (!check.metadata_writes.contains(g) || !check.metadata_resets.contains(g))
            }) {
                return Err("实际模块协议前言不完整".into());
            }
            return Ok(());
        }
    }
    Err("限定效果求解未收敛".into())
}
