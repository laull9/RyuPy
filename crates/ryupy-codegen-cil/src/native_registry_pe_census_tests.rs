//! Test-only actual embedded-runtime metadata parser feasibility. Compare independent
//! CLR census, not a callgraph or source/absence authorization.
use dotnetdll::prelude::*;
use std::collections::BTreeMap;
#[test]
fn actual_runtime_native_registry_pe_census(){
    let Some(path)=std::env::var_os("RYUPY_RUNTIME_PE_CENSUS")else{return;};
    let bytes=std::fs::read(path).unwrap();
    let res=Resolution::parse(&bytes,ReadOptions::default()).unwrap();
    let mut methods=0;let mut bodies=0;let mut calls=0;let mut indirect=0;
    let mut native=BTreeMap::<String,usize>::new();let mut other=Vec::new();
    for (_,ty) in res.enumerate_type_definitions(){
        let mut all=ty.methods.iter().collect::<Vec<_>>();
        for p in &ty.properties{all.extend(p.getter.iter());all.extend(p.setter.iter());all.extend(p.other.iter());}
        for e in &ty.events{all.push(&e.add_listener);all.push(&e.remove_listener);all.extend(e.raise_event.iter());all.extend(e.other.iter());}
        for m in all{
            methods+=1;
            let Some(body)=&m.body else{continue;};bodies+=1;
            for (index,ins) in body.instructions.iter().enumerate(){
                let (kind,target)=match ins{
                    Instruction::Call{param0,..}=>("call",param0),
                    Instruction::CallConstrained(_,t)=>("constrained",t),
                    Instruction::CallVirtual{param0,..}=>("callvirt",param0),
                    Instruction::CallVirtualConstrained(_,t)=>("virtualconstrained",t),
                    Instruction::CallVirtualTail(t)=>("virtualtail",t),
                    Instruction::LoadMethodPointer(t)=>("ldftn",t),
                    Instruction::LoadVirtualMethodPointer{param0,..}=>("ldvirtftn",param0),
                    Instruction::LoadTokenMethod(t)=>("ldtoken",t),
                    Instruction::Jump(t)=>("jmp",t),
                    Instruction::CallIndirect{..}=>{indirect+=1;continue;}
                    _=>continue,
                };
                let user=match target{MethodSource::User(t)=>t,MethodSource::Generic(g)=>&g.base};
                match user{
                    UserMethod::Definition(id)=>{
                        let p=&res[id.parent_type()];let name=res[*id].name.as_ref();
                        if p.namespace.as_deref()==Some("RyuPy.Runtime")&&p.name=="PyModules"&&matches!(name,"RegisterNative"|"RegisterNativeLazy"){
                            let caller=format!("{}::{}",ty.name,m.name);
                            println!("RUST_PE_NATIVE_REGISTER {caller} instruction={index} {kind} target={name}");
                            if kind=="call"&&matches!(target,MethodSource::User(_)){calls+=1;*native.entry(caller).or_default()+=1;}
                            else{other.push(format!("{caller}:{kind}:{name}"));}
                        }
                    }
                    UserMethod::Reference(id)=>{
                        if matches!(res[*id].name.as_ref(),"RegisterNative"|"RegisterNativeLazy"){
                            // Conservative diagnostic: even a same-name unresolved external
                            // reference may not be treated as a proven ordinary registration.
                            other.push(format!("{}::{}:{kind}:{}",ty.name,m.name,res[*id].name));
                        }
                    }
                }
            }
        }
    }
    println!("RUST_PE_REGISTRY_COUNTS methods={methods} bodies={bodies} direct_calls={calls} indirect={indirect} other={other:?} callers={native:?}");
    assert_eq!(methods,8936);assert_eq!(bodies,8795);assert_eq!(calls,71);assert_eq!(indirect,0);assert!(other.is_empty());
    let expected=BTreeMap::from([
        ("PyModules::RegisterNative".into(),1),("PySystem::InitializeStateCore".into(),1),
        ("PyContextLib::RegisterWithTyping".into(),2),("PyErrno::Register".into(),1),
        ("PyImportlibMetadata::Register".into(),1),("PyInspectModule::Register".into(),1),
        ("PyNativeLocales::Configure".into(),1),("PyNativeModules::RegisterPrefix".into(),28),
        ("PyNativeModules::RegisterSuffix".into(),31),("PyNativeModules::RegisterBuiltins".into(),1),
        ("PyNativeModules::RegisterMath".into(),1),("PyStat::Register".into(),1),
        ("PyTextWrap::Register".into(),1)]);
    assert_eq!(native,expected);
}
