"""仅用 CPU 运行双输入 ONNX 图。路径、字节和宽度错误三种场景共享同一业务代码。"""
import json
from pathlib import Path
import sys

model = Path(__file__).resolve().with_name('model data.onnx')
# 故障测试在导入轮子前暂停，让外部驱动只移走本次私有解包树中的一个文件。
if sys.argv[1] == 'pause':
    print(json.dumps(str(model)) if sys.platform == 'win32' else str(model), flush=True)
    input()

import numpy as np
import onnxruntime as ort

source = model.read_bytes() if sys.argv[1] == 'bytes' else str(model)
options = ort.SessionOptions()
options.intra_op_num_threads = 1
options.inter_op_num_threads = 1
session = ort.InferenceSession(source, sess_options=options, providers=['CPUExecutionProvider'])
width = int(sys.argv[2])
features = np.arange(60 * width, dtype=np.float32).reshape(1, 60, width) / 480
results = []
for values, length in [(features, 60), (-features, 60), (features, 30)]:
    inputs = {'features': values, 'lengths': np.array([length], dtype=np.int64)}
    scores = session.run(['sum_score', 'diff_score'], inputs)
    # 配对专用：第一组 session.run 已返回，后续仍验证全部数值与真实加载路径。
    if sys.argv[1] == 'first' and not results:
        print('FIRST_RESULT', flush=True)
    results.append([[str(value.dtype), list(value.shape), value.tolist()] for value in scores])
# 记录推理后仍实际映射的 ORT 映像，不能把随包路径或 __file__ 单独视作已加载。
images = []
if sys.platform == 'darwin':
    # 只查询已经加载的进程符号，不主动打开待测 dylib。取两次一致的快照才继续。
    import ctypes
    dyld = ctypes.CDLL(None)
    count = dyld._dyld_image_count
    count.argtypes = []
    count.restype = ctypes.c_uint32
    image_name = dyld._dyld_get_image_name
    image_name.argtypes = [ctypes.c_uint32]
    image_name.restype = ctypes.c_char_p
    for attempt in range(2):
        snapshot = []
        total = count()
        for index in range(total):
            name = image_name(index).decode('utf-8')
            if name.endswith('.dylib') or name.endswith('.so'):
                snapshot.append(name)
        if total != count() or (attempt and snapshot != images):
            raise RuntimeError('dyld 快照期间映像集合发生变化')
        images = snapshot
    # 解包树退出后即删除；在进程内固定 @loader_path 展开后的本地真实路径。
    local_images = []
    for name in images:
        if not name.startswith('/usr/lib/') and not name.startswith('/System/Library/'):
            if not name.startswith('/'):
                raise RuntimeError('dyld 返回非绝对映像名：' + name)
            local_images.append(str(Path(name).resolve(strict=True)))
    images = local_images
elif sys.platform != 'win32':
    for line in Path('/proc/self/maps').read_text().splitlines():
        if '/onnxruntime/capi/' in line and '.so' in line and 'r-x' in line:
            images.append(line.split(None, 5)[5])
print(json.dumps([str(model), session.get_providers(), results, images]))
