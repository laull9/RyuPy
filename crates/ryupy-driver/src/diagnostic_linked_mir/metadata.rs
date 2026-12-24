//! 只读公开结构：全局存储及类cell的真实编号，原名字仍以不透明编号表示。
use super::*;
use super::values::Encoder;
impl<'a> Encoder<'a> {
    pub(super) fn storage(&mut self,s:&'a GlobalStorage) -> Result<Value> {
        Ok(match s {
            GlobalStorage::LegacyStatic => json!({"kind":"LegacyStatic"}),
            GlobalStorage::InstancePublic{name} => json!({"kind":"InstancePublic","name_id":self.string(name)?}),
            GlobalStorage::CodeSource{entry,functions,legacy_entry} => {
                bounded(functions.len())?;
                let legacy=if let Some(l)=legacy_entry {
                    let v=json!({"initial_name_id":self.string(&l.initial_name)?,"name_global":id!(l.name_global)});
                    #[cfg(feature="native-type-factory")]
                    let v={
                        let mut v=v;
                        bounded(l.owned_sites.len())?;
                        bounded(l.owned_calls.len())?;
                        // 实验凭据不作为诊断授权，也不输出原始载荷。
                        v["owned_site_count"]=json!(l.owned_sites.len());
                        v["owned_call_count"]=json!(l.owned_calls.len());
                        v
                    };
                    Some(v)
                } else {None};
                json!({"kind":"CodeSource","entry":id!(*entry),"functions":functions.iter().map(|f|id!(*f)).collect::<Vec<_>>(),"legacy_entry":legacy})
            }
        })
    }
    pub(super) fn class_cell(&mut self,c:Option<&'a ClassCellDefinition>) -> Result<Option<Value>> {
        let Some(c)=c else{return Ok(None)};
        bounded(c.captures.len())?;
        let lexical=if let Some(l)=&c.lexical {
            let publication=match &l.publication {
                LexicalClassPublication::Local(x)=>json!(["Local",id!(*x)]),
                LexicalClassPublication::Cell(x)=>json!(["Cell",id!(*x)]),
                LexicalClassPublication::FreeCell{cell,index}=>json!(["FreeCell",id!(*cell),index]),
                LexicalClassPublication::Global(x)=>json!(["Global",id!(*x)]),
                LexicalClassPublication::Namespace{namespace,name,lexical}=>json!(["Namespace",id!(*namespace),self.string(name)?,lexical]),
                LexicalClassPublication::InstanceName{context,name}=>json!(["InstanceName",id!(*context),self.string(name)?]),
            };
            Some(json!({"namespace":id!(l.namespace),"publication":publication}))
        } else {None};
        let captures:Vec<_>=c.captures.iter().map(|x|json!({"function":id!(x.function),"index":x.index,"source":match x.source {
            ClassCellEnvSource::Parameter=>json!(["Parameter"]),
            ClassCellEnvSource::GeneratorFrame{factory,environment,frame,slot}=>json!(["GeneratorFrame",id!(factory),id!(environment),id!(frame),slot])
        }})).collect();
        Ok(Some(json!({"lexical":lexical,"owner":id!(c.owner),"block":id!(c.block),"cell":id!(c.cell),"original_class":id!(c.original_class),"completion":id!(c.completion),"published_class":id!(c.published_class),"captures":captures})))
    }
}
