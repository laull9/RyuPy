//! 封闭普通调用边的有限源码证明。只由真实HIR FuncId、不可变参数来源及单个消费站点产生。
//! 公开/动态wrapper及跨模块传递始终走旧调用，不为字符串对象添加可恢复的权限。
use crate::mir::*;
use crate::source_generator_proof;
use la_arena::Arena;
use rustc_hash::FxHashMap;
use ryupy_hir::{
    AssignTarget, Builtin, CallArg, ExprId, ExprKind, FuncId, FunctionKind, Literal,
    LocalId as HirLocalId, Module, ParamKind as HirParamKind, StmtKind,
};
use ryupy_ty::ModuleTypes;

#[derive(Clone)]
pub(crate) struct Plan {
    pub wrapper: FuncId,
    pub generator: FuncId,
    pub generator_arguments: Vec<CallArg>,
    pub source: HirLocalId,
    pub compile_site: ExprId,
    pub filename: String,
    pub text: String,
    pub variant: FnId,
}
#[derive(Default)]
pub(crate) struct Plans {
    pub calls: FxHashMap<(FuncId, ExprId), Plan>,
    pub bodies: FxHashMap<FnId, Plan>,
}

fn ordinary(hir: &Module, types: &ModuleTypes, id: FuncId) -> bool {
    let f = &hir.functions[id];
    f.kind == FunctionKind::User
        && hir.top_functions.contains(&id)
        && types.is_dynamic(id)
        && !f.is_generator
        && !f.is_coroutine
        && !f.is_async_generator
        && !f.is_comprehension
        && f.closure.free.is_empty()
        && f.closure.cells.is_empty()
        && !f.closure.has_nested
        && f.params.iter().all(|p| {
            p.default.is_none()
                && matches!(
                    p.kind,
                    HirParamKind::PositionalOnly | HirParamKind::PositionalOrKeyword
                )
        })
}

// 单一真实参数只能在独立编译站点读取一次。拒绝写、逃逸、局部反射及域外控制流；
// 其它真实前缀、参数及条件后缀都由原wrapper正文编译，绝不求值业务。
fn wrapper_site(hir: &Module, wrapper: FuncId) -> Option<(HirLocalId, ExprId, String)> {
    let f = &hir.functions[wrapper];
    let source = f.params.first()?.local;
    let body = &f.body;
    let mut site = None;
    for (id, expr) in body.exprs.iter() {
        if let ExprKind::Call { callee, args } = &expr.kind
            && let [
                CallArg::Positional(input),
                CallArg::Positional(filename),
                CallArg::Positional(mode),
            ] = args.as_slice()
            && matches!(body.exprs[*input].kind, ExprKind::Local(local) if local==source)
            && matches!(body.exprs[*callee].kind, ExprKind::Local(local)
                if local!=source && f.params.iter().any(|p|p.local==local))
            && let ExprKind::Literal(Literal::Str(file)) = &body.exprs[*filename].kind
            && matches!(&body.exprs[*mode].kind, ExprKind::Literal(Literal::Str(value)) if value.as_ref()=="exec")
            && !file.is_empty()
            && file.len() <= 1024
            && file.bytes().all(|b| (32..127).contains(&b))
        {
            if site.replace((id, *input, file.to_string())).is_some() {
                return None;
            }
        }
    }
    let (compile_site, input, filename) = site?;
    if body.exprs.iter().any(|(id, expr)| {
        matches!(expr.kind, ExprKind::Local(local) if local==source && id!=input)
            || matches!(expr.kind, ExprKind::NamedLocal{target,..} if target==source)
            || matches!(
                expr.kind,
                ExprKind::NamedOuter { .. }
                    | ExprKind::Lambda(_)
                    | ExprKind::Free(_)
                    | ExprKind::Yield(_)
                    | ExprKind::YieldFrom(_)
                    | ExprKind::Await { .. }
            )
            || matches!(
                expr.kind,
                ExprKind::Builtin(Builtin::Dynamic(
                    "locals" | "globals" | "vars" | "_getframe"
                ))
            )
    }) {
        return None;
    }
    if body.stmts.iter().any(|(_, stmt)| match &stmt.kind {
        StmtKind::Expr(_)
        | StmtKind::Return(_)
        | StmtKind::If { .. }
        | StmtKind::Raise { .. }
        | StmtKind::Pass => false,
        StmtKind::Assign {
            target: AssignTarget::Local(local),
            ..
        } => *local == source,
        _ => true,
    }) {
        return None;
    }
    Some((source, compile_site, filename))
}

