# Canonical exact-str API; output codepoints, not UTF-8 surrogates.
def points(value):
    return [ord(ch) for ch in value]

def direct(text, width, fill):
    return text.ljust(width, fill)

def default(text, width):
    return text.ljust(width)

def saved(text, width, fill):
    method = text.ljust
    return method(width, fill)

def root(text, width, fill):
    return str.ljust(text, width, fill)

# No input is large enough to allocate an unsafe result.
high, low = chr(0xd83d), chr(0xde00)
split = high + low
astral = chr(0x1f600)
for label, text, width, fill in (
    ('ascii', 'abc', 7, 'x'),
    ('empty', '', 4, 'z'),
    ('equal', 'abc', 3, 'x'),
    ('smaller', 'abc', 1, 'x'),
    ('negative', 'abc', -4, 'x'),
    ('minimum', 'abc', -(1 << 63), 'x'),
    ('bool-false', 'abc', False, 'x'),
    ('bool-true-empty', '', True, 'x'),
    ('bmp', '界', 4, 'é'),
    ('combining', 'e' + chr(0x301), 4, chr(0x301)),
    ('nul', 'a' + chr(0), 5, chr(0)),
    ('astral-fill', 'abc', 5, astral),
    ('astral-text', astral + 'x', 4, 'z'),
    ('isolated-high', high, 4, 'z'),
    ('isolated-low-fill', 'z', 4, low),
    ('across-high-low', high, 4, low),
    ('split-pair', split, 4, 'z'),
    ('split-pair-no-pad', split, 2, 'z'),
    ('astral-v-split', astral, 2, low),
    ('empty-width-zero', '', 0, 'z'),
):
    for route in (direct, saved, root):
        try:
            value = route(text, width, fill)
        except AttributeError as error:
            print('case', label, route.__name__, 'missing', type(error).__name__, str(error))
        else:
            print('case', label, route.__name__, 'value', points(value), len(value), type(value) is str, value is text)
for text, width in (('abc', 0), ('abc', 7), ('', 3), (astral, 3), (split, 3)):
    try:
        value = default(text, width)
    except AttributeError as error:
        print('default', points(text), width, 'missing', type(error).__name__, str(error))
    else:
        print('default', points(text), width, 'value', points(value), len(value), type(value) is str, value is text)
