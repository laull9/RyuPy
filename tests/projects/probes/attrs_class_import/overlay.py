"""仅在已验证的整数试验树叠加类体 import 试验；不开启时仍必须拒绝。"""
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def edit(file, old, new):
    path = Path("crates/ryupy-" + file)
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError((path, old))
    path.write_text(source.replace(old, new))


if (Path.cwd() != Path(os.environ["RUNNER_TEMP"]).resolve() / "B"
        or git("rev-parse", "HEAD") != "18290fd7d30780aa84a8c2e8e5dde16bcee63767"
        or git("write-tree") != "34df9ecf713cef921276b9d0cfc49cf687297a61"
        or git("diff", "--name-only") or git("ls-files", "--others", "--exclude-standard")):
    raise ValueError("类体试验必须从指定的整数叠加树开始")

for target, deps in [("hir", []), ("ty", ["hir"]), ("mir", ["hir", "ty"]),
                     ("driver", ["mir"]), ("cli", ["driver"])]:
    forwarded = ", ".join(f'"ryupy-{dep}/class-import-trial"' for dep in deps)
    features = f"[features]\nclass-import-trial = [{forwarded}]"
    if target == "ty":
        edit("ty/Cargo.toml", "[dependencies]", features + "\n\n[dependencies]")
    else:
        edit(target + "/Cargo.toml", "[features]", features)

flag = '#[cfg(feature = "class-import-trial")]'
shutil.copyfile(HERE / "class_import_trial.rs", "crates/ryupy-hir/src/class_import_trial.rs")
edit("hir/src/lib.rs", "mod class_body;", "mod class_body;\n" + flag + "\nmod class_import_trial;")
edit("hir/src/scope.rs", "    pub(crate) package_key_guards:", """    #[cfg(feature = "class-import-trial")]
    pub(crate) class_imports: FxHashMap<TextRange, (Name, u32)>,
    pub(crate) package_key_guards:""")
anchor = "    crate::runtime_bases::register(&parsed.module.body, globals, slots);"
edit("hir/src/module_definition_bindings.rs", anchor, """    #[cfg(feature = "class-import-trial")]
    crate::class_import_trial::register(&parsed.module.body, globals);
""" + anchor)
edit("hir/src/class_hir.rs", "pub enum ClassItemKind {", """pub enum ClassItemKind {
    /// 只在诊断模块中使用既有 ImportModule；不向模块作用域写入同名变量。
    #[cfg(feature = "class-import-trial")]
    ClassImport { name: Name, line: u32 },""")
anchor = "            ast::Stmt::Pass(_) => {}"
edit("hir/src/class_body.rs", anchor, """            #[cfg(feature = "class-import-trial")]
            ast::Stmt::Import(_) if !special && base.is_none()
                && class_names.legacy_class_body && !class_names.prepared_namespace
                && globals.class_imports.contains_key(&stmt.range()) => {
                let (name, line) = globals.class_imports[&stmt.range()].clone();
                body.push(ClassItem {
                    kind: ClassItemKind::ClassImport { name: name.clone(), line },
                    range: stmt.range(),
                });
                class_names.insert(name);
            }
""" + anchor)
anchor = "            crate::hir::ClassItemKind::NestedClass(id) => {"
edit("hir/src/pretty_class.rs", anchor, """            #[cfg(feature = "class-import-trial")]
            crate::hir::ClassItemKind::ClassImport { name, .. } => {
                writeln!(out, "{pad}    import {name}").unwrap();
            }
""" + anchor)
anchor = "                ryupy_hir::ClassItemKind::NestedClass(_) => {}"
edit("ty/src/check.rs", anchor, """                #[cfg(feature = "class-import-trial")]
                ryupy_hir::ClassItemKind::ClassImport { .. } => {}
""" + anchor)

# 复用默认模块加载器与现成的延后发布顺序，绝不把空基类改作动态单基。
edit("mir/src/build_stmts.rs", "    fn import_value(", "    pub(crate) fn import_value(")
anchor = "        let deferred_publication = ordinary_mi || deferred_runtime_base;"
edit("mir/src/build_class.rs", anchor, anchor + """
        #[cfg(feature = "class-import-trial")]
        let deferred_publication = deferred_publication || contains_class_import(&cls.body);""")
anchor = "                ClassItemKind::NestedClass(class) => self.build_class_def(class),"
edit("mir/src/build_class.rs", anchor, """                #[cfg(feature = "class-import-trial")]
                ClassItemKind::ClassImport { name, line } => {
                    self.emit_line(line);
                    self.guard_instance_import();
                    let module = self.import_value(name.as_str());
                    self.emit_set_attr(class_object.clone(), name.as_str(), module);
                }
""" + anchor)
with Path("crates/ryupy-mir/src/build_class.rs").open("a") as file:
    file.write("""
#[cfg(feature = "class-import-trial")]
fn contains_class_import(items: &[ryupy_hir::ClassItem]) -> bool {
    items.iter().any(|item| match &item.kind {
        ClassItemKind::ClassImport { .. } => true,
        ClassItemKind::If { body, orelse, .. } => {
            contains_class_import(body) || contains_class_import(orelse)
        }
        _ => false,
    })
}
""")
with Path("crates/ryupy-mir/src/ordinary_mi_tests.rs").open("a") as file:
    file.write("\n" + (HERE / "mir_cases.rs").read_text())
git("add", "--", "crates")
git("diff", "--cached", "--check")
tree = git("write-tree")
print("class import tree", tree)
if tree != "c0afaa32762e35264c015d5670d9498f23ea825a":
    raise ValueError(tree)
