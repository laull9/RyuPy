//! 语句、终结符及操作数的穷尽结构编码。
use super::*;
/// 报告内部的不透明等值编号，不输出原始文本或文本摘要。
/// UTF-32 使用独立编号域；编号不能授予绑定能力。
#[derive(Default)]
pub(super) struct Encoder<'a> {
    pub(super) strings: HashMap<&'a str, u32>,
    pub(super) unicode: HashMap<&'a [u32], u32>,
    pub(super) operands: usize,
}
impl<'a> Encoder<'a> {
    pub(super) fn string(&mut self, value: &'a str) -> Result<u32> {
        if let Some(id) = self.strings.get(value) {
            return Ok(*id);
        }
        ensure!(self.strings.len() < MAX_RECORDS, "too many opaque text labels");
        let id = self.strings.len() as u32;
        self.strings.insert(value, id);
        Ok(id)
    }
    fn unicode(&mut self, value: &'a [u32]) -> Result<u32> {
        if let Some(id) = self.unicode.get(value) {
            return Ok(*id);
        }
        ensure!(self.unicode.len() < MAX_RECORDS, "too many opaque unicode labels");
        let id = self.unicode.len() as u32;
        self.unicode.insert(value, id);
        Ok(id)
    }
    pub(super) fn names(&mut self, values: &'a [String]) -> Result<Vec<u32>> {
        bounded(values.len())?;
        values.iter().map(|v| self.string(v)).collect()
    }
    pub(super) fn maybe_names(&mut self, values: Option<&'a [String]>) -> Result<Option<Vec<u32>>> {
        values.map(|v| self.names(v)).transpose()
    }
    fn operand(&mut self, o: &'a Operand, depth: usize) -> Result<Value> {
        ensure!(depth < MAX_DEPTH && self.operands < MAX_OPERANDS,
            "linked MIR diagnostic operand depth/count exceeds bound");
        self.operands += 1;
        Ok(match o {
            Operand::Local(x) => json!(["local", id!(*x)]),
            Operand::Global(x) => json!(["global", id!(*x)]),
            Operand::Array(items) => json!(["array", self.operands(items, depth+1)?]),
            Operand::Const(c) => match c {
                Constant::I64(x) => json!(["i64", x.to_string()]),
                Constant::F64(x) => json!(["f64_bits", format!("{:016x}", x.to_bits())]),
                Constant::Bool(x) => json!(["bool", x]),
                Constant::Str(x) => json!(["redacted_str", self.string(x)?]),
                Constant::Unicode(x) => json!(["redacted_unicode", self.unicode(x)?]),
                Constant::BigInt(x) => json!(["redacted_bigint", self.string(x)?]),
                Constant::Null => json!(["null"]),
                Constant::None => json!(["none"]),
            },
        })
    }
    fn operands(&mut self, values: &'a [Operand], depth: usize) -> Result<Vec<Value>> {
        bounded(values.len())?;
        values.iter().map(|v| self.operand(v, depth)).collect()
    }
    pub(super) fn one(&mut self, value: &'a Operand) -> Result<Value> {
        self.operand(value, 0)
    }
    fn maybe(&mut self, value: Option<&'a Operand>) -> Result<Option<Value>> {
        value.map(|v|self.one(v)).transpose()
    }
    fn rvalue(&mut self, r: &'a Rvalue) -> Result<Value> {
        // 穷尽角色并保持原操作数；不得把Rvalue的Debug直接输出。
        Ok(match r {
            Rvalue::MakeStateGenerator { resume, sum_resume, payload, initial_pc, origin } =>
                json!({"op":"MakeStateGenerator","resume":id!(*resume),"sum_resume":oid!(*sum_resume),"payload":self.one(payload)?,"initial_pc":initial_pc.to_string(),"origin":self.maybe(origin.as_ref())?}),
            Rvalue::GeneratorDelegateStep {delegate} => json!({"op":"GeneratorDelegateStep","delegate":self.one(delegate)?}),
            Rvalue::MakeGenerator {resume,frame,origin} => json!({"op":"MakeGenerator","resume":id!(*resume),"frame":self.operands(frame,0)?,"origin":self.maybe(origin.as_ref())?}),
            Rvalue::Use(v) => json!({"op":"Use","value":self.one(v)?}),
            Rvalue::Binary {op,lhs,rhs} => json!({"op":"Binary","operator":format!("{op:?}"),"lhs":self.one(lhs)?,"rhs":self.one(rhs)?}),
            Rvalue::Unary {op,operand} => json!({"op":"Unary","operator":format!("{op:?}"),"operand":self.one(operand)?}),
            Rvalue::Cast {kind,operand} => json!({"op":"Cast","kind":format!("{kind:?}"),"operand":self.one(operand)?}),
            Rvalue::Call {callee,args} => json!({"op":"Call","callee":match callee { Callee::Fn(f)=>json!(["fn",id!(*f)]), Callee::Runtime(r)=>json!(["runtime",format!("{r:?}")])},"args":self.operands(args,0)?}),
            Rvalue::NewObject {class,args} => json!({"op":"NewObject","class":id!(*class),"args":self.operands(args,0)?}),
            Rvalue::GetField {obj,field} => json!({"op":"GetField","obj":self.one(obj)?,"field":field}),
            Rvalue::Box {value,from} => json!({"op":"Box","value":self.one(value)?,"from":ty(from)}),
            Rvalue::Unbox {value,to} => json!({"op":"Unbox","value":self.one(value)?,"to":ty(to)}),
            Rvalue::IsVector128Supported => json!({"op":"IsVector128Supported"}),
            Rvalue::VectorPackF64 {low,high} => json!({"op":"VectorPackF64","low":self.one(low)?,"high":self.one(high)?}),
            Rvalue::VectorBinaryF64 {op,lhs,rhs} => json!({"op":"VectorBinaryF64","operator":format!("{op:?}"),"lhs":self.one(lhs)?,"rhs":self.one(rhs)?}),
            Rvalue::VectorLaneF64 {value,lane} => json!({"op":"VectorLaneF64","value":self.one(value)?,"lane":lane}),
            Rvalue::IsBoxedF64 {value} => json!({"op":"IsBoxedF64","value":self.one(value)?}),
            Rvalue::UnboxExactF64 {value} => json!({"op":"UnboxExactF64","value":self.one(value)?}),
            Rvalue::IsBoxedI64 {value} => json!({"op":"IsBoxedI64","value":self.one(value)?}),
            Rvalue::UnboxExactI64 {value} => json!({"op":"UnboxExactI64","value":self.one(value)?}),
            Rvalue::DynBinary {op,lhs,rhs,inplace} => json!({"op":"DynBinary","operator":format!("{op:?}"),"lhs":self.one(lhs)?,"rhs":self.one(rhs)?,"inplace":inplace}),
            Rvalue::DynCompare {op,lhs,rhs} => json!({"op":"DynCompare","operator":format!("{op:?}"),"lhs":self.one(lhs)?,"rhs":self.one(rhs)?}),
            Rvalue::DynUnary {op,operand} => json!({"op":"DynUnary","operator":format!("{op:?}"),"operand":self.one(operand)?}),
            Rvalue::DynTruthy {value} => json!({"op":"DynTruthy","value":self.one(value)?}),
            Rvalue::CallWithArgs {callee,prefix,args} => json!({"op":"CallWithArgs","callee":format!("{callee:?}"),"prefix":self.operands(prefix,0)?,"args":self.operands(args,0)?}),
            Rvalue::InstanceZeroCall {callee,frame} => json!({"op":"InstanceZeroCall","callee":self.one(callee)?,"first_parameter":oid!(frame.first_parameter),"class":match frame.class {SuperClassSource::Missing=>json!(["Missing"]),SuperClassSource::UnsupportedFree=>json!(["UnsupportedFree"]),SuperClassSource::Lexical{environment,index}=>json!(["Lexical",id!(environment),index])}}),
            Rvalue::DynCallValue {callee,args} => json!({"op":"DynCallValue","callee":self.one(callee)?,"args":self.operands(args,0)?}),
            Rvalue::DynCallMethod {captured,obj,name,args} => json!({"op":"DynCallMethod","captured":self.maybe(captured.as_ref())?,"obj":self.one(obj)?,"name_id":self.string(name)?,"args":self.operands(args,0)?}),
            Rvalue::MakeStockThinFunction {func,module_context} => json!({"op":"MakeStockThinFunction","function":id!(*func),"module_context":self.one(module_context)?}),
            Rvalue::MakeFunction {instance_context,func,env,defaults} => json!({"op":"MakeFunction","function":id!(*func),"instance_context":self.maybe(instance_context.as_ref())?,"env":self.operands(env,0)?,"defaults":self.operands(defaults,0)?}),
            Rvalue::CatchException => json!({"op":"CatchException"}),
        })
    }
    pub(super) fn statement(&mut self, s: &'a Statement) -> Result<Value> {
        Ok(match s {
            Statement::Assign {dest,value} => json!({"op":"Assign","dest":id!(*dest),"value":self.rvalue(value)?}),
            Statement::Eval(value) => json!({"op":"Eval","value":self.rvalue(value)?}),
            Statement::SetField {obj,field,value} => json!({"op":"SetField","obj":self.one(obj)?,"field":field,"value":self.one(value)?}),
            Statement::SetGlobal {dest,value} => json!({"op":"SetGlobal","dest":id!(*dest),"value":self.one(value)?}),
            Statement::Line(line) => json!({"op":"Line","line":line}),
        })
    }
    pub(super) fn terminator(&mut self, t: &'a Terminator) -> Result<Value> {
        Ok(match t {
            Terminator::Suspend {value,resume,input,delegated} => json!({"op":"Suspend","value":self.one(value)?,"resume":id!(*resume),"input":oid!(*input),"delegated":delegated}),
            Terminator::Goto(target) => json!({"op":"Goto","target":id!(*target)}),
            Terminator::Branch {cond,then_,else_} => json!({"op":"Branch","condition":self.one(cond)?,"then":id!(*then_),"else":id!(*else_)}),
            Terminator::Return(v) => json!({"op":"Return","value":self.maybe(v.as_ref())?}),
            Terminator::Raise {value,cause} => json!({"op":"Raise","value":self.maybe(value.as_ref())?,"cause":self.maybe(cause.as_ref())?}),
            Terminator::Unreachable => json!({"op":"Unreachable"}),
        })
    }
}