pub(crate) fn allocate(
    hir: &Module,
    types: &ModuleTypes,
    mapping: &FxHashMap<FuncId, FnId>,
    sources: &FxHashMap<FuncId, GlobalId>,
    functions: &mut Arena<Function>,
    mut work: Vec<(FuncId, FnId, bool)>,
    trace: bool,
) -> (Vec<(FuncId, FnId, bool)>, Plans) {
    let mut plans = Plans::default();
    if trace
        || hir.info.name != "__main__"
        || hir.info.instance_globals
        || hir.info.stock_thin_functions
        || hir.info.foreign_class_construction
        || hir.info.instance_capabilities.provider_namespace
    {
        return (work, plans);
    }
    for (caller, f) in hir.functions.iter() {
        if plans.calls.len() >= 8 {
            break;
        }
        // 首切只直接return的真实普通调用边；无条件/未知EH中的受证跨路径传播。
        if !ordinary(hir, types, caller) || !sources.contains_key(&caller) {
            continue;
        }
        let [root] = f.body.root.as_slice() else {
            continue;
        };
        let StmtKind::Return(Some(call_site)) = f.body.stmts[*root].kind else {
            continue;
        };
        let ExprKind::Call { callee, args } = &f.body.exprs[call_site].kind else {
            continue;
        };
        let ExprKind::Func(wrapper) = f.body.exprs[*callee].kind else {
            continue;
        };
        if wrapper == caller
            || !ordinary(hir, types, wrapper)
            || !sources.contains_key(&wrapper)
            || args.len() != hir.functions[wrapper].params.len()
            || args.len() > 8
            || !args.iter().all(|a| matches!(a, CallArg::Positional(_)))
        {
            continue;
        }
        let Some(CallArg::Positional(source_expr)) = args.first() else {
            continue;
        };
        let Some(proof) = source_generator_proof::prove(hir, caller, *source_expr) else {
            continue;
        };
        if proof.function == wrapper
            || !sources.contains_key(&proof.function)
            || proof.arguments.is_empty()
            || proof.arguments.len() > 3
        {
            continue;
        }
        let Some((source, compile_site, filename)) = wrapper_site(hir, wrapper) else {
            continue;
        };
        let canonical = mapping[&wrapper];
        let generator = mapping[&proof.function];
        let original = &functions[canonical];
        if original.ret != MirType::Dynamic
            || original.signature_global.is_none()
            || original.function_global.is_none()
            || original.param_meta.iter().any(|p| p.ty != MirType::Dynamic)
        {
            continue;
        }
        let placeholder = la_arena::Idx::from_raw(0.into());
        let variant = functions.alloc(Function {
            core: FunctionCore::SourceProofCompanion {
                canonical,
                caller: mapping[&caller],
                generator,
                source: placeholder,
                actual_generator: placeholder,
                origin_generator: placeholder,
            },
            is_comprehension: false,
            module_state: None,
            module_state_source: None,
            instance_capabilities: original.instance_capabilities,
            name: original.name.clone(),
            codegen_name: format!(
                "{}$source_proof${}",
                original.codegen_name,
                mapping[&caller].into_raw().into_u32()
            ),
            source_file: original.source_file.clone(),
            definition: original.definition.clone(),
            params: Vec::new(),
            ret: MirType::Dynamic,
            body: Body {
                direct_globals_contracts: Vec::new(),
                source_handler_contracts: Vec::new(),
                locals: Arena::default(),
                blocks: Arena::default(),
                entry: la_arena::Idx::from_raw(0.into()),
                regions: Vec::new(),
            },
            param_meta: original.param_meta.clone(),
            function_global: None,
            specialization_identity_global: None,
            defaults_global: None,
            signature_global: None,
            env: None,
            dynamic_origin: None,
        });
        let plan = Plan {
            wrapper,
            generator: proof.function,
            generator_arguments: proof.arguments,
            source,
            compile_site,
            filename,
            text: proof.text,
            variant,
        };
        plans.calls.insert((caller, call_site), plan.clone());
        plans.bodies.insert(variant, plan);
        work.push((wrapper, variant, false));
    }
    (work, plans)
}
