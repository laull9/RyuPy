//! RyuPy 的公共底座。
//!
//! 只放「每一层都要用、且与具体 IR 无关」的东西：
//! - [`source`]：源文件登记表与 [`Span`]
//! - [`diagnostic`]：统一的诊断结构与 ariadne 渲染
//!
//! 约束：本 crate 不得依赖任何其它 `ryupy-*` crate。

mod instance_capabilities;
pub use instance_capabilities::{
    InstanceCapabilities, PublicationSite, StableStarRole, ordered_private_member,
};
pub mod diagnostic;
pub mod source;

pub use diagnostic::{Diagnostic, Diagnostics, Label, Severity};
pub use ruff_text_size::{Ranged, TextRange, TextSize};
pub use source::{FileId, SourceDb, SourceFile, Span};

/// CPython 3.9/3.12 编译常量中的 ASCII 名字字符和单个 Latin-1 字符具有共享身份。
/// 仅独立 exec 的代码常量所有权使用；不是运行期字符串驻留规则。
pub fn shared_code_string(text: &str) -> bool {
    text.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
        || (text.chars().count() == 1 && text.chars().next().is_some_and(|c| c as u32 <= 255))
}
