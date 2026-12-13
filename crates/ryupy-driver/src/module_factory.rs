//! 只读冻结源码与注册表。既有 source_provenance 负责拆分时签发的工厂→恢复角色；
//! 这里另证真实 init 对同一个工厂的构造、定义环境及发布，而非按函数名授权。
use crate::Session;
use crate::module_environments::ModuleEnvironmentPlan;
use crate::modules::{SourceKind, SourceModule};
use anyhow::{Context, Result, ensure};
use ryupy_base::InstanceCapabilities;
use ryupy_hir::instance_factory::Site;
use ryupy_mir::{
    Callee, Constant, FnId, Function, GlobalId, InstanceStateSource, LinkedProgram,
    ModuleExecutionKind, ModuleLocation, Operand, RuntimeFn, Rvalue, Statement,
};

pub(super) fn select<'a>(s: &Session, m: &'a SourceModule) -> Option<Site<'a>> {
    if m.kind != SourceKind::ModuleFile
        || !m.hard
        || m.candidate
        || m.catalog.is_some()
        || m.resource_discovery.is_some()
        || !m.parse_diagnostics.is_empty()
        || s.instance_modules.as_slice() != std::slice::from_ref(&m.name)
        || s.cpython_entry
        || s.cpython_provider.is_some()
        || s.cpython_provider_state.plan.is_some()
        || !s.include_modules.is_empty()
        || s.trace_product_v1
        || s.fixed_binding_build
        || s.experimental_stock_thin_functions
        || s.experimental_stock_module_namespaces
        || s.native_aot_package
        || s.experimental_package_globals
        || s.experimental_instance_star_source.is_some()
        || s.experimental_instance_star_plan.is_some()
        || s.experimental_instance_star_overlap
        || s.instance_direct_globals
    {
        return None;
    }
    Site::select(&m.parsed)
}

pub(super) fn admit<'a>(
    s: &Session,
    m: &'a SourceModule,
    plan: &ModuleEnvironmentPlan,
) -> Option<Site<'a>> {
    if !plan.instance_globals() || plan.automatic {
        return None;
    }
    select(s, m)
}

pub(super) struct Record<'a> {
    site: Site<'a>,
    source: &'a SourceModule,
    ordinal: usize,
    caps: InstanceCapabilities,
    location: ModuleLocation,
}

impl<'a> Record<'a> {
    pub(super) fn new(
        site: Site<'a>,
        source: &'a SourceModule,
        ordinal: usize,
        caps: InstanceCapabilities,
        location: &ModuleLocation,
        aot: bool,
        resource: Option<&str>,
    ) -> Result<Self> {
        // AOT 路径已由显式资源清单逐项校验；这里再保留同一锚点直到链接完成。
        let anchored = match location {
            ModuleLocation::SourceAbsolute(p) => {
                !aot && source.resolved_source_path == std::path::Path::new(p)
            }
            ModuleLocation::ExecutableRelative(p) => aot && resource == Some(p.as_str()),
            _ => false,
        };
        let expected = InstanceCapabilities {
            relative_from_import: true,
            ordinary_name_handlers: true,
            aot_class_guards: aot,
            ..Default::default()
        };
        ensure!(
            source.parsed.module.body.iter().any(
                |stmt| matches!(stmt, ryupy_syntax::ast::Stmt::FunctionDef(f)
                if std::ptr::eq(f, site.declaration()))
            ),
            "协程声明不在所选 AST"
        );
        ensure!(
            anchored && caps == expected,
            "协程工厂的来源位置或实例能力改变"
        );
        Ok(Self {
            site,
            source,
            ordinal,
            caps,
            location: location.clone(),
        })
    }

    pub(super) fn linked(&self, p: &LinkedProgram) -> Result<()> {
        let (id, m) = p
            .modules
            .iter()
            .nth(self.ordinal)
            .context("协程工厂注册丢失")?;
        ensure!(
            id != p.entry
                && !m.is_package
                && m.file_backed_by_global
                && m.execution == ModuleExecutionKind::InstanceGlobals
                && m.instance_capabilities == self.caps
                && m.location == self.location
                && m.name == self.source.name
                && m.package == self.source.package
                && m.file == self.source.file
                && p.external_provider.is_none()
                && p.modules
                    .iter()
                    .filter(|(_, item)| item.name == m.name)
                    .count()
                    == 1,
            "协程工厂的注册身份改变"
        );
        self.check(&p.functions[m.init], m.init, p.functions.iter(), |f| {
            ryupy_mir::source_provenance::for_function(&p.globals, f)
        })
    }

