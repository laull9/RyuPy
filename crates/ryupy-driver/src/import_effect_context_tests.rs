//! Test-only observations on actual complete native source graph, with real ImportAttr/exception and callable MIR.
use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};
use sha2::{Digest, Sha256};
use std::path::PathBuf;
#[test]
fn import_effects_observation() {
    let Some(root)=std::env::var_os("RYUPY_IMPORT_EFFECTS_CASES") else {return;};
    let root=PathBuf::from(root);
    let mut dirs=std::fs::read_dir(root).unwrap().map(|p|p.unwrap().path()).collect::<Vec<_>>();
    dirs.sort();
    for case in dirs {
        if !case.is_dir() {continue;}
        let entry=case.join("main.py");assert!(entry.is_file());
        let name=case.file_name().unwrap().to_string_lossy();
        let mut source_session=crate::Session::default();
        let (sources,entry_index)=crate::modules::load_program(&mut source_session,&entry,&[]).unwrap();
        println!("EFFECT_SOURCE_CASE {name} entry={entry_index}");
        for source in &sources {
            println!("EFFECT_SOURCE {:?} {:?} hard={} candidate={} bytes={} sha={:x}",source.name,source.kind,source.hard,source.candidate,source.text.len(),Sha256::digest(source.text.as_bytes()));
        }
        let mut sess=crate::Session::default();
        match crate::compile_linked_locations(&mut sess,&entry,&[],true,None,true) {
            Ok((linked,_,_))=>{
                println!("EFFECT_LINKED {name} sources={:?} warm={:?}",linked.source_fn_ranges,linked.warm_source_pairs);
                for (id,m) in linked.modules.iter(){
                    println!("EFFECT_OWNER {:?} {:?} {:?} init={:?} provenance={:?}",id,m.name,m.execution,m.init,ryupy_mir::source_provenance::for_function(&linked.globals,m.init));
                }
                for (fid,f) in linked.functions.iter(){
                    for (bid,b) in f.body.blocks.iter(){
                        for (site,stmt) in b.stmts.iter().enumerate(){
                            let r=match stmt {Statement::Assign{value,..}|Statement::Eval(value)=>value,_=>continue};
                            let op=match r {Rvalue::Call{callee:Callee::Runtime(op),..}|Rvalue::CallWithArgs{callee:op,..}=>Some(*op),_=>None};
                            if op.is_some_and(|op|matches!(op,RuntimeFn::ImportModule|RuntimeFn::ImportAttr|RuntimeFn::ExceptionMatch|RuntimeFn::HandlerEnter|RuntimeFn::HandlerLeave|RuntimeFn::FunctionDefaults|RuntimeFn::FunctionModule|RuntimeFn::SetAttr|RuntimeFn::SetItem|RuntimeFn::CallValue|RuntimeFn::CallValueGeneric))
                                || matches!(r,Rvalue::DynCallValue{..}|Rvalue::MakeFunction{..})
                            {
                                println!("EFFECT_MIR {:?} {:?} {site} {:?}",fid,bid,stmt);
                            }
                        }
                    }
                }
            }
            Err(e)=>println!("EFFECT_LINK_REFUSED {name} {e:#} {}",sess.render_diagnostics(false)),
        }
    }
}
