//! 编译会话的实例语义能力；默认集合保留旧自动试点边界，不依赖模块名称。
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct InstanceCapabilities {
    /// 受控实例星号角色；旧操作不能借用另一种角色。
    pub stable_star: StableStarRole,
    /// 显式原生JIT包：PEP709急切推导式必须继承正在执行的实例环境。
    pub package_globals: bool,
    /// 固定provider真实模块命名空间：所有编译模块共享实际D与定义/执行环境合同。
    pub provider_namespace: bool,
    /// stock权威字典入口首切：无自定义callable，允许普通类的急切注解。
    pub entry_namespace: bool,
    /// 仅完整来源及AST准入的显式AOT类，在最终发布前检查真实hook。
    pub aot_class_guards: bool,
    /// 仅显式普通实例的零参直接globals冷调用。
    pub direct_globals: bool,
    /// 仅显式普通模块接受运行期相对from-import协议。
    pub relative_from_import: bool,
    /// 仅显式普通模块的非生成器源码Name/bare异常链。
    pub ordinary_name_handlers: bool,
}

/// 每个入口和被导入文件分别证明；有序站点按零起始序号验证，不按模块注册次序。
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub enum StableStarRole {
    #[default]
    None,
    Owner,
    Leaf,
    OrderedOwner(usize),
    OrderedLeaf(usize),
    OrdinaryOwner,
    OrdinarySource,
    PackagePairOwner,
    PackagePairLeaf,
    PackageChainOwner,
    PackageChainLeaf(u8),
    PackageGraphOwner(u32),
    /// 单个已冻结 DAG 成员的真实出边数，零为纯来源。
    PackageDagNode(u32),
    /// 冻结的命名/星号混合方案；不获得纯星号操作权限。
    PackageMixedNode(u32),
    /// 跨层真实来源与独立初始化器。
    QualifiedOrigin(u32),
    PackageGraphLeaf,
}

/// 保护编译资源；不是请求站点数，1 到此上限均走相同证明。
pub const MAX_PACKAGE_STAR_SITES: usize = 1024;

/// 用户选择的是来源序列与键；命名语句相对于同来源星号的位置只能由源码给出。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PublicationSite {
    BeforeIssuerStar,
    AfterIssuerStar,
}

// 第一个发布协议只取一个私有非元数据键。名称本身永远不授予任何读取权限。
pub fn ordered_private_member(key: &str) -> bool {
    key.starts_with('_')
        && key.bytes().any(|c| c != b'_')
        && key.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
        && !matches!(
            key,
            "__name__"
                | "__doc__"
                | "__loader__"
                | "__package__"
                | "__spec__"
                | "__path__"
                | "__file__"
                | "__cached__"
                | "__builtins__"
                | "__dict__"
                | "__class__"
                | "__getattr__"
                | "__dir__"
                | "__all__"
                | "__annotations__"
                | "__annotate__"
                | "__import__"
                | "__initializing__"
        )
}
