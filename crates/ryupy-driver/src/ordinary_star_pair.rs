//! 显式双普通实例图：证明两端真实硬源码及唯一语句；不接纳包、候选、provider 或静态导出名单。
use crate::{
    Session,
    module_environments::ModuleEnvironmentPlan,
    modules::{SourceKind, SourceModule},
};
use anyhow::{Context, Result, ensure};
use ryupy_base::StableStarRole;
use ryupy_hir::legacy_star::{Leaves, ordinary_pair};

pub(super) struct Pair {
    owner: String,
    source: String,
    leaves: Leaves,
}
impl Pair {
    pub(super) fn check(
        s: &Session,
        sources: &[SourceModule],
        plans: &[ModuleEnvironmentPlan],
    ) -> Result<Option<Self>> {
        if !s.experimental_ordinary_star {
            return Ok(None);
        }
        ensure!(
            cfg!(feature = "native-ordinary-star"),
            "双实例星号需要独立实验构建"
        );
        let [owner, source] = s.instance_modules.as_slice() else {
            anyhow::bail!("原生双实例试点要求按目标、源顺序选择两个 --instance-module")
        };
        ensure!(
            s.cpython_provider.is_none()
                && s.cpython_provider_state.plan.is_none()
                && !s.experimental_package_globals
                && !s.fixed_binding_build
                && !s.experimental_stock_thin_functions
                && !s.experimental_stock_module_namespaces
                && !s.trace_product_v1
                && !s.native_aot_package
                && !s.instance_direct_globals
                && s.include_modules.is_empty(),
            "双实例星号不能与其它执行域组合"
        );
        let endpoint = |name: &str| -> Result<&SourceModule> {
            let mut found = sources.iter().zip(plans).filter(|(m, _)| m.name == name);
            let (m, p) = found.next().context("星号端点不存在")?;
            ensure!(
                found.next().is_none()
                    && m.kind == SourceKind::ModuleFile
                    && m.hard
                    && !m.candidate
                    && m.package.is_empty()
                    && m.catalog.is_none()
                    && m.resource_discovery.is_none()
                    && m.parse_diagnostics.is_empty()
                    && p.instance_globals()
                    && !p.automatic
                    && !p.capabilities.provider_namespace
                    && !p.capabilities.package_globals,
                "星号端点不是唯一普通原生实例"
            );
            Ok(m)
        };
        let proof = ordinary_pair(
            &endpoint(owner)?.parsed,
            owner,
            &endpoint(source)?.parsed,
            source,
        )
        .context("普通星号端点或源码语句未获证明")?;
        Ok(Some(Self {
            owner: owner.clone(),
            source: source.clone(),
            leaves: [(source.clone(), proof)].into(),
        }))
    }
    pub(super) fn shape(&self, name: &str, plan: &mut ModuleEnvironmentPlan) {
        if name == self.owner {
            plan.capabilities.stable_star = StableStarRole::OrdinaryOwner
        }
        if name == self.source {
            plan.capabilities.stable_star = StableStarRole::OrdinarySource
        }
    }
    pub(super) fn leaves(&self, name: &str) -> Option<&Leaves> {
        (name == self.owner).then_some(&self.leaves)
    }
}

#[cfg(all(test, feature = "native-ordinary-star"))]
mod tests {
    use super::*;
    use ryupy_mir::{
        Callee, Constant, Operand, RuntimeFn, Rvalue, Statement, validate::validate_linked_exports,
    };
    #[test]
    fn proof_follows_actual_linked_endpoint_and_initializer() {
        let r = crate::test_temp::Root::new("ordinary-star-link");
        for (n, s) in [
            ("main.py", "import dest"),
            ("dest.py", "from data import *"),
            ("data.py", "value=3\n__all__=['value']+[]"),
        ] {
            std::fs::write(r.join(n), s).unwrap();
        }
        let mut sess = Session {
            experimental_ordinary_star: true,
            instance_modules: vec!["dest".into(), "data".into()],
            ..Default::default()
        };
        let (mut p, _, _) =
            crate::compile_linked(&mut sess, &r.join("main.py"), &[], false, None).unwrap();
        validate_linked_exports(&p).unwrap();
        let (src, m) = p.modules.iter().find(|(_, m)| m.name == "data").unwrap();
        let init = m.init;
        for forged in [
            StableStarRole::None,
            StableStarRole::Leaf,
            StableStarRole::OrdinaryOwner,
        ] {
            p.modules[src].instance_capabilities.stable_star = forged;
            p.functions[init].instance_capabilities.stable_star = forged;
            assert!(validate_linked_exports(&p).is_err());
        }
        p.modules[src].instance_capabilities.stable_star = StableStarRole::OrdinarySource;
        p.functions[init].instance_capabilities.stable_star = StableStarRole::OrdinarySource;
        validate_linked_exports(&p).unwrap();
        let init = p
            .modules
            .iter()
            .find(|(_, m)| m.name == "dest")
            .unwrap()
            .1
            .init;
        for (_, b) in p.functions[init].body.blocks.iter_mut() {
            for stmt in &mut b.stmts {
                if let Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(RuntimeFn::InstanceImportOrdinaryStar),
                    args,
                }) = stmt
                {
                    args[2] = Operand::Const(Constant::Str("unregistered".into()));
                }
            }
        }
        assert!(validate_linked_exports(&p).is_err());
    }
}
