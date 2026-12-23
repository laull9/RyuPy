def prepare_frames():
    return compile("def wrong():\n    return missing\nwrong_result = wrong()", "compiled-frame-origin.py","exec")
def probe(code, g):
    try:
        exec(code,g)
    except NameError as error:
        current=error.__traceback__
        while current is not None:
            frame_code=current.tb_frame.f_code
            if frame_code.co_filename=="compiled-frame-origin.py":
                print("frame",frame_code.co_name,frame_code is code,frame_code is g["wrong"].__code__,current.tb_lineno)
            current=current.tb_next
first=prepare_frames()
second=prepare_frames()
probe(first,{})
probe(first,{})
probe(second,{})
