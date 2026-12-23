# 有些遥测解码配置缺字段。运行失败后，从业务帧读出刚才传入的代码对象/函数。
telemetry_events=[]
def select_sensor(t):
    telemetry_events.append(t)
    return t
def sensor_codec(ready):
    return compile(("def sample():\n" "    return packet + bias\n" "reading = sample()")
        if select_sensor(ready) else
        ("def sample():\n" "    return absent\n" "reading = sample()"),
        "sensor-stream.py","exec")
def consume_sensor(code, count):
    g={"packet":count,"bias":5}; l={}
    try:
        exec(code,g,l)
    except NameError as problem:
        path=[]
        tb=problem.__traceback__
        while tb is not None:
            fc=tb.tb_frame.f_code
            if fc.co_filename=="sensor-stream.py":
                path.append((fc.co_name,fc is code,fc is l["sample"].__code__,tb.tb_lineno))
            tb=tb.tb_next
        print("diagnostic",path,"reading" in l,l["sample"].__globals__ is g)
    else:
        print("sample",l["reading"],"reading" in g,l["sample"].__globals__ is g)
    return l["sample"]
for ready in [False,True]:
    sc=sensor_codec(ready)
    s1=consume_sensor(sc,4)
    s2=consume_sensor(sc,9)
    print("held-code",s1.__code__ is s2.__code__,telemetry_events)
sensor_boot={}
exec("pass",sensor_boot)
sensor_built=sensor_boot["__builtins__"]
sensor_original=sensor_built["compile"]
def sensor_substitute(src,path,mode):
    telemetry_events.append("replace")
    return (src,path,mode)
def mutate_sensor(outcome):
    telemetry_events.append("change")
    sensor_built["compile"]=sensor_substitute
    if outcome=="raise":
        raise ValueError("condition")
    return outcome=="yes"
def direct_sensor(outcome):
    return compile("result = 37" if mutate_sensor(outcome) else "bad =", "sensor-late.py","exec")
try:
    code_before_change=direct_sensor("yes")
    dest={}
    exec(code_before_change,dest)
    print("captured",dest["result"],direct_sensor("no"),telemetry_events)
    try:
        direct_sensor("raise")
    except ValueError as ex:
        print("short",str(ex),telemetry_events)
finally:
    sensor_built["compile"]=sensor_original
try:
    direct_sensor("no")
except SyntaxError as ex:
    print("chosen-syntax",ex.filename,ex.lineno,ex.offset)
finally:
    sensor_built["compile"]=sensor_original
