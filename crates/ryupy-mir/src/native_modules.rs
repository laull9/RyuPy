//! 编译产品冷启动所需的有限原生模块；默认完整，只有driver显式冻结才裁去inspect。
/// 由 driver 冻结的接口集合；独立于模块 provider 的导入权限。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum NativeInterfacePolicy {
    TextUtf8V1,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct NativeModuleRequirements {
    pub inspect: bool,
    pub interfaces: Option<NativeInterfacePolicy>,
}
impl Default for NativeModuleRequirements {
    fn default() -> Self {
        Self {
            inspect: true,
            interfaces: None,
        }
    }
}
