//! 模块执行能力与公开全局存储分类，后端不得推断。
/// 显式构建能力；未选模块严格保留旧ABI。
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub enum ModuleExecutionKind {
    #[default]
    LegacySingleton,
    InstanceGlobals,
    /// 不可导入的独立正文。槽号是此次链接器分配的能力，而不是模块名称推断。
    #[cfg(feature = "native-exec-units")]
    CompiledExec {
        slot: u32,
        source_sha256: [u8; 32],
        expression: bool,
    },
}

impl ModuleExecutionKind {
    /// 两种主体使用实例寄存器，但只有正常模块能进入导入注册表。
    pub fn has_instance_storage(self) -> bool {
        match self {
            Self::LegacySingleton => false,
            Self::InstanceGlobals => true,
            #[cfg(feature = "native-exec-units")]
            Self::CompiledExec { .. } => true,
        }
    }
}

/// 实例环境的可信来源；生成器恢复只能从指定帧槽装载。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InstanceStateSource {
    ModuleEntryParameter,
    FunctionParameter,
    /// 静态薄函数只借provider给出的environment lease，禁止保存Context或旧owner。
    StockThinLease,
    GeneratorFrame {
        frame: crate::LocalId,
        slot: usize,
    },
}

impl InstanceStateSource {
    pub(crate) fn parameter(is_module: bool) -> Self {
        if is_module {
            Self::ModuleEntryParameter
        } else {
            Self::FunctionParameter
        }
    }
}

/// 裸GlobalId的存储合同；实例公开名称不允许后端生成静态字段。
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub enum GlobalStorage {
    #[default]
    LegacyStatic,
    InstancePublic {
        name: String,
    },
    /// 每真实编译单元一个私有冷来源；函数所属关系只在此登记，link必须重映射内部ID。
    CodeSource {
        entry: crate::FnId,
        functions: Vec<crate::FnId>,
        legacy_entry: Option<LegacySourceEntry>,
    },
}

/// Legacy入口值来自实际HIR身份前言，不在未初始化getter失败后猜初始名字。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LegacySourceEntry {
    pub initial_name: String,
    pub name_global: crate::GlobalId,
    #[cfg(feature = "native-type-factory")]
    pub owned_sites: Vec<OwnedSite>,
    #[cfg(feature = "native-type-factory")]
    pub owned_calls: Vec<(crate::FnId, i64)>,
}

#[cfg(feature = "native-type-factory")]
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OwnedSite {
    pub site: i64,
    pub decorated: bool,
    pub methods: Vec<crate::FnId>,
    pub captured: Vec<crate::FnId>,
    /// 词法 cell 装饰点只接收同模块直接函数声明与其实际公开槽。
    pub cell_decorator: Option<(crate::FnId, crate::GlobalId)>,
    pub name: String,
    pub binding: crate::GlobalId,
    pub metaclass: Option<(i64, crate::GlobalId)>,
}
