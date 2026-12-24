//! 本地显式输出实际已验证链接图与同次发射PE的脱敏结构观察。
//! 该格式不能作为编译、链接、授权或运行输入。
use anyhow::{Result, ensure};
use ryupy_codegen_cil::{EmissionReport, MethodDescriptor};
use ryupy_mir::*;
use serde_json::{Value, json};
use crate::diagnostic_report::digest;
use std::collections::HashMap;
use std::io::{self, Write};

const MAX_BYTES: u64 = 128 * 1024 * 1024;
const MAX_RECORDS: usize = 2_000_000;
const MAX_OPERANDS: usize = 8_000_000;
const MAX_ARRAY: usize = 65_536;
const MAX_DEPTH: usize = 64;

macro_rules! id {
    ($x:expr) => {
        ($x).into_raw().into_u32()
    };
}
macro_rules! oid {
    ($x:expr) => {
        ($x).map(|x| id!(x))
    };
}
fn bounded(n: usize) -> Result<()> {
    ensure!(n <= MAX_ARRAY, "linked MIR diagnostic collection exceeds bound");
    Ok(())
}
fn ty(t: &MirType) -> Value {
    match t {
        MirType::Class(c) => json!(["Class", id!(*c)]),
        MirType::I64 => json!("I64"),
        MirType::F64 => json!("F64"),
        MirType::V128F64 => json!("V128F64"),
        MirType::Bool => json!("Bool"),
        MirType::Str => json!("Str"),
        MirType::Unit => json!("Unit"),
        MirType::Dynamic => json!("Dynamic"),
    }
}
fn descriptor(d: &MethodDescriptor) -> Value {
    // 同次发射的实际方法描述摘要，不是CLR metadata token。
    json!({"owner_sha256":digest(d.owner.as_bytes()),"name_sha256":digest(d.name.as_bytes()),
           "signature_sha256":digest(d.signature.as_bytes())})
}
struct Limited<W> {
    inner: W,
    left: u64,
    count: usize,
}
impl<W: Write> Write for Limited<W> {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        if bytes.len() as u64 > self.left {
            return Err(io::Error::other("linked MIR diagnostic exceeds byte bound"));
        }
        let n = self.inner.write(bytes)?;
        self.left -= n as u64;
        Ok(n)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.inner.flush()
    }
}
impl<W: Write> Limited<W> {
    fn record(&mut self, value: Value) -> Result<()> {
        ensure!(self.count < MAX_RECORDS, "linked MIR diagnostic exceeds record bound");
        serde_json::to_writer(&mut *self, &value)?;
        self.write_all(b"\n")?;
        self.count += 1;
        Ok(())
    }
}

mod values;
mod metadata;
use values::Encoder;

fn core(c: &FunctionCore) -> Value {
    match c {
        FunctionCore::Ordinary => json!(["Ordinary"]),
        #[cfg(feature = "native-coroutines")]
        FunctionCore::InstanceResume(_) => json!(["InstanceResume", "proof_payload_omitted"]),
        FunctionCore::StockThinStatic => json!(["StockThinStatic"]),
        FunctionCore::TypedWithGeneric {generic} => json!(["TypedWithGeneric",id!(*generic)]),
        FunctionCore::GenericCompanion {canonical} => json!(["GenericCompanion",id!(*canonical)]),
    }
}
fn state(s: InstanceStateSource) -> Value {
    match s {
        InstanceStateSource::ModuleEntryParameter=>json!(["ModuleEntryParameter"]),
        InstanceStateSource::FunctionParameter=>json!(["FunctionParameter"]),
        InstanceStateSource::StockThinLease=>json!(["StockThinLease"]),
        InstanceStateSource::GeneratorFrame {frame,slot}=>json!(["GeneratorFrame",id!(frame),slot]),
    }
}
fn guard(g:&ExportGuard)->Value {
    match g {
        ExportGuard::None=>json!(["None"]),
        ExportGuard::ValueSentinel=>json!(["ValueSentinel"]),
        ExportGuard::BoundFlag(x)=>json!(["BoundFlag",id!(*x)]),
    }
}

