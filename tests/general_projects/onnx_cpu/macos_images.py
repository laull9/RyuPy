"""Mac arm64 固定 CPU wheel：分开核对实际 Mach-O 依赖与运行后 dyld 映像。"""
import json
from pathlib import Path

EXTENSION = Path('onnxruntime/capi/onnxruntime_pybind11_state.so')
SHARED = Path('onnxruntime/capi/libonnxruntime.1.23.2.dylib')
ARRAY = Path('numpy/core/_multiarray_umath.cpython-311-darwin.so')
BLAS = Path('numpy/.dylibs/libopenblas64_.0.dylib')
LIBPYTHON = Path('lib/libpython3.11.dylib')
SYSTEM = ('/usr/lib/', '/System/Library/')


def audit_wheel(site, owners=None):
    """在原始和部署树读取实际 arm64 加载命令；不从相似文件名推出运行依赖。"""
    from macho_audit import read_image

    for path in (EXTENSION, SHARED, ARRAY, BLAS):
        if owners is not None:
            assert path.as_posix() in owners[path.parts[0]]['files'], path
        image = read_image(site / path)
        assert image.architectures == {'arm64'}, (path, image)
        if path in (EXTENSION, SHARED):
            assert image.identity and image.identity.name == '@rpath/' + path.name, image
            assert all(dep.name.startswith(SYSTEM) for dep in image.dependencies), image
        if path == ARRAY:
            # 原始 NumPy 存在构建机 rpath，但这条边有明确的 @loader_path 目标。
            assert any(dep.name == '@loader_path/../.dylibs/' + BLAS.name
                       for dep in image.dependencies), image
    assert not (site / SHARED.parent / 'libonnxruntime.dylib').exists()


def observed(images, site, python, shim):
    """只允许系统目录、已验宿主 shim、精确 PBS 和当前轮子树；单文件退出后路径可消失。"""
    paths = []
    for name in images:
        path = Path(name)
        assert path.is_absolute() and '..' not in path.parts, name
        if not name.startswith(SYSTEM):
            paths.append(path.resolve())
    assert len(set(paths)) == len(paths), paths
    if shim is not None:
        assert shim in paths, paths
        paths.remove(shim)
    assert python / LIBPYTHON in paths, paths
    assert all(site / item in paths for item in (EXTENSION, ARRAY, BLAS)), paths
    # CPython 参考进程多导入的标准库扩展不与应用入口混为一谈。
    dylibs = []
    for path in paths:
        if path.is_relative_to(site):
            relative = path.relative_to(site)
            if relative.parts[0] == 'onnxruntime':
                assert relative in (EXTENSION, SHARED), path
            if path.suffix == '.dylib':
                dylibs.append(relative.as_posix())
        elif path == python / LIBPYTHON:
            dylibs.append(LIBPYTHON.as_posix())
        else:
            assert path.parent == python / 'lib/python3.11/lib-dynload' and path.suffix == '.so', path
    return sorted(dylibs)


def verify(images, site, work, mode, source, host):
    reference = work / 'oracle-path' / 'dyld.json'
    if mode == 'oracle':
        python = (work / '输入 数据/venv/bin/python').resolve(strict=True).parents[1]
        shim = None
    else:
        shim = Path(host['shim_library']).resolve()
        python = shim.parent / 'python'
        assert shim.name == 'libryupy_cpython.dylib'
        assert Path(host['python_library']).resolve() == python / LIBPYTHON
        assert Path(host['module_paths']['numpy.core._multiarray_umath']).resolve() == site / ARRAY
    actual = observed(images, site, python, shim)
    if mode == 'oracle' and source == 'path':
        reference.write_text(json.dumps(actual), encoding='utf-8')
    else:
        expected = json.loads(reference.read_text(encoding='utf-8'))
        assert actual == expected, (mode, source, actual, expected)
    print(mode, source, 'dyld 非系统 dylib（不含宿主 shim）：', actual,
          'ORT 版本库：', '已映射' if SHARED.as_posix() in actual else '未观察到映射', flush=True)
