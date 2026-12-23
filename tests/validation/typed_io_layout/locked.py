"""用仓库同一份发行准备逻辑，额外锁定本实验的上游归档、头文件来源和 ILC 工具。"""
from hashlib import file_digest
from pathlib import Path
import json
import os
import subprocess
import sys
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
VERSION = "3.12.13"
BUILD = "20260807"
PREFIX = f"cpython-{VERSION}+{BUILD}-x86_64-unknown-linux-gnu-"
ARCHIVES = {
    PREFIX + "install_only.tar.gz": "5bd6f36fd7ef02b909234c94dca9994ef0da06ace3bc3cece4fe27870e9cdbbe",
    PREFIX + "pgo+lto-full.tar.zst": "5e69a659d2c126e0760ef951d052509f845a9d55f119ab03a3863811c58a5f49",
}
PACKS = {
    "microsoft.dotnet.ilcompiler": "18f4dfce0a64fdb6cfa248ca46d00f45798c324090a63bc4ea7f0ae712cc8cf6",
    "runtime.linux-x64.microsoft.dotnet.ilcompiler": "f6ebba312988b43aae8755fd4d85cda9e11fac5e92bca9e08cf0dd2b9236f505",
    "microsoft.net.illink.tasks": "214a4264933e9143fc1c39ba31e37640d03b6b71b4ec834c21d2bc07987f2ed9",
    "microsoft.aspnetcore.app.runtime.linux-x64": "68e9d3852c95670d001e05b0bee66bd5887efa25c63d12009f07863f97b97929",
    "microsoft.netcore.app.runtime.linux-x64": "4f48051ab89575999f426340665f1fa0f7545829b331902a9d993d513fe4a338",
    "microsoft.netcore.app.runtime.nativeaot.linux-x64": "481f9c0f1efd36d031c9a10126c50e361e519c673fcdfcfec9d277c2719b9c2d",
}
SDK = "10.0.404"
ILC = "10.0.15"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def verify(path, expected):
    with path.open("rb") as f:
        actual = file_digest(f, "sha256").hexdigest()
    require(actual == expected, (path, expected, actual))
    print(actual, path.name, flush=True)


def prepare_pbs():
    sys.path.insert(0, str(ROOT / "tests/cpython"))
    import ci_prepare_portable as ci
    sys.path.insert(0, str(ci.PREPARE.parent))
    import cpython_portable as driver
    require(Path(driver.__file__).resolve() == ci.PREPARE, "发行脚本路径")
    request = ci.request(VERSION, BUILD)
    cache = Path(request["cache_root"])
    require(not cache.exists(), "仅允许独立冷缓存")
    original = driver.fetch_asset
    seen = set()

    # 复用原始下载、分段检查、提取和许可准备；解压前另校验真实归档与官方 SHA。
    def verified(asset, destination):
        name = asset["name"]
        require(name in ARCHIVES and name not in seen, name)
        require(unquote(asset["browser_download_url"]) == driver.RELEASES + "download/" + BUILD + "/" + name, name)
        require(asset["digest"] == "sha256:" + ARCHIVES[name], name)
        original(asset, destination)
        verify(destination, ARCHIVES[name])
        seen.add(name)

    driver.fetch_asset = verified
    try:
        result = driver.prepare(request)
    finally:
        driver.fetch_asset = original
    require(seen == set(ARCHIVES), "必须有两份已核验归档")
    require(result["build"] == BUILD and result["url"] == driver.RELEASES + "tag/" + BUILD, result)
    root = Path(result["root"]).resolve(strict=True)
    require(root.is_relative_to(cache.resolve()) and not any(c in str(root) for c in "\r\n"), root)
    require(driver.cache_ready(root, VERSION, request["triple"], request["options"]), "不完整 PBS")
    verify(root / "PYTHON.json", "42649ae5893fbfc5dd821eec76d2cf9aa6607c4ade4bab8a25830fffbfdb8a9f")
    verify(root / "bin/python3.12", "703725ff8eb8d24d2af6c0de8664c9a6df41e7e512619fb2dd51884796f2c8c0")
    verify(root / "lib/libpython3.12.so.1.0", "3c545afc70ea7d93ba58545ec5632b1d877959932f9a4dba09c345b79c261e80")
    with Path(os.environ["GITHUB_ENV"]).open("a") as env:
        print("IO_PBS=" + str(root), file=env)


def prepare_feed(feed):
    sdk = Path(os.environ["DOTNET_ROOT"]) / "sdk" / SDK
    verify(sdk / "dotnet.dll", "2d939c145a33be6f3cf9be24da6cb6d2047c7ab291e4bf64e728cf1943223345")
    verify(sdk / "Microsoft.NETCoreSdk.BundledVersions.props",
           "460a6c06701db3436999d022aa785c9f590a47cc5233fa12f3b0ec250504bd27")
    feed.mkdir()
    for name, lock in PACKS.items():
        pkg = f"{name}.{ILC}.nupkg"
        url = f"https://api.nuget.org/v3-flatcontainer/{name}/{ILC}/{pkg}"
        subprocess.run(["curl", "--retry", "3", "--retry-all-errors", "--max-time", "360",
                        "--proto", "=https", "-fsSL", url, "-o", feed / pkg], check=True)
        verify(feed / pkg, lock)


def restore(project):
    # 主 CLI 与实验宿主独立。静态宿主必须从本次已锁定的六个官方归档恢复，禁止回退其他源。
    feed = Path(os.environ["IO_FEED"]).resolve(strict=True)
    root = project.parent.parent / ("ilc-" + project.parent.name)
    root.mkdir()
    env = dict(os.environ, NUGET_PACKAGES=str(root))
    subprocess.run(["dotnet", "restore", project, "-r", "linux-x64", "-p:Configuration=Release",
                    "--source", feed], cwd=project.parent, env=env, check=True)
    assets = json.loads((project.parent / "obj/project.assets.json").read_text())
    require([Path(k).resolve() for k in assets["packageFolders"]] == [root.resolve()], "其他 NuGet 缓存")
    used = set()
    for p in root.glob("*/*/*.nupkg"):
        name = p.parent.parent.name
        require(name in PACKS and name not in used and p.parent.name == ILC, p)
        verify(p, PACKS[name])
        used.add(name)
    require(used == set(PACKS), used)
    return env


if __name__ == "__main__":
    if sys.argv[1:] == ["pbs"]:
        prepare_pbs()
    elif sys.argv[1:] == ["feed"]:
        prepare_feed(Path(os.environ["IO_FEED"]))
    else:
        raise SystemExit("仅可选择 pbs 或 feed")
