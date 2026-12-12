"""现生成可审查的算术图；只在独立工具环境运行，绝不把生成器打进产品。"""
import sys

import onnx
from onnx import TensorProto, helper

tensor = helper.make_tensor_value_info
op = helper.make_node
graph = helper.make_graph(
    [
        op('ReduceMean', ['features'], ['mean'], axes=[1, 2], keepdims=0),
        op('Cast', ['lengths'], ['length_float'], to=TensorProto.FLOAT),
        op('Div', ['length_float', 'scale'], ['fraction']),
        op('Add', ['mean', 'fraction'], ['sum_score']),
        op('Sub', ['mean', 'fraction'], ['diff_score']),
    ],
    'two-input-cpu',
    [tensor('features', TensorProto.FLOAT, [1, 60, 8]), tensor('lengths', TensorProto.INT64, [1])],
    [tensor(name, TensorProto.FLOAT, [1]) for name in ('sum_score', 'diff_score')],
    [helper.make_tensor('scale', TensorProto.FLOAT, [1], [100.0])],
)
model = helper.make_model(graph, ir_version=7, opset_imports=[helper.make_opsetid('', 14)])
onnx.checker.check_model(model, full_check=True)
onnx.save(model, sys.argv[1])
