"""仅用 CPU 运行双输入 ONNX 图。路径、字节和宽度错误三种场景共享同一业务代码。"""
import json
from pathlib import Path
import sys

model = Path(__file__).resolve().with_name('model data.onnx')
# 故障测试在导入轮子前暂停，让外部驱动只移走本次私有解包树中的一个文件。
if sys.argv[1] == 'pause':
    print(str(model), flush=True)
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
    results.append([[str(value.dtype), list(value.shape), value.tolist()] for value in scores])
# 记录推理后仍实际映射的 ORT 映像，不能把随包路径或 __file__ 单独视作已加载。
images = []
for line in Path('/proc/self/maps').read_text().splitlines():
    if '/onnxruntime/capi/' in line and '.so' in line and 'r-x' in line:
        images.append(line.split(None, 5)[5])
print(json.dumps([str(model), session.get_providers(), results, images]))