/// 流式输出实际函数体与结构归属。名称和字面量为报告内等值编号；
/// 源路径、授权凭据及原始元数据不输出。报告不能作为编译输入。
pub(crate) fn write_report<W:Write>(
    w:W, p:&LinkedProgram, source_digests:&[String], emitted:&EmissionReport, managed:&[u8], aot:bool
)->Result<()> {
    ensure!(p.modules.len()==source_digests.len() && p.modules.len()==p.source_fn_ranges.len()
        && p.modules.len()==emitted.modules.len() && p.functions.len()==emitted.function_definitions.len(),
        "linked MIR diagnostic identity mismatch");
    ensure!(p.external_provider.is_none(),"linked MIR diagnostic excludes external provider");
    ensure!(source_digests.iter().all(|s|s.len()==64 && s.bytes().all(|b|b.is_ascii_hexdigit())),
        "linked MIR diagnostic source digest mismatch");
    bounded(p.modules.len())?;
    bounded(p.functions.len())?;
    bounded(p.globals.len())?;
    bounded(p.classes.len())?;
    let mut owner_sources:HashMap<u32,u32>=HashMap::new();
    for (gid,g) in p.globals.iter() {
        if let GlobalStorage::CodeSource {entry,functions,..}=&g.storage {
            bounded(functions.len())?;
            for f in std::iter::once(entry).chain(functions.iter()) {
                if let Some(previous)=owner_sources.insert(id!(*f),id!(gid)) {
                    ensure!(previous==id!(gid),"linked MIR diagnostic owner identity mismatch");
                }
            }
        }
    }
    let mut out=Limited{inner:w,left:MAX_BYTES,count:0};
    let mut e=Encoder::default();
    out.record(json!({"record":"header","schema":1,"mode":if aot{"native-aot"}else{"jit"},
        "stage":"same_successful_managed_emission","managed_sha256":digest(managed),"managed_bytes":managed.len(),
        "entry_module":id!(p.entry),"modules":p.modules.len(),"functions":p.functions.len(),
        "globals":p.globals.len(),"classes":p.classes.len(),"text_and_paths_redacted":true,
        "proof_payloads_omitted":true,"not_execution_authority":true,"native_inspect":p.native_modules.inspect,
        "native_interfaces":p.native_modules.interfaces.map(|x|format!("{x:?}")),
        "candidate_modules":p.candidate_modules.len(),"optional_sources_present":p.optional_sources.is_some(),
        "metadata_unavailable_present":p.metadata_unavailable.is_some(),"distribution_metadata_present":p.distribution_metadata.is_some(),
        "native_locales_present":p.native_locales.is_some(),"trace_proof_present":p.trace_product.is_some()}))?;
    for (index,(mid,m)) in p.modules.iter().enumerate() {
        let range=&p.source_fn_ranges[index];
        let mapped=&emitted.modules[index];
        ensure!(mapped.module_id==id!(mid) && mapped.module_name==m.name,"actual module mapping mismatch");
        bounded(m.exports.len())?;
        let exports=m.exports.iter().map(|x|Ok(json!({"name_id":e.string(&x.name)?,"value":id!(x.value),"guard":guard(&x.guard)}))).collect::<Result<Vec<_>>>()?;
        out.record(json!({"record":"module","id":id!(mid),"name_id":e.string(&m.name)?,
            "package_id":e.string(&m.package)?,"source_sha256":source_digests[index],"fn_range":[range.start,range.end],
            "init":id!(m.init),"execution":format!("{:?}",m.execution),"capabilities":format!("{:?}",m.instance_capabilities),
            "location_kind":match &m.location {ModuleLocation::LegacyDiagnostic=>"LegacyDiagnostic",ModuleLocation::SourceAbsolute(_)=>"SourceAbsolute",ModuleLocation::ExecutableRelative(_)=>"ExecutableRelative",ModuleLocation::BundleRelative(_)=>"BundleRelative"},
            "is_package":m.is_package,"file_backed_by_global":m.file_backed_by_global,"guard_failed_generation":format!("{:?}",m.guard_failed_generation),
            "protected_export_ids":e.names(&m.protected_exports)?,"exports":exports,
            "init_descriptor":descriptor(&mapped.init),"getter_descriptor":mapped.getter.as_ref().map(descriptor),"setter_descriptor":mapped.setter.as_ref().map(descriptor)}))?;
    }
    for (id,g) in p.globals.iter() {
        out.record(json!({"record":"global","id":id!(id),"name_id":e.string(&g.name)?,"type":ty(&g.ty),"storage":e.storage(&g.storage)?}))?;
    }
    for (id,c) in p.classes.iter() {
        bounded(c.fields.len())?;
        let fields=c.fields.iter().map(|(n,t)|Ok(json!({"name_id":e.string(n)?,"type":ty(t)}))).collect::<Result<Vec<_>>>()?;
        out.record(json!({"record":"class","id":id!(id),"name_id":e.string(&c.name)?,"fields":fields,"base":oid!(c.base),
            "builtin_base_id":c.builtin_base.as_deref().map(|s|e.string(s)).transpose()?,"factory_global":oid!(c.factory_global),
            "is_value_type":c.is_value_type,"generator_state":c.is_generator_state,"dataclass":c.is_dataclass,"exception":c.is_exception,
            "class_cell":e.class_cell(c.class_cell.as_ref())?}))?;
    }
    for (index,(fid,f)) in p.functions.iter().enumerate() {
        let mapped=&emitted.function_definitions[index];
        ensure!(mapped.function_id==id!(fid),"actual function mapping mismatch");
        bounded(f.params.len())?;
        bounded(f.param_meta.len())?;
        let params=f.param_meta.iter().map(|x|Ok(json!({"name_id":e.string(&x.name)?,"kind":format!("{:?}",x.kind),"has_default":x.has_default,"type":ty(&x.ty)}))).collect::<Result<Vec<_>>>()?;
        let definition=if let Some(d)=&f.definition {
            Some(json!({"qualname_id":e.string(&d.lexical_qualname)?,"firstlineno":d.firstlineno,"forward_code":d.forward_code,
                "closure_ids":e.maybe_names(d.closure_names.as_deref())?,"owned_closure_ids":e.maybe_names(d.owned_closure_names.as_deref())?,
                "introspection_kind":d.introspection_kind.map(|v|format!("{v:?}"))}))
        } else {None};
        out.record(json!({"record":"function","id":id!(fid),"name_id":e.string(&f.name)?,
            "owner_source_global":owner_sources.get(&id!(fid)),"core":core(&f.core),
            "core_descriptor":descriptor(&mapped.core),"core_slot":mapped.core_slot,"is_comprehension":f.is_comprehension,
            "params":f.params.iter().map(|v|id!(*v)).collect::<Vec<_>>(),"param_meta":params,"return_type":ty(&f.ret),
            "definition":definition,"module_state":oid!(f.module_state),"module_state_source":f.module_state_source.map(state),
            "capabilities":format!("{:?}",f.instance_capabilities),"env":oid!(f.env),
            "dynamic_origin":f.dynamic_origin.map(|v|json!({"owner":id!(v.owner),"source_global":oid!(v.source_global)})),
            "function_global":oid!(f.function_global),"defaults_global":oid!(f.defaults_global),
            "signature_global":oid!(f.signature_global),"specialization_identity_global":oid!(f.specialization_identity_global),
            "entry_block":id!(f.body.entry),"locals":f.body.locals.len(),"blocks":f.body.blocks.len(),"regions":f.body.regions.len()}))?;
        for (lid,l) in f.body.locals.iter() {
            out.record(json!({"record":"local","function":id!(fid),"id":id!(lid),"type":ty(&l.ty),
                "name_id":l.name.as_deref().map(|n|e.string(n)).transpose()?,"cell":l.is_cell}))?;
        }
        for (bid,b) in f.body.blocks.iter() {
            out.record(json!({"record":"block","function":id!(fid),"id":id!(bid),"statements":b.stmts.len()}))?;
            for (pos,s) in b.stmts.iter().enumerate() {
                out.record(json!({"record":"statement","function":id!(fid),"block":id!(bid),"index":pos,"statement":e.statement(s)?}))?;
            }
            out.record(json!({"record":"terminator","function":id!(fid),"block":id!(bid),"terminator":e.terminator(&b.terminator)?}))?;
        }
        for (index,r) in f.body.regions.iter().enumerate() {
            let kind=match &r.kind {
                RegionKind::Catch{type_names}=>json!(["Catch",e.names(type_names)?]),
                RegionKind::CatchAll=>json!(["CatchAll"]),
                RegionKind::FinallyGuard=>json!(["FinallyGuard"]),
            };
            out.record(json!({"record":"region","function":id!(fid),"index":index,"try_start":id!(r.try_start),"try_len":r.try_len,
                "handler":id!(r.handler),"exception_local":oid!(r.exc_local),"source_handler_chain":r.source_handler_chain,"kind":kind}))?;
        }
        for (index,c) in f.body.source_handler_contracts.iter().enumerate() {
            out.record(json!({"record":"source_handler","function":id!(fid),"index":index,"try_start":id!(c.try_start),"proof_payload_omitted":true}))?;
        }
        for c in &f.body.direct_globals_contracts {
            out.record(json!({"record":"direct_globals","function":id!(fid),"source_call":c.source_call,"source_callee":c.source_callee,
                "context":id!(c.context),"snapshot":id!(c.snapshot),"result":id!(c.result),"callee_value":e.one(&c.callee_value)?}))?;
        }
    }
    for (parent,child) in &p.warm_source_pairs {
        out.record(json!({"record":"warm_source_pair","parent":id!(*parent),"child":id!(*child)}))?;
    }
    for name in &p.hard_named_sources {
        out.record(json!({"record":"hard_named_source","name_id":e.string(name)?}))?;
    }
    for c in &p.candidate_modules {
        out.record(json!({"record":"candidate_module","name_id":e.string(c)?,"not_compiled_authority":true}))?;
    }
    if let Some(o)=&p.ordered_parent_read {
        out.record(json!({"record":"ordered_parent_read","owner":id!(o.owner),"issuer":id!(o.issuer),"reader":id!(o.reader),"key_id":e.string(&o.key)?,"site":format!("{:?}",o.site)}))?;
    }
    for s in &p.package_flow_sites {
        out.record(json!({"record":"package_flow","owner":id!(s.owner),"source":id!(s.source),"site":s.site,"mode":s.mode,"raw_id":e.string(&s.raw)?,"key_ids":e.names(&s.keys)?,"alias_ids":e.names(&s.aliases)?}))?;
    }
    for d in &emitted.delegate_references {
        out.record(json!({"record":"delegate","source":descriptor(&d.source),"source_slot":d.source_slot,
            "instruction":d.instruction,"target":d.target.as_ref().map(descriptor),"target_slot":d.target_slot,
            "role":d.role,"module_id":d.module_id,"function_id":d.function_id,"class_id":d.class_id}))?;
    }
    out.record(json!({"record":"footer","complete_structural_graph":true,"record_count_before_footer":out.count,
        "emission_schema":emitted.schema_version,"entry_descriptor":descriptor(&emitted.entry),"entry_slot":emitted.entry_slot,
        "source_strings_omitted":true,"opaque_text_ids":e.strings.len(),"opaque_unicode_ids":e.unicode.len(),"operand_count":e.operands}))?;
    out.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn diagnostic_bound_never_writes_over_budget() {
        let mut writer=Limited {inner:Vec::new(),left:4,count:0};
        assert!(writer.write_all(b"1234").is_ok());
        assert!(writer.write_all(b"5").is_err());
        assert_eq!(writer.inner,b"1234");
    }

    #[test]
    fn diagnostic_redacts_text_and_keeps_numeric_bits() {
        let source=Operand::Const(Constant::Str("DO_NOT_DISCLOSE_LITERAL_177".into()));
        let alias=source.clone();
        let number=Operand::Const(Constant::F64(f64::from_bits(0x7ff8000000000001)));
        let mut encoder=Encoder::default();
        let a=encoder.one(&source).unwrap();
        let b=encoder.one(&alias).unwrap();
        assert_eq!(a,b);
        assert!(!a.to_string().contains("DO_NOT_DISCLOSE_LITERAL_177"));
        assert_eq!(encoder.one(&number).unwrap(),json!(["f64_bits","7ff8000000000001"]));
    }
}
