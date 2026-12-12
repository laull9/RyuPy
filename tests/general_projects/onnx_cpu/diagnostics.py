"""只分离 ORT CPU wheel 在特定 Linux runner 发出的固定 DRM 探测警告。"""
import re

_DRM_WARNING = re.compile(
    rb'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{9} '
    rb'\[W:onnxruntime:Default, device_discovery\.cc:164 DiscoverDevicesForPlatform\] '
    rb'GPU device discovery failed: device_discovery\.cc:89 ReadFileContents Failed to open file: '
    rb'"/sys/class/drm/card0/device/vendor"'
)


def inference_stderr(data, platform):
    """至多去掉一条完整已知信息；其余原字节继续严格验收。"""
    if platform != "linux":
        return data, False
    lines = data.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if not line.endswith(b'\n'):
            continue
        candidate = line[:-1]
        if candidate.startswith(b'\x1b[0;93m') and candidate.endswith(b'\x1b[m'):
            candidate = candidate[len(b'\x1b[0;93m'):-len(b'\x1b[m')]
        if _DRM_WARNING.fullmatch(candidate):
            return b"".join(lines[:index] + lines[index + 1:]), True
    return data, False
