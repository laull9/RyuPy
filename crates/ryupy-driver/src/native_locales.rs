//! 纯 native 的封闭 GNU 目录清单：编译时签发完整值，不把路径或脚本交给运行时。
//! 只在源码图真实请求标准库 gettext 时启用；本地模块和 provider 仍有原来的优先权。
use crate::modules::SourceModule;
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;
use std::io::Read;
use std::path::Path;

const LIMIT: u64 = 2 * 1024 * 1024;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Inventory {
    schema_version: u32,
    owner: String,
    catalogs: Vec<Catalog>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Catalog {
    language: String,
    domain: String,
    mo_hex: String,
}

fn valid(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 128
        && value != "."
        && value != ".."
        && value
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_.@-".contains(&b))
}

fn load(path: &Path) -> Result<Inventory> {
    let meta = crate::manifest_files::plain_metadata(path)?;
    ensure!(
        meta.is_file() && meta.len() <= LIMIT,
        "翻译清单必须是至多 2 MiB 的普通文件"
    );
    let mut bytes = Vec::new();
    std::fs::File::open(path)?
        .take(LIMIT + 1)
        .read_to_end(&mut bytes)?;
    ensure!(bytes.len() as u64 <= LIMIT, "翻译清单超限");
    let inventory: Inventory = serde_json::from_slice(&bytes).context("无效的原生翻译清单")?;
    ensure!(
        inventory.schema_version == 1 && inventory.catalogs.len() <= 64,
        "翻译清单版本或数量错误"
    );
    let mut seen = BTreeSet::new();
    for item in &inventory.catalogs {
        ensure!(
            valid(&item.language) && valid(&item.domain),
            "无效的语言或消息域"
        );
        ensure!(
            seen.insert((&item.language, &item.domain)),
            "重复的语言和消息域"
        );
        let data = &item.mo_hex;
        ensure!(
            data.len().is_multiple_of(2)
                && data.bytes().all(|b| b.is_ascii_hexdigit())
                && data
                    .get(..8)
                    .is_some_and(|s| s.eq_ignore_ascii_case("de120495")
                        || s.eq_ignore_ascii_case("950412de")),
            "目录必须为 GNU .mo 十六进制字节"
        );
    }
    Ok(inventory)
}

pub(crate) fn requested(sources: &[SourceModule]) -> bool {
    !sources.iter().any(|source| source.name == "gettext")
        && sources
            .iter()
            .filter(|source| !source.candidate)
            .any(|source| {
                ryupy_hir::imports::collect_all_imports(&source.parsed.module.body, &source.package)
                    .into_iter()
                    .any(|import| import.module == "gettext")
            })
}

pub(crate) fn freeze(
    request: Option<&Path>,
    requested: bool,
    linked: &ryupy_mir::LinkedProgram,
    fixed_binding: bool,
) -> Result<Option<String>> {
    if !requested || linked.external_provider.is_some() || fixed_binding {
        ensure!(
            request.is_none(),
            "翻译清单仅供直接导入标准库 gettext 的纯原生源码图使用"
        );
        return Ok(None);
    }
    let inventory = if let Some(path) = request {
        load(path)?
    } else {
        Inventory {
            schema_version: 1,
            owner: linked.modules[linked.entry].name.clone(),
            catalogs: vec![],
        }
    };
    ensure!(
        linked
            .modules
            .iter()
            .any(|(_, module)| module.name == inventory.owner),
        "翻译目录 owner 必须是该产品实际发射的源码模块"
    );
    let payload = serde_json::to_string(&inventory)?;
    ensure!(payload.len() as u64 <= LIMIT, "翻译清单序列化后超限");
    Ok(Some(payload))
}
