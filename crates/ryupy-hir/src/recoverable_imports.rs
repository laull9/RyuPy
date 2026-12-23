//! 只在可恢复异常控制流中寻找同一导入可能产生下一代；不猜源文件如何抛错或经过几个模块。
use ryupy_syntax::{ParsedModule, ast};
use std::collections::BTreeSet;
type Names = BTreeSet<String>;
#[derive(Default)]
struct Flow {
    want: Names,
}
impl Flow {
    fn request(&mut self, name: &str, failed: &Names, imports: &mut Names) {
        if !name.contains('.') {
            if failed.contains(name) {
                self.want.insert(name.to_owned());
            }
            imports.insert(name.to_owned());
        }
    }
    fn block(&mut self, body: &[ast::Stmt], mut failed: Names, imports: &mut Names) -> Names {
        for stmt in body {
            match stmt {
                ast::Stmt::Import(s) => {
                    for alias in &s.names {
                        self.request(alias.name.as_str(), &failed, imports);
                    }
                }
                ast::Stmt::ImportFrom(s) if s.level == 0 => {
                    if let Some(name) = &s.module {
                        self.request(name.as_str(), &failed, imports);
                    }
                }
                ast::Stmt::Try(s) => {
                    let mut attempted = Names::new();
                    let success = self.block(&s.body, failed.clone(), &mut attempted);
                    imports.extend(attempted.iter().cloned());
                    let mut normal = self.block(&s.orelse, success, imports);
                    for h in &s.handlers {
                        let ast::ExceptHandler::ExceptHandler(handler) = h;
                        let incoming = failed.union(&attempted).cloned().collect();
                        normal.extend(self.block(&handler.body, incoming, imports));
                    }
                    failed = self.block(&s.finalbody, normal, imports);
                }
                ast::Stmt::If(s) => {
                    let previous = failed;
                    let mut next = self.block(&s.body, previous.clone(), imports);
                    for arm in &s.elif_else_clauses {
                        next.extend(self.block(&arm.body, previous.clone(), imports));
                    }
                    next.extend(previous);
                    failed = next;
                }
                ast::Stmt::For(s) => {
                    failed = self.repeated(&s.body, failed, imports);
                    failed = self.block(&s.orelse, failed, imports);
                }
                ast::Stmt::While(s) => {
                    failed = self.repeated(&s.body, failed, imports);
                    failed = self.block(&s.orelse, failed, imports);
                }
                ast::Stmt::With(s) => {
                    failed = self.block(&s.body, failed, imports);
                }
                ast::Stmt::FunctionDef(f) => {
                    self.repeated(&f.body, Names::new(), &mut Names::new());
                }
                ast::Stmt::ClassDef(c) => {
                    failed = self.block(&c.body, failed, imports);
                }
                ast::Stmt::Raise(_)
                | ast::Stmt::Return(_)
                | ast::Stmt::Break(_)
                | ast::Stmt::Continue(_) => break,
                _ => {}
            }
        }
        failed
    }
    // 单调有限集合；不依赖固定循环次数。函数下次调用也可能再次命中自身已处理的失败。
    fn repeated(&mut self, body: &[ast::Stmt], mut incoming: Names, imports: &mut Names) -> Names {
        loop {
            let out = self.block(body, incoming.clone(), imports);
            let size = incoming.len();
            incoming.extend(out);
            if incoming.len() == size {
                return incoming;
            }
        }
    }
}

pub fn recoverable_imports(module: &ParsedModule) -> BTreeSet<String> {
    let mut flow = Flow::default();
    flow.block(&module.module.body, Names::new(), &mut Names::new());
    flow.want
}
// 延期执行的函数可能被再次调用或由外层处理异常；该事实只授权冷观察，不强制整模块动态化。
pub fn potential_reentry(module: &ParsedModule) -> BTreeSet<String> {
    use ast::visitor::{Visitor, walk_stmt};
    #[derive(Default)]
    struct Sites {
        depth: usize,
        names: BTreeSet<String>,
    }
    impl<'a> Visitor<'a> for Sites {
        fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
            let boundary = matches!(stmt, ast::Stmt::FunctionDef(_) | ast::Stmt::Try(_));
            if boundary {
                self.depth += 1;
            }
            if self.depth > 0 {
                match stmt {
                    ast::Stmt::Import(s) => {
                        for a in &s.names {
                            let n = a.name.as_str();
                            if !n.contains('.') {
                                self.names.insert(n.to_owned());
                            }
                        }
                    }
                    ast::Stmt::ImportFrom(s) if s.level == 0 => {
                        if let Some(n) = &s.module {
                            self.names.insert(n.to_string());
                        }
                    }
                    _ => {}
                }
            }
            walk_stmt(self, stmt);
            if boundary {
                self.depth -= 1;
            }
        }
    }
    let mut s = Sites::default();
    s.visit_body(&module.module.body);
    s.names
}
#[cfg(test)]
mod tests {
    use super::*;
    fn wanted(src: &str) -> Vec<String> {
        let mut db = ryupy_base::SourceDb::default();
        let f = db.add("test.py", src);
        let (p, d) = ryupy_syntax::parse(f, src);
        assert!(d.is_empty());
        recoverable_imports(&p).into_iter().collect()
    }
    #[test]
    fn only_requests_after_a_handled_attempt_need_independent_execution() {
        assert_eq!(
            wanted("try:\n import a as first\nexcept ValueError:\n pass\nfrom a import f\n"),
            ["a"]
        );
        assert_eq!(
            wanted("try:\n import a\nexcept Exception:\n import a\n"),
            ["a"]
        );
        assert_eq!(
            wanted("for n in [0,1]:\n try:\n  import a\n except Exception:\n  continue\n"),
            ["a"]
        );
        assert_eq!(
            wanted("def launch():\n try:\n  import a\n except Exception:\n  return\n"),
            ["a"]
        );
        assert!(wanted("import a\ntry:\n import a\nexcept Exception:\n pass\n").is_empty());
        assert!(wanted("try:\n import a\nfinally:\n pass\nimport a\n").is_empty());
        assert!(wanted("try:\n import a\n import a\nexcept Exception:\n pass\n").is_empty());
        assert!(
            wanted("try:\n def deferred():\n  import a\nexcept Exception:\n pass\nimport a\n")
                .is_empty()
        );
    }
}
