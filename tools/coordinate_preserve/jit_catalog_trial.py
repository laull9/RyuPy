"""只在 50351f07 的独立源码归档中验证 JIT 位置候选；仓库内不覆盖产品或 oracle。"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

SOURCE = "50351f0710f431dff9556f881acc649b6b121e88"
TREE = "48a84cf9156eff96e54929384dd6c330d0020483"
ORACLE = "tools/coordinate_preserve/catalog_origins.py"
LOCK = "4f74a494f1619ee0610a9257664b012e1d1375a446ff957e80697b69a906fe18"
NEW = "runtime/RyuPy.Runtime/PyJitCatalog.cs"
EXPECTED = {
    "crates/ryupy-driver/src/lib.rs": "8291faeebfd5da52fcc7a1bc3678f77caba852da30197737479d2cfa124b24b1",
    "crates/ryupy-driver/src/optional_sources.rs": "b5bf86a2e7081ee728f00d10a18dcbd4211dd177005b49398c962422e0861d0f",
    "crates/ryupy-driver/src/source_catalog.rs": "b7a2f38a71a0affcdd9a19471ee9e1fc766ed3113a097cc8b6156d9597b7f538",
    "runtime/RyuPy.Runtime/PyApplicationLayout.cs": "4365c3cd6b29338e349ba03b6fc1e7d19d9b16f7a975b9a35e912a3c6d3fea24",
    "runtime/RyuPy.Runtime/PyModuleCandidates.cs": "45c503978395671fb7dcd4e1d0277a5406e3149c0afb5e049c9fd3118969b0b0",
    "runtime/RyuPy.Runtime/PyJitCatalog.cs": "8ac0a1baa37503192c97f064af273fcab52d9370bbd3c0bd0bf0343f455cc961",
    "runtime/RyuPy.Runtime.Tests/PyApplicationLayoutTests.cs": "364055e932f5529b95fbe28100db71cc232eba206469ce3fa2577725c9a9c6f6",
    "crates/ryupy-driver/src/catalog_default_tests.rs": "721b89a989e4edee43f1fdd18a8dcce510f5ba0590d7d22869846c980f09e296"
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root, repo, after):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args])
    assert git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines() == [SOURCE, TREE]
    assert root == root.resolve(strict=True) and not root.is_relative_to(repo)
    assert not root.is_relative_to(Path(__file__).resolve().parents[2])
    assert not any((p / ".git").exists() for p in (root, *root.parents))
    original = {}
    for line in git("ls-tree", "-rz", "HEAD").decode().split("\0"):
        if line:
            fields, name = line.split("\t", 1)
            mode, kind, blob = fields.split()
            assert mode in ("100644", "100755") and kind == "blob"
            original[name] = blob
    assert NEW not in original and set(EXPECTED) - {NEW} <= original.keys()
    paths = list(root.rglob("*"))
    assert not any(p.is_symlink() for p in paths)
    assert {str(p.relative_to(root)) for p in paths if not p.is_dir()} == original.keys() | ({NEW} if after else set())
    for name, blob in original.items():
        path = root / name
        assert path.is_file() and path.stat().st_nlink == 1, name
        data = path.read_bytes()
        same = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == blob
        assert same == (not after or name not in EXPECTED), name
    assert digest(root / ORACLE) == LOCK
    if after:
        assert {key: digest(root / key) for key in EXPECTED} == EXPECTED


def install(root):
    def edit(name, old, new):
        file = root / name
        src = file.read_text()
        assert name in EXPECTED and src.count(old) == 1, name
        file.write_text(src.replace(old, new))

    # 令牌验证后签发本次成员；仅目录 JIT 注册前包装位置，不碰原报告。
    edit("crates/ryupy-driver/src/source_catalog.rs",
         "    pub(crate) fn authenticates(", r'''    // 调用者刚以同一个 token 核过实际字节；部署身份还须属于本次输出根和模块角色。
    #[cfg(target_os = "linux")]
    pub(crate) fn jit_member(&self, out: &Path, name: &str, kind: SourceKind) -> Result<String> {
        let entry = &ENTRIES[self.index];
        let member = format!("compiler-sources/{VERSION}/{}", entry.path);
        anyhow::ensure!(
            name == entry.name && kind == entry.kind && self.deployed == absolute(out)?.join(&member),
            "JIT catalog 位置与本次部署身份不符"
        );
        Ok(member)
    }

    pub(crate) fn authenticates(''')
    edit("crates/ryupy-driver/src/optional_sources.rs",
         "    pub locations: BTreeMap<String, serde_json::Value>,", "    pub locations: BTreeMap<String, serde_json::Value>,\n    #[cfg(target_os = \"linux\")]\n    jit_catalog: BTreeMap<String, String>,")
    edit("crates/ryupy-driver/src/optional_sources.rs",
         "    pub(crate) fn runtime_payload(", r'''    /// 仅标准目录 JIT 的生成代码带部署锚；保留 v1/v2 的诊断绝对位置和权限边界。
    #[cfg(target_os = "linux")]
    pub(crate) fn bind_jit_catalog(&self, linked: &mut ryupy_mir::LinkedProgram) -> Result<()> {
        if self.jit_catalog.is_empty() {
            return Ok(());
        }
        let mut catalog = self.jit_catalog.clone();
        catalog.retain(|name, _| !self.deferred.contains_key(name));
        if catalog.is_empty() {
            return Ok(());
        }
        let payload = linked
            .optional_sources
            .as_mut()
            .context("JIT catalog 缺少候选计划")?;
        ensure!(
            self.runtime_payload()?.as_deref() == Some(payload.as_str())
                && catalog
                    .keys()
                    .all(|name| linked.candidate_modules.contains(name)),
            "JIT catalog 不属于本次候选图"
        );
        let plan: serde_json::Value = serde_json::from_str(payload)?;
        ensure!(
            matches!(plan["schema_version"].as_u64(), Some(1 | 2)),
            "JIT catalog 需要普通候选计划"
        );
        *payload = serde_json::to_string(&serde_json::json!({
            "schema_version": 4, "plan": plan, "catalog": catalog,
        }))?;
        Ok(())
    }

    pub(crate) fn runtime_payload(''')
    edit("crates/ryupy-driver/src/optional_sources.rs",
         "        }\n        let text = String::from_utf8(raw)", r'''            #[cfg(target_os = "linux")]
            if !aot && !sess.fixed_binding_build {
                let member = token.jit_member(&out, &name, kind)?;
                plan.jit_catalog.insert(name.clone(), member);
            }
        }
        let text = String::from_utf8(raw)''')
    edit("crates/ryupy-driver/src/lib.rs",
         "    // 先用完整的原生路径解析", r'''    // 只有本次目录 JIT 的 apphost 会把已部署的 catalog 成员随程序集整体迁移。
    #[cfg(target_os = "linux")]
    let linked = {
        let mut linked = linked;
        if !opts.aot
            && !sess.legacy_onefile_layout
            && !sess.omit_compiled_sources
            && !sess.fixed_binding_build
            && sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
        {
            sess.default_source_state.plan.bind_jit_catalog(&mut linked)?;
        }
        linked
    };
    // 先用完整的原生路径解析''')

    # 冷注册只认编译器签发的相对名；旧 v1/v2/v3 与普通用户模块不重写。
    edit("runtime/RyuPy.Runtime/PyApplicationLayout.cs",
         "Layout(string DependencyRoot, bool Canonical);", "Layout(string DependencyRoot, bool Canonical, bool AppHost = false);")
    edit("runtime/RyuPy.Runtime/PyApplicationLayout.cs",
         "return new(dependency, true);", "return new(dependency, true, value.GetProperty(\"entry_kind\").GetString() == \"apphost\");")
    edit("runtime/RyuPy.Runtime/PyApplicationLayout.cs",
         "    internal static Layout ResolveForDirectory", r'''    // SDK apphost 的目标始终是 internal/入口.dll。既有 marker 缺失时也不另找部署根。
    internal static string JitCatalogRoot(string directory)
    {
        var layout = ResolveForDirectory(directory);
        string root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(directory));
        if (Path.GetFileName(root) != "internal" || layout.DependencyRoot != root
            || (layout.Canonical && !layout.AppHost)
            || (File.GetAttributes(root) & FileAttributes.ReparsePoint) != 0)
            throw new PyRuntimeError("catalog deployment requires the JIT application internal directory");
        return root;
    }

    internal static Layout ResolveForDirectory''')
    edit("runtime/RyuPy.Runtime/PyModuleCandidates.cs",
         "        foreach (var code in CandidateCode.Values)", r'''        JsonElement catalog = default;
        if (version == 4)
        {
            RequireCandidateFields(root, "schema_version", "plan", "catalog");
            catalog = root.GetProperty("catalog");
            root = root.GetProperty("plan");
            if (!root.TryGetProperty("schema_version", out var inner))
                throw new PyValueError("missing JIT source plan");
            version = inner.GetInt32(); // 只允许旧 JIT v1/v2，不可包装 v3 或递归。
        }
        foreach (var code in CandidateCode.Values)''')
    edit("runtime/RyuPy.Runtime/PyModuleCandidates.cs",
         "        foreach (var pair in dependencies) CandidateDependencies.Add", r'''        if (catalog.ValueKind != JsonValueKind.Undefined) BindJitCatalog(catalog, locations, errors);
        foreach (var pair in dependencies) CandidateDependencies.Add''')
    (root / NEW).write_text(r'''// 仅目录 JIT 生产者签发的「部署位置」；不改变候选资格、代码体、诊断名或资源类型。
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text.Json;

namespace RyuPy.Runtime;

public static partial class PyModules
{
    // 版本与具体成员只在编译器签发一次。这里仅查相对路径文法及原登记锚，不按模块名找文件。
    internal static string JitCatalogMember(JsonElement value, string file, bool isPackage, string anchor)
    {
        if (value.ValueKind != JsonValueKind.String || value.GetString() is not { Length: > 0 and <= 1024 } path)
            throw new PyValueError("invalid catalog member");
        string[] parts = path.Split('/');
        if (parts.Length < 3 || parts[0] != "compiler-sources" || parts[1].Length is 0 or > 255
            || !char.IsAsciiLetterOrDigit(parts[1][0]) || parts[1].EndsWith('.')
            || parts[^1] != file || !file.EndsWith(".py", StringComparison.Ordinal)
            || file.Length > 255 || isPackage != (file == "__init__.py")
            || !anchor.EndsWith("/" + path, StringComparison.Ordinal))
            throw new PyValueError("catalog member disagrees with registered path");
        foreach (char c in parts[1])
            if (!char.IsAsciiLetterOrDigit(c) && c is not ('.' or '-' or '_'))
                throw new PyValueError("invalid catalog namespace");
        for (int i = 2; i < parts.Length; i++)
        {
            string item = i == parts.Length - 1 ? parts[i][..^3] : parts[i];
            if (item.Length > 255 || item.Contains('.') || !ValidClosedName(item))
                throw new PyValueError("invalid catalog source component");
        }
        return path;
    }

    // 权威是生成代码传入的计划，不扫描目录或读取外置报告。旧目录 JIT 不保证保留源码，
    // 这里只计算初始位置；删改源文件不会触发重编译或改变候选的可执行性。
    private static void BindJitCatalog(JsonElement members, Dictionary<string, Registration> locations,
        Dictionary<string, string> errors)
    {
        if (!OperatingSystem.IsLinux() || !RuntimeFeature.IsDynamicCodeSupported)
            throw new PyValueError("catalog deployment requires Linux directory JIT");
        string root = PyApplicationLayout.JitCatalogRoot(AppContext.BaseDirectory);
        var names = StrictKeys(members);
        if (names.Count == 0 || names.Count > locations.Count)
            throw new PyValueError("empty or oversized catalog deployment");
        foreach (var member in members.EnumerateObject())
        {
            string name = member.Name;
            if (errors.ContainsKey(name) || Cache.ContainsKey(name)
                || !locations.TryGetValue(name, out var location)
                || !CandidateCode.TryGetValue(name, out var code)
                || !code.MetadataEnabled || !code.FileBackedByGlobal
                || code.Package != location.Package || code.File != location.File
                || code.ResourceLocation is not { Kind: 1 } source
                || source != location.ResourceLocation || code.ResolvedFile != location.ResolvedFile
                || source.Anchor != code.ResolvedFile)
                throw new PyValueError("catalog deployment disagrees with source registration");

            string path = Path.Combine(root, JitCatalogMember(member.Value, code.File, source.IsPackage, source.Anchor));
            var instance = code.InstanceCode;
            if (instance is not null && (instance.Name != name || instance.Package != code.Package
                || instance.File != code.ResolvedFile || instance.IsPackage != source.IsPackage))
                throw new PyValueError("catalog deployment disagrees with instance code");
            // 先只改本次解码的私有副本。两种执行 ABI 与 finder 使用同一个已解析的初值。
            locations[name] = new Registration(code.Package, code.File, code.Init, code.Get, code.Set,
                path, true, new ResourceLocation(source.IsPackage, 1, path), true,
                instance is null ? null : instance with { File = path });
        }
        foreach (string name in names) CandidateCode[name] = locations[name];
    }
}
''')

    # 独立 Rust 链接和运行时路径反证，不改 50351f07 的三路程序。
    with (root / "crates/ryupy-driver/src/catalog_default_tests.rs").open("a") as stream:
        stream.write(r'''
// 只证实普通 JIT 发射载荷；低层 compile 与落盘来源报告仍保留原始诊断来源。
#[cfg(target_os = "linux")]
#[test]
fn catalog_jit_deployment_anchors_require_same_plan_and_issued_candidates() {
    let tree = Tree::new();
    tree.write("entry.py", "import html.parser\n");
    let mut session = tree.session();
    session.module_environment_policy = ModuleEnvironmentPolicy::CatalogOnly;
    let mut linked = tree.compile(&mut session).unwrap();
    let plan = &session.default_source_state.plan;
    let original = linked.optional_sources.clone().unwrap();
    let candidates = std::mem::take(&mut linked.candidate_modules);
    assert!(plan.bind_jit_catalog(&mut linked).is_err());
    linked.candidate_modules = candidates;
    linked.optional_sources = Some("{}".into());
    assert!(plan.bind_jit_catalog(&mut linked).is_err());
    linked.optional_sources = Some(original.clone());
    plan.bind_jit_catalog(&mut linked).unwrap();
    let wire: serde_json::Value =
        serde_json::from_str(linked.optional_sources.as_ref().unwrap()).unwrap();
    assert_eq!(wire["schema_version"], 4);
    let old: serde_json::Value = serde_json::from_str(&original).unwrap();
    assert_eq!(wire["plan"], old);
    assert_eq!(plan.runtime_payload().unwrap(), Some(original));
    assert_eq!(wire["catalog"].as_object().unwrap().len(), 4);
    for (name, file) in [
        ("html", "html/__init__.py"),
        ("html.entities", "html/entities.py"),
        ("html.parser", "html/parser.py"),
        ("_markupbase", "_markupbase.py"),
    ] {
        let path = format!("compiler-sources/{}/{file}", source_catalog::VERSION);
        assert_eq!(wire["catalog"][name], path);
        let local = tree.0.join("out").join(path);
        assert_eq!(old["locations"][name]["path"], local.to_str().unwrap());
        tree.write(file, &std::fs::read_to_string(local).unwrap());
    }
    // 同次 session、同名同字节，现在都是用户文件，不能重用上一次的签发结果。
    let mut user = tree.compile(&mut session).unwrap();
    let before = user.optional_sources.clone();
    session
        .default_source_state
        .plan
        .bind_jit_catalog(&mut user)
        .unwrap();
    assert_eq!(before, user.optional_sources);
    assert!(
        session
            .module_environment_report
            .iter()
            .all(|r| !r.catalog_authenticated)
    );
}
''')
    test = root / "runtime/RyuPy.Runtime.Tests/PyApplicationLayoutTests.cs"
    original = test.read_text()
    assert original.endswith("}\n")
    test.write_text(original[:-2] + r'''    [Fact]
    public void JitCatalogRootNeverSearchesForAnotherInstallation()
    {
        string dependencies = WriteMarker("apphost");
        Assert.Equal(dependencies, PyApplicationLayout.JitCatalogRoot(dependencies));
        Assert.Throws<PyRuntimeError>(() => PyApplicationLayout.JitCatalogRoot(root));
        WriteMarker("native_aot");
        Assert.Throws<PyRuntimeError>(() => PyApplicationLayout.JitCatalogRoot(dependencies));
        File.Delete(Path.Combine(dependencies, PyApplicationLayout.Marker));
        Assert.Equal(dependencies, PyApplicationLayout.JitCatalogRoot(dependencies));
        Assert.Throws<PyRuntimeError>(() => PyApplicationLayout.JitCatalogRoot("internal"));
        WriteMarker("apphost");
        WriteMarkerUnderChild(dependencies);
        Assert.Throws<PyRuntimeError>(() => PyApplicationLayout.JitCatalogRoot(dependencies));

        static void WriteMarkerUnderChild(string directory)
        {
            var nested = Directory.CreateDirectory(Path.Combine(directory, "internal"));
            File.Copy(Path.Combine(directory, PyApplicationLayout.Marker), Path.Combine(nested.FullName, PyApplicationLayout.Marker));
        }
    }
    [Fact]
    public void CatalogRelativePathCannotReplaceTheRegisteredMember()
    {
        const string key = "compiler-sources/fixture-7/catalog/pkg/__init__.py";
        string Resolve(string relative, string anchor)
        {
            using var document = JsonDocument.Parse(JsonSerializer.Serialize(relative));
            return PyModules.JitCatalogMember(document.RootElement, "__init__.py", true, anchor);
        }
        Assert.Equal(key, Resolve(key, "/old/" + key));
        // 只有 catalog 相对路径被替换；同文件名、同角色、合法目录也不行。
        Assert.Throws<PyValueError>(() => Resolve(key.Replace("pkg", "other"), "/old/" + key));
        foreach (string path in new[] { key.Replace("pkg", ".."), key.Replace("pkg", ""),
            key.Replace("pkg", "alias\\x"), key.Replace("fixture-7", ".."), key.Replace("compiler-sources", "user") })
            Assert.Throws<PyValueError>(() => Resolve(path, "/old/" + path));
    }
'''+ "}\n")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("需要断言")
    archive, checkout, receipt = map(Path, sys.argv[1:])
    verify(archive, checkout, False)
    install(archive)
    verify(archive, checkout, True)
    receipt.write_text(json.dumps(dict(source=SOURCE, tree=TREE, oracle=LOCK, overlay=EXPECTED),
                                  indent=2, sort_keys=True))
