# def 时求值的默认实参、元数据文档字符串、函数体常量必须共享本次编译的表。
def define_metadata(run, scope):
    return run("def sample(arg='my doc!'):\n    'my doc!'\n    return arg\ndef other():\n    return 'my doc!'", scope)
document_a = {}
document_b = {}
define_metadata(exec, document_a)
define_metadata(exec, document_b)
sample_a = document_a["sample"]
sample_b = document_b["sample"]
print("metadata", sample_a.__doc__ is sample_a.__defaults__[0], sample_a.__doc__ is sample_b.__doc__, sample_a.__defaults__[0] is sample_b.__defaults__[0], document_a["other"]() is sample_a.__doc__)