    pub(super) fn check<'f>(
        &self,
        init: &Function,
        entry: FnId,
        functions: impl Iterator<Item = (FnId, &'f Function)>,
        origin: impl Fn(FnId) -> Option<GlobalId>,
    ) -> Result<()> {
        let decl = self.site.declaration();
        let name = decl.name.as_str();
        let line = self.source.text[..decl.range.start().to_usize()]
            .bytes()
            .filter(|b| *b == b'\n')
            .count()
            + 1;
        let code = origin(entry).context("模块入口无代码来源")?;
        let state = init.module_state.context("模块入口无实例")?;
        ensure!(
            init.module_state_source == Some(InstanceStateSource::ModuleEntryParameter)
                && init.instance_capabilities == self.caps
                && init.source_file == self.source.file,
            "协程定义位置不是实例入口"
        );
        let mut sites = init
            .body
            .blocks
            .iter()
            .flat_map(|(_, block)| block.stmts.windows(5))
            .filter_map(|w| publication(w, state, name, &decl.parameters));
        let target = sites.next().context("协程定义缺少同实例构造及发布")?;
        ensure!(
            sites.next().is_none() && origin(target) == Some(code),
            "协程定义来源不唯一"
        );
        let mut factory = None;
        let mut constructors = 0;
        for (id, f) in functions {
            if id == target {
                factory = Some(f);
            }
            for (_, block) in f.body.blocks.iter() {
                for stmt in &block.stmts {
                    let (Statement::Assign { value, .. } | Statement::Eval(value)) = stmt else {
                        continue;
                    };
                    if matches!(value, Rvalue::MakeFunction { func, .. }
                        | Rvalue::MakeStockThinFunction { func, .. } if *func == target)
                    {
                        constructors += 1;
                    }
                }
            }
        }
        let f = factory.context("协程工厂不存在")?;
        let definition = f.definition.as_ref().context("协程工厂缺少定义身份")?;
        ensure!(
            constructors == 1
                && f.env.is_none()
                && f.module_state_source == Some(InstanceStateSource::FunctionParameter)
                && f.instance_capabilities == self.caps
                && f.source_file == self.source.file
                && definition.lexical_qualname == name
                && definition.firstlineno as usize == line
                && f.param_meta.iter().map(|p| p.name.as_str()).eq(decl
                    .parameters
                    .args
                    .iter()
                    .map(|p| p.parameter.name.as_str())),
            "协程声明、参数或工厂身份改变"
        );
        // require_program / require_linked 另证该 MakeGenerator 的目标拥有编译器
        // 真实签发的角色，且状态、owner、来源、协议、参数和槽位一一匹配。
        let (_, body) = f.body.blocks.iter().next().context("协程工厂无主体")?;
        ensure!(
            matches!(
                body.stmts.as_slice(),
                [
                    ..,
                    Statement::Assign {
                        value: Rvalue::MakeGenerator { .. },
                        ..
                    },
                    Statement::Assign {
                        value: Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::CoroutineCreate),
                            ..
                        },
                        ..
                    }
                ]
            ),
            "协程声明不是受证工厂"
        );
        Ok(())
    }
}

fn publication(
    w: &[Statement],
    state: ryupy_mir::LocalId,
    key: &str,
    params: &ryupy_syntax::ast::Parameters,
) -> Option<FnId> {
    use Callee::Runtime;
    use Operand::Local;
    use Rvalue::Call;
    use Statement::{Assign, Eval};
    let [
        Assign {
            dest: module,
            value:
                Call {
                    callee: Runtime(RuntimeFn::InstanceDefinitionModule),
                    args: a,
                },
        },
        Assign {
            dest: ctx,
            value:
                Call {
                    callee: Runtime(RuntimeFn::InstanceCaptureDefinitionContext),
                    args: b,
                },
        },
        Assign {
            dest: fun,
            value:
                Rvalue::MakeFunction {
                    func,
                    env,
                    defaults,
                    instance_context,
                },
        },
        Eval(Call {
            callee: Runtime(RuntimeFn::FunctionModule),
            args: install,
        }),
        Eval(Call {
            callee: Runtime(RuntimeFn::InstanceStoreName),
            args: publish,
        }),
    ] = w
    else {
        return None;
    };
    let actual = [state, *module, *ctx, *fun];
    let unique = actual
        .iter()
        .enumerate()
        .all(|(i, x)| !actual[..i].contains(x));
    let params = &params.args;
    let default_shape = defaults.len() == params.len()
        && defaults
            .iter()
            .zip(params)
            .all(|(v, p)| p.default.is_none() == matches!(v, Operand::Const(Constant::Null)));
    (unique
        && env.is_empty()
        && default_shape
        && a.as_slice() == [Local(state)]
        && b.as_slice() == [Local(state)]
        && instance_context.as_ref() == Some(&Local(*ctx))
        && install.as_slice() == [Local(*fun), Local(*module)]
        && matches!(publish.as_slice(), [Local(s), Operand::Const(Constant::Str(n)), Local(v)]
            if *s == state && n == key && v == fun))
    .then_some(*func)
}

#[cfg(test)]
#[path = "module_factory_tests.rs"]
mod tests;
