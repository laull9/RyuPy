//! 记录原AST调用与实际HIR调用/callee的精确关系，不以range猜测synthetic节点身份。
use crate::{Body, ExprId, ExprKind};
use ryupy_syntax::ast;
pub(crate) fn record(body: &mut Body, source: &ast::Expr, id: ExprId) {
    if let ast::Expr::Call(call) = source
        && call.arguments.args.is_empty()
        && call.arguments.keywords.is_empty()
        && matches!(call.func.as_ref(), ast::Expr::Name(name) if name.id.as_str() == "globals")
        && let ExprKind::Call { callee, args } = &body.exprs[id].kind
        && args.is_empty()
    {
        body.direct_globals_calls.push((id, *callee));
    }
}

/// 只在原本未绑定的零参直接调用需要模块字典时自动换 ABI；名字相同的局部回调仍留旧路。
/// 整个普通模块须满足同一份 AOT 语法合同，JIT 不额外扩张。
pub fn ordinary_direct_globals_required(parsed: &ryupy_syntax::ParsedModule) -> bool {
    demand(parsed) && crate::validate_instance_aot_direct_globals(parsed, true).is_empty()
}

/// 新词法候选只扩大本来缺少直接globals运行语义的普通硬源，旧反射/重试/显式资格不变。
pub fn ordinary_nested_direct_globals_required(parsed: &ryupy_syntax::ParsedModule) -> bool {
    demand(parsed) && crate::validate_instance_aot_nested_direct_globals(parsed).is_empty()
}

/// 包角色及部署来源另由 driver 证明；语法准入只额外允许已有的包急切推导式环境。
pub fn package_direct_globals_required(parsed: &ryupy_syntax::ParsedModule) -> bool {
    demand(parsed) && crate::validate_package_aot_direct_globals(parsed).is_empty()
}

/// 每个站点来自本次解析的直属绝对语句；不是可变模块属性或用户名称列表。
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ReceiverStarSite {
    file: ryupy_base::FileId,
    range: ryupy_base::TextRange,
    source: String,
    ordinal: usize,
}
impl ReceiverStarSite {
    pub fn range(&self) -> ryupy_base::TextRange {
        self.range
    }
    pub fn source(&self) -> &str {
        &self.source
    }
    pub fn ordinal(&self) -> usize {
        self.ordinal
    }
}

/// 已匹配真实接收语句及其原有普通Instance语法需求。
#[derive(Clone, Debug)]
pub struct ReceiverStarRequest {
    sites: Vec<ReceiverStarSite>,
    direct_globals: bool,
}
impl ReceiverStarRequest {
    pub fn sites(&self) -> &[ReceiverStarSite] {
        &self.sites
    }
    pub fn direct_globals(&self) -> bool {
        self.direct_globals
    }
}

/// 普通实际星号站点自身需要动态命名空间；不能因此伪造直接globals()需求。
/// 其它旧语法和名字冲突仍由原完整普通Instance检查处理。
pub fn ordinary_receiver_star_request(
    parsed: &ryupy_syntax::ParsedModule,
) -> Option<ReceiverStarRequest> {
    use ryupy_syntax::ast::visitor::Visitor;
    let sites: Vec<_> =
        parsed
            .module
            .body
            .iter()
            .filter_map(|statement| {
                let ast::Stmt::ImportFrom(from) = statement else {
                    return None;
                };
                let raw = from.module.as_ref()?.as_str();
                (from.level == 0
            && !raw.is_empty() && !raw.contains('.') && raw != "__future__"
            && matches!(&from.names[..], [a] if a.name.as_str() == "*" && a.asname.is_none()))
            .then_some((from.range, raw.to_owned()))
            })
            .enumerate()
            .map(|(ordinal, (range, source))| ReceiverStarSite {
                file: parsed.file,
                range,
                source,
                ordinal,
            })
            .collect();
    if sites.is_empty() {
        return None;
    }
    let mut demand = Demand {
        certified: &sites,
        ..Default::default()
    };
    demand.visit_body(&parsed.module.body);
    let direct_globals = demand.direct;
    (!demand.conflict
        && crate::validate_instance_aot_direct_globals(parsed, direct_globals).is_empty())
    .then_some(ReceiverStarRequest {
        sites,
        direct_globals,
    })
}

/// 原直接globals接收试点入口仍只返回实际存在直接需求的完整站点。
pub fn ordinary_receiver_star_sites(
    parsed: &ryupy_syntax::ParsedModule,
) -> Option<Vec<ReceiverStarSite>> {
    let request = ordinary_receiver_star_request(parsed)?;
    request.direct_globals.then_some(request.sites)
}

fn demand(parsed: &ryupy_syntax::ParsedModule) -> bool {
    use ryupy_syntax::ast::visitor::Visitor;
    let mut demand = Demand::default();
    demand.visit_body(&parsed.module.body);
    demand.direct && !demand.conflict
}

#[derive(Default)]
struct Demand<'s> {
    certified: &'s [ReceiverStarSite],
    direct: bool,
    conflict: bool,
}

impl<'a> ast::visitor::Visitor<'a> for Demand<'_> {
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Call(c)
                if c.arguments.args.is_empty()
                    && c.arguments.keywords.is_empty()
                    && matches!(&*c.func, ast::Expr::Name(n) if n.id.as_str() == "globals") =>
            {
                self.direct = true;
                return;
            }
            // 裸读、写入和删除都不是本切片可判定的唯一内建需求。
            ast::Expr::Name(n) if n.id.as_str() == "globals" => self.conflict = true,
            ast::Expr::Lambda(_) => self.conflict = true,
            _ => {}
        }
        ast::visitor::walk_expr(self, expr);
    }

    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        if let ast::Stmt::ImportFrom(from) = stmt
            && from.level == 0
            && matches!(&from.names[..], [a] if a.name.as_str() == "*" && a.asname.is_none())
            && self.certified.iter().any(|s| {
                s.range == from.range
                    && from.module.as_ref().is_some_and(|m| m.as_str() == s.source)
            })
        {
            return;
        }
        match stmt {
            ast::Stmt::FunctionDef(f) => self.conflict |= f.name.as_str() == "globals",
            // class / 模式捕获 / 类型参数有自己的名字空间；暂不授予这个普通函数模块合同。
            ast::Stmt::ClassDef(_) | ast::Stmt::Match(_) | ast::Stmt::TypeAlias(_) => {
                self.conflict = true
            }
            _ => {}
        }
        ast::visitor::walk_stmt(self, stmt);
    }

    fn visit_parameter(&mut self, param: &'a ast::Parameter) {
        self.conflict |= param.name.as_str() == "globals";
        ast::visitor::walk_parameter(self, param);
    }

    fn visit_alias(&mut self, alias: &'a ast::Alias) {
        self.conflict |= alias.name.as_str() == "*"
            || alias.asname.as_ref().map_or_else(
                || alias.name.as_str().split('.').next() == Some("globals"),
                |name| name.as_str() == "globals",
            );
    }

    fn visit_except_handler(&mut self, handler: &'a ast::ExceptHandler) {
        let ast::ExceptHandler::ExceptHandler(h) = handler;
        self.conflict |= h.name.as_ref().is_some_and(|n| n.as_str() == "globals");
        ast::visitor::walk_except_handler(self, handler);
    }
}
