//! 静态原生 registrar 能力ID与顺序。此集合只描述依赖，不是源码/导入权限。
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum ClosedRegistrarId {
    Core,
    Math,
    RegexTextWrap,
    Collections,
    Types,
    Functools,
    ContextTyping,
    Future,
    DateTime,
    String,
    Warnings,
    Os,
}

impl ClosedRegistrarId {
    pub const ALL: [Self; 12] = [
        Self::Core,
        Self::Math,
        Self::RegexTextWrap,
        Self::Collections,
        Self::Types,
        Self::Functools,
        Self::ContextTyping,
        Self::Future,
        Self::DateTime,
        Self::String,
        Self::Warnings,
        Self::Os,
    ];

    pub const fn bit(self) -> u32 {
        match self {
            Self::Core => 1,
            Self::Math => 2,
            Self::RegexTextWrap => 4,
            Self::Collections => 8,
            Self::Types => 16,
            Self::Functools => 32,
            Self::ContextTyping => 64,
            Self::Future => 128,
            Self::DateTime => 256,
            Self::String => 512,
            Self::Warnings => 1024,
            Self::Os => 2048,
        }
    }

    pub const fn dependencies(self) -> u32 {
        match self {
            Self::Core => 0,
            Self::ContextTyping => Self::Core.bit() | Self::Collections.bit(),
            _ => Self::Core.bit(),
        }
    }

    pub const fn modules(self) -> &'static [&'static str] {
        match self {
            Self::Core => &["sys", "builtins"],
            Self::Math => &["math"],
            Self::RegexTextWrap => &["re", "textwrap"],
            Self::Collections => &["collections", "collections.abc"],
            Self::Types => &["types"],
            Self::Functools => &["functools"],
            Self::ContextTyping => &["contextlib", "typing"],
            Self::Future => &["__future__"],
            Self::DateTime => &["datetime"],
            Self::String => &["string"],
            Self::Warnings => &["warnings"],
            Self::Os => &["os", "os.path"],
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ClosedRegistrarSet {
    mask: u32,
}

impl ClosedRegistrarSet {
    /// 只是完整静态依赖的候选集合；不能用于绕过 ClosedNativeRegistrationPlan。
    pub fn from_required(ids: impl IntoIterator<Item = ClosedRegistrarId>) -> Self {
        let mut mask = ClosedRegistrarId::Core.bit();
        for id in ids {
            mask |= id.bit();
        }
        loop {
            let previous = mask;
            for id in ClosedRegistrarId::ALL {
                if mask & id.bit() != 0 {
                    mask |= id.dependencies();
                }
            }
            if mask == previous {
                break;
            }
        }
        Self { mask }
    }

    pub const fn mask(self) -> u32 {
        self.mask
    }

    pub const fn grouped(self) -> bool {
        self.mask & !3 != 0
    }

    pub fn ordered(self) -> impl Iterator<Item = ClosedRegistrarId> {
        ClosedRegistrarId::ALL
            .into_iter()
            .filter(move |id| self.mask & id.bit() != 0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn physical_group_ids_order_and_dependency_closure() {
        let set = ClosedRegistrarSet::from_required([
            ClosedRegistrarId::Os,
            ClosedRegistrarId::ContextTyping,
            ClosedRegistrarId::ContextTyping,
        ]);
        assert_eq!(set.mask(), 2057 + 64);
        assert!(set.grouped());
        assert_eq!(
            set.ordered().collect::<Vec<_>>(),
            [
                ClosedRegistrarId::Core,
                ClosedRegistrarId::Collections,
                ClosedRegistrarId::ContextTyping,
                ClosedRegistrarId::Os,
            ]
        );
        let all = ClosedRegistrarSet::from_required(ClosedRegistrarId::ALL);
        assert_eq!(all.mask(), 4095);
        let names = all
            .ordered()
            .flat_map(ClosedRegistrarId::modules)
            .collect::<Vec<_>>();
        assert_eq!(
            names
                .iter()
                .copied()
                .collect::<std::collections::BTreeSet<_>>()
                .len(),
            names.len()
        );
        assert!(!ClosedRegistrarSet::from_required([ClosedRegistrarId::Math]).grouped());
    }
}
