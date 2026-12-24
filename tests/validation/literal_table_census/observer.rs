// Diagnostic-only observer of the actual fully linked program and exact CLI-emitted CLR bytes.
// No IR mutation, no pass, no candidate selection affecting output.
fn observe_native_representation(linked: &ryupy_mir::LinkedProgram, assembly: &[u8]) -> Result<()> {
    use ryupy_mir::{Operand, Rvalue, Statement, Terminator, MirType, Constant, RuntimeFn};
    use std::fmt::Write as _;
    use std::io::Write as _;
    use std::collections::BTreeMap;
    let Some(dir) = std::env::var_os("RYUPY_REPR_AUDIT_DIR") else { return Ok(()); };
    let dir = std::path::PathBuf::from(dir);
    anyhow::ensure!(dir.is_dir(), "observer destination must already exist");
    ryupy_mir::source_provenance::require_linked(linked).map_err(|e| anyhow::anyhow!(e.join("\n")))?;
    #[derive(Default)]
    struct Uses { locals: Vec<usize>, arrays: Vec<usize>, opaque: bool }
    fn visit(op: &Operand, v: &mut Uses) {
        match op {
            Operand::Local(id) => v.locals.push(id.into_raw().into_u32() as usize),
            Operand::Array(a) => { v.arrays.push(a.len()); for x in a { visit(x,v); } }
            Operand::Const(_) | Operand::Global(_) => {}
        }
    }
    fn seq(a:&[Operand],v:&mut Uses) { for x in a { visit(x,v); } }
    fn opt(a:&Option<Operand>,v:&mut Uses) { if let Some(x)=a { visit(x,v); } }
    fn rv(value:&Rvalue,v:&mut Uses) {
        match value {
            Rvalue::MakeStateGenerator{payload,origin,..} => { visit(payload,v);opt(origin,v); }
            Rvalue::GeneratorDelegateStep{delegate} => visit(delegate,v),
            Rvalue::MakeGenerator{frame,origin,..} => { seq(frame,v);opt(origin,v); }
            Rvalue::Use(a) | Rvalue::Unary{operand:a,..} | Rvalue::Cast{operand:a,..} |
            Rvalue::GetField{obj:a,..} | Rvalue::Box{value:a,..} | Rvalue::Unbox{value:a,..} |
            Rvalue::VectorLaneF64{value:a,..} | Rvalue::IsBoxedF64{value:a} |
            Rvalue::UnboxExactF64{value:a} | Rvalue::IsBoxedI64{value:a} |
            Rvalue::UnboxExactI64{value:a} | Rvalue::DynUnary{operand:a,..} |
            Rvalue::DynTruthy{value:a} | Rvalue::MakeStockThinFunction{module_context:a,..} => visit(a,v),
            Rvalue::Binary{lhs:a,rhs:b,..} | Rvalue::VectorBinaryF64{lhs:a,rhs:b,..} |
            Rvalue::DynBinary{lhs:a,rhs:b,..} | Rvalue::DynCompare{lhs:a,rhs:b,..} |
            Rvalue::VectorPackF64{low:a,high:b} => {visit(a,v);visit(b,v);}
            Rvalue::Call{args,..} | Rvalue::NewObject{args,..} => seq(args,v),
            Rvalue::CallWithArgs{prefix,args,..} => {seq(prefix,v);seq(args,v);}
            Rvalue::DynCallValue{callee,args} => {visit(callee,v);seq(args,v);}
            Rvalue::DynCallMethod{captured,obj,args,..} => {opt(captured,v);visit(obj,v);seq(args,v);}
            Rvalue::MakeFunction{instance_context,env,defaults,..} => {
                opt(instance_context,v);seq(env,v);seq(defaults,v);
            }
            Rvalue::IsVector128Supported | Rvalue::CatchException => {}
            // The frame has its own operand model. No candidate authority in any such function.
            Rvalue::InstanceZeroCall{..} => v.opaque=true,
        }
    }
    fn read(st:&Statement,v:&mut Uses) {
        match st {
            Statement::Assign{value,..} | Statement::Eval(value)=>rv(value,v),
            Statement::SetField{obj,value,..}=>{visit(obj,v);visit(value,v);}
            Statement::SetGlobal{value,..}=>visit(value,v),
            Statement::Line(_)=>{}
        }
    }
    let mut out=String::new();
    let mut counts=BTreeMap::<String,usize>::new();
    fn inc(c:&mut BTreeMap<String,usize>,key:impl Into<String>) { *c.entry(key.into()).or_default()+=1; }
    writeln!(out,"LINKED modules={} functions={} classes={} ranges={:?}",linked.modules.len(),linked.functions.len(),linked.classes.len(),linked.source_fn_ranges)?;
    for (id,m) in linked.modules.iter() {
        writeln!(out,"MODULE {id:?} name={:?} file={:?} init={:?} execution={:?}",m.name,m.file,m.init,m.execution)?;
    }
    for (fid,f) in linked.functions.iter() {
        let n=fid.into_raw().into_u32() as usize;
        let owner=linked.source_fn_ranges.iter().position(|r|r.contains(&n));
        writeln!(out,"FN {fid:?} owner={owner:?} name={:?} codegen={:?} file={:?} core={:?} definition={:?} entry={:?} params={:?} ret={:?} env={:?} state={:?} regions={:?}",f.name,f.codegen_name,f.source_file,f.core,f.definition,f.body.entry,f.params,f.ret,f.env,f.module_state,f.body.regions)?;
        for (lid,l) in f.body.locals.iter() {writeln!(out,"LOCAL {lid:?} {l:?}")?;}
        let mut definitions=BTreeMap::<usize,usize>::new();
        let mut uses=BTreeMap::<usize,Vec<(usize,usize)>>::new();
        let mut opaque=false;
        let mut producers=Vec::new();
        for (bid,b) in f.body.blocks.iter() {
            let bi=bid.into_raw().into_u32() as usize;
            for (i,st) in b.stmts.iter().enumerate() {
                writeln!(out,"BB {bid:?} SITE {i}: {st:?}")?;
                let mut v=Uses::default();read(st,&mut v);opaque|=v.opaque;
                for id in v.locals {uses.entry(id).or_default().push((bi,i));}
                for len in v.arrays {inc(&mut counts,format!("operand-array-arity:{len}"));}
                if let Statement::Assign{dest,value}=st {
                    let d=dest.into_raw().into_u32() as usize;
                    *definitions.entry(d).or_default()+=1;
                    match value {
                        Rvalue::Box{from:MirType::I64,value}=> {
                            inc(&mut counts,"box-i64");
                            let exact_input=match value {
                                Operand::Local(id)=>f.body.locals[*id].ty==MirType::I64,
                                Operand::Const(Constant::I64(_))=>true,
                                _=>false
                            };
                            let kind=if matches!(value,Operand::Const(Constant::I64(_))) {"box-i64-literal"} else {"box-i64-dynamic"};
                            inc(&mut counts,kind);
                            producers.push((bid,i,*dest,kind,exact_input));
                        }
                        Rvalue::CallWithArgs{callee:RuntimeFn::MakeList|RuntimeFn::MakeTuple,..}=>{
                            inc(&mut counts,"literal-sequence");
                            producers.push((bid,i,*dest,"literal-sequence",true));
                        }
                        _=>{}
                    }
                }
                if let Statement::Assign{value,..}|Statement::Eval(value)=st {
                    match value {
                        Rvalue::CallWithArgs{callee,args,..}=>inc(&mut counts,format!("call-with-args:{callee:?}:{}",args.len())),
                        Rvalue::DynCallValue{args,..}=>inc(&mut counts,format!("dynamic-positional:{}",args.len())),
                        Rvalue::DynCallMethod{args,..}=>inc(&mut counts,format!("dynamic-method-positional:{}",args.len())),
                        Rvalue::Call{callee:ryupy_mir::Callee::Runtime(RuntimeFn::UnpackSequence),..}=>inc(&mut counts,"unpack-sequence"),
                        _=>{}
                    }
                }
            }
            let mut v=Uses::default();
            match &b.terminator {
                Terminator::Suspend{value,input,..}=>{
                    visit(value,&mut v);opaque=true;
                    if let Some(id)=input {*definitions.entry(id.into_raw().into_u32() as usize).or_default()+=1;}
                }
                Terminator::Branch{cond,..}=>visit(cond,&mut v),
                Terminator::Return(value)=>opt(value,&mut v),
                Terminator::Raise{value,cause}=>{opt(value,&mut v);opt(cause,&mut v);}
                Terminator::Goto(_) | Terminator::Unreachable=>{}
            }
            for id in v.locals {uses.entry(id).or_default().push((bi,usize::MAX));}
            for len in v.arrays {inc(&mut counts,format!("operand-array-arity:{len}"));}
            writeln!(out,"BB {bid:?} TERM {:?}",b.terminator)?;
        }
        for (bid,i,dest,kind,exact_input) in producers {
            let d=dest.into_raw().into_u32() as usize;
            let bi=bid.into_raw().into_u32() as usize;
            let all=uses.get(&d).map(Vec::as_slice).unwrap_or(&[]);
            let tmp=&f.body.locals[dest];
            let eligible=tmp.name.is_none()&&!tmp.is_cell&&tmp.ty==MirType::Dynamic&&!f.params.contains(&dest)
                &&f.env!=Some(dest)&&f.module_state!=Some(dest)&&definitions.get(&d)==Some(&1);
            let next=f.body.blocks[bid].stmts.iter().enumerate().skip(i+1).find(|(_,x)|!matches!(x,Statement::Line(_)));
            let same_single=next.as_ref().is_some_and(|(j,_)| all==[(bi,*j)]);
            let use_kind=match next {
                Some((_,Statement::Assign{value:Rvalue::Unbox{value:Operand::Local(x),to:MirType::I64},..})) if *x==dest => "exact-i64-unbox",
                Some((_,Statement::Assign{value:Rvalue::UnboxExactI64{value:Operand::Local(x)},..})) if *x==dest => "exact-i64-unbox",
                Some((_,Statement::Assign{value:Rvalue::Call{callee:ryupy_mir::Callee::Runtime(RuntimeFn::UnpackSequence),args},..}))
                    if matches!(args.first(),Some(Operand::Local(x)) if *x==dest) => "immediate-unpack",
                _=>"other/unknown"
            };
            let reason=if kind=="box-i64-literal" {"literal-pool-not-dynamic-allocation"} else if owner.is_none() {"missing-source-owner"} else if opaque {"opaque-frame-or-suspend"} else if !f.body.regions.is_empty() {"protected-control"}
                else if !eligible {"named-cell-param-or-nonunique"} else if !exact_input {"not-exact-input"}
                else if !same_single {"not-one-adjacent-use"} else if kind=="box-i64-dynamic" && use_kind=="exact-i64-unbox" {"strict-adjacent-box-unbox-shape"}
                else if kind=="literal-sequence" && use_kind=="immediate-unpack" {"adjacent-literal-unpack-shape-only"}
                else {"consumer-unknown"};
            inc(&mut counts,format!("shape:{kind}:{reason}"));
            writeln!(out,"REP_SITE {fid:?} {bid:?} {i} dest={dest:?} kind={kind} uses={all:?} shape={reason}")?;
        }
    }
    for (k,v) in counts {writeln!(out,"REP_COUNT {k}\t{v}")?;}
    std::fs::File::create_new(dir.join("linked-mir.txt"))?.write_all(out.as_bytes())?;
    std::fs::File::create_new(dir.join("emitted-actual.dll"))?.write_all(assembly)?;
    Ok(())
}
