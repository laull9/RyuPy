def prepare_left():
    return compile("def item():\n    return 9917", "left-origin.py", "exec")
def prepare_right():
    return compile("def item():\n    return 9917", "right-origin.py", "exec")
left_code = prepare_left()
right_code = prepare_right()
left_space = {}
right_space = {}
exec(left_code, left_space)
exec(right_code, right_space)
print("filenames", left_code.co_filename, right_code.co_filename, left_space["item"].__code__.co_filename, right_space["item"].__code__.co_filename)
print("compare", left_code == right_code, left_code is right_code, left_space["item"]() is right_space["item"]())
