//! 独立CIL函数角色及其隐含调用ABI。
use crate::mir::FnId;
#[cfg(feature = "native-source-companion")]
use crate::mir::LocalId;

/// 同一Python定义的独立CIL核心关系；旧函数和模块入口保持Ordinary。
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub enum FunctionCore {
    #[default]
    Ordinary,
    /// 只由真实状态机拆分签发，链接仅允许重定位；不作为公开 Python 函数。
    #[cfg(feature = "native-coroutines")]
    #[doc(hidden)]
    InstanceResume(crate::generators::instance_resume::Binding),
    /// 显式候选静态薄体；真实Python形参后只接受object lease。
    StockThinStatic,
    /// 原typed核心保持ABI，冷缺省入口使用指定的通用体。
    TypedWithGeneric { generic: FnId },
    /// 只拥有通用参数/CFG和实际owner，不分配第二份Python元数据。
    GenericCompanion { canonical: FnId },
    /// 真实封闭调用边的私有受证wrapper变体；Python形参/元数据仍由canonical拥有。
    #[cfg(feature = "native-source-companion")]
    SourceProofCompanion {
        canonical: FnId,
        caller: FnId,
        generator: FnId,
        source: LocalId,
        actual_generator: LocalId,
        origin_generator: LocalId,
    },
}
impl FunctionCore {
    pub fn is_private_companion(self) -> bool {
        match self {
            Self::GenericCompanion { .. } => true,
            #[cfg(feature = "native-source-companion")]
            Self::SourceProofCompanion { .. } => true,
            _ => false,
        }
    }
    pub fn private_proof_parameters(self) -> usize {
        match self {
            #[cfg(feature = "native-source-companion")]
            Self::SourceProofCompanion { .. } => 2,
            _ => 0,
        }
    }
}
