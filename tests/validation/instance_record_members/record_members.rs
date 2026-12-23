//! 真实声明与生成指令逐项配对；使用同一个前后链接校验，不能用同名签名替代。
use crate::*;
use la_arena::Arena;
use rustc_hash::FxHashMap;
type Member = (FnId, String, String, bool, u32);

pub(super) fn issue(hir: &ryupy_hir::Module, map: &FxHashMap<ryupy_hir::FuncId, FnId>) -> Vec<Member> {
    if !hir.info.instance_capabilities.package_globals { return vec![]; }
    let mut result = Vec::new();
    for c in &hir.top_classes {
        let class = &hir.classes[*c];
        if !class.has_annotations { continue; }
        for item in &class.body {
            if let ryupy_hir::ClassItemKind::Method {func, decorators, ..} = &item.kind
                && let Some(d) = &hir.functions[*func].definition
            {
                result.push((map[func],class.name.to_string(),hir.functions[*func].name.to_string(),
                    !decorators.is_empty(),d.firstlineno));
            }
        }
    }
    result
}
pub(super) fn validate(functions: &Arena<Function>, init: FnId, members: &[FnId], expected: &[Member], errors: &mut Vec<String>) {
    let Some((_, f)) = functions.iter().find(|(id, _)| *id == init) else { return; };
    let mut found = 0;
    for (_, block) in f.body.blocks.iter() {
        for (i, stmt) in block.stmts.iter().enumerate() {
            if !matches!(stmt, Statement::Eval(Rvalue::Call {callee: Callee::Runtime(RuntimeFn::InstanceRecordMember), ..})) {continue;}
            if !expected.get(found).is_some_and(|e| members.contains(&e.0)
                && functions.iter().any(|(id, target)| id==e.0 && target.signature_global.is_some()
                    && target.module_state_source==Some(InstanceStateSource::FunctionParameter)
                    && target.instance_capabilities==f.instance_capabilities
                    && target.definition.as_ref().is_some_and(|d| d.firstlineno==e.4 && d.lexical_qualname==format!("{}.{}",e.1,e.2)))
                && verify(f, &block.stmts, i, e))
            {errors.push("记录成员与原声明、私壳、装饰器或方法身份不一致".into());}
            found+=1;
        }
    }
    if expected.len()!=found {errors.push("记录成员数与签发清单不一致".into());}
}

fn verify(f:&Function, stmts:&[Statement], i:usize, e:&Member) -> bool {
    let Statement::Eval(Rvalue::Call {args, ..}) = &stmts[i] else {return false;};
    let [Operand::Local(frame),Operand::Const(Constant::Str(key)),Operand::Local(raw),decorator,
        Operand::Const(Constant::I64(role)),Operand::Const(Constant::I64(line))]=args.as_slice() else {return false;};
    if *key!=e.2 || *line!=i64::from(e.4) || *role!=i64::from(e.3) {return false;}
    let [prior @ ..,
        Statement::Assign {dest:md,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::InstanceDefinitionModule), args:ma}},
        Statement::Assign {dest:fc,value:Rvalue::Call{callee:Callee::Runtime(RuntimeFn::InstanceCaptureDefinitionContext), args:ca}},
        Statement::Assign {dest:fn_val,value:Rvalue::MakeFunction{func,instance_context:Some(Operand::Local(captured)),env,defaults}},
        Statement::Eval(Rvalue::Call {callee:Callee::Runtime(RuntimeFn::FunctionModule),args:set})] = &stmts[..i] else {return false;};
    let [Operand::Local(context)]=ma.as_slice() else {return false;};
    if raw!=fn_val || captured!=fc || *func!=e.0 || !env.is_empty()
        || !matches!(defaults.as_slice(),[Operand::Const(Constant::Null)])
        || !matches!(ca.as_slice(),[Operand::Local(c)] if c==context)
        || !matches!(set.as_slice(),[Operand::Local(m),Operand::Local(v)] if m==raw && v==md) {return false;}
    if e.3 {
        if !matches!((prior.last(), decorator), (Some(Statement::Assign {dest,value:Rvalue::Call{
            callee:Callee::Runtime(RuntimeFn::InstanceLoadName),args}}),Operand::Local(d))
            if d==dest && matches!(args.as_slice(), [Operand::Local(c),Operand::Const(Constant::Str(n))] if c==context && n=="property"))
            {return false;}
    } else if !matches!(decorator, Operand::Const(Constant::Null)) {return false;}
    let Some(pos)=prior.iter().rposition(|s| matches!(s, Statement::Assign {value:Rvalue::Call{
        callee:Callee::Runtime(RuntimeFn::InstanceRecordPrepare),..},..})) else {return false;};
    if !matches!(&prior[pos],Statement::Assign{dest,value:Rvalue::Call{args,..}}
        if dest==frame && matches!(args.as_slice(),[Operand::Const(Constant::Str(n)),_,Operand::Local(c),_] if *n==e.1 && c==context))
        || !crate::validate_instance_module::valid_record_site(f,&prior[..pos],&prior[pos]) {return false;}
    let Some(after)=stmts[i+1..].iter().position(|s| matches!(s, Statement::Assign{value:Rvalue::Call{
        callee:Callee::Runtime(RuntimeFn::LexicalClassFinish),..},..})) else {return false;};
    matches!(&stmts[i+1+after..], [Statement::Assign{dest,value:Rvalue::Call{args,..}},
        Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::InstanceStoreName),args:write}),..]
        if matches!(args.as_slice(), [Operand::Local(shell)] if shell==frame)
        && matches!(write.as_slice(), [Operand::Local(state),Operand::Const(Constant::Str(name)),Operand::Local(cls)] if Some(*state)==f.module_state && name==&e.1 && cls==dest))
}
