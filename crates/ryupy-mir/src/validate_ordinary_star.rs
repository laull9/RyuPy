//! 按链接实体而非模块文字验证单个普通星号操作；缺少一端、伪造 operand、非入口代码一律拒绝。
use crate::{
    Callee, Constant, InstanceStateSource, LinkedProgram, ModuleExecutionKind, ModuleLocation,
    Operand, RuntimeFn, Rvalue, Statement,
};
use ryupy_base::StableStarRole as Role;

pub(super) fn validate(p: &LinkedProgram, calls: usize) -> bool {
    let mut owners = p
        .modules
        .iter()
        .filter(|(_, m)| m.instance_capabilities.stable_star == Role::OrdinaryOwner);
    let mut sources = p
        .modules
        .iter()
        .filter(|(_, m)| m.instance_capabilities.stable_star == Role::OrdinarySource);
    let (Some((dst_id, dst)), Some((src_id, src))) = (owners.next(), sources.next()) else {
        return false;
    };
    if calls != 1
        || owners.next().is_some()
        || sources.next().is_some()
        || p.external_provider.is_some()
        || dst_id == src_id
        || dst.name == src.name
        || dst.init == src.init
        || [dst_id, src_id].contains(&p.entry)
        || [dst, src].iter().any(|m| {
            let c = m.instance_capabilities;
            m.execution != ModuleExecutionKind::InstanceGlobals
                || m.name.is_empty()
                || m.name.contains('.')
                || m.name == "__main__"
                || !m.package.is_empty()
                || m.is_package
                || !m.file_backed_by_global
                || c.package_globals
                || c.provider_namespace
                || c.entry_namespace
                || !c.ordinary_name_handlers
                || !c.relative_from_import
                || c.direct_globals
                || !matches!(
                    m.location,
                    ModuleLocation::SourceAbsolute(_) | ModuleLocation::ExecutableRelative(_)
                )
                || p.candidate_modules.contains(&m.name)
                || p.modules
                    .iter()
                    .filter(|(_, other)| other.name == m.name)
                    .count()
                    != 1
        })
    {
        return false;
    }
    let Some(f) = p
        .functions
        .iter()
        .find_map(|(id, f)| (id == dst.init).then_some(f))
    else {
        return false;
    };
    f.module_state_source==Some(InstanceStateSource::ModuleEntryParameter) && f.instance_capabilities==dst.instance_capabilities
     && f.body.blocks.iter().any(|(_,b)| b.stmts.iter().any(|s| matches!(s,Statement::Eval(Rvalue::Call{callee:Callee::Runtime(RuntimeFn::InstanceImportOrdinaryStar),args})
       if matches!(args.as_slice(),[Operand::Local(ctx),Operand::Const(Constant::Str(o)),Operand::Const(Constant::Str(n))]
          if Some(*ctx)==f.module_state && o==&dst.name && n==&src.name))))
}
