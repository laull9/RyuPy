import sys
import urllib.parse as u

def emit(label, action):
    try:
        result = action()
        print(label, "ok", repr(result))
    except Exception as e:
        print(label, "error", type(e).__name__, str(e))

def query(text, keep=False, strict=False, encoding="utf-8", errors="replace", maximum=None, separator="&"):
    return u.parse_qsl(text, keep, strict, encoding, errors, maximum, separator)

events = []
class Flag:
    def __init__(self, name, value, fail=False):
        self.name = name
        self.value = value
        self.fail = fail
    def __bool__(self):
        events.append(self.name)
        if self.fail:
            raise ValueError("flag failure")
        return self.value

def group():
    if sys.argv[1] == "order":
        cases = [
            ("interleaved", "a=1&b=2&a=3&b=4"),
            ("duplicate", "x=1&x=1&x=2"),
            ("escaped_key", "a=1&%61=2&b=3"),
            ("values", "x=a=b&x=%3D&=v"),
            ("empty_names", "=1&=2&x=3"),
            ("unicode", "甲=乙&x=😀&甲=丙"),
            ("mixed", "a=1;b=2&a=3"),
            ("blank", "b=&a=1&b=2"),
            ("plus", "a+b=c+d&x=%2b"),
        ]
        for label, text in cases:
            emit(label, lambda: query(text))
        emit("roundtrip", lambda: u.urlencode(query("a=1&b=2&a=3&plus=a%2Bb&space=a+b")))
        emit("blank_roundtrip", lambda: u.urlencode(query("a=&b=2&a=3", True)))
    elif sys.argv[1] == "edges":
        for label, text in [("empty", ""), ("empty_fields", "&&"), ("bare", "a"), ("mix", "a&b=&c=3&&"), ("trailing", "a=1&"), ("leading", "&a=1")]:
            for keep in [False, True]:
                for strict in [False, True]:
                    emit(label + ":" + str(keep) + ":" + str(strict), lambda: query(text, keep, strict))
        for label, text, maximum in [
            ("zero_empty", "", 0), ("negative_empty", "", -1), ("none_empty", "", None),
            ("one_empty", "", 1), ("zero_nonempty", "a=1", 0), ("negative_nonempty", "a=1", -1),
            ("limit_exact", "a=1&b=2", 2), ("limit_under", "a=1&b=2", 1),
            ("empty_count", "a=1&&b=2", 2), ("huge", "a=1", 10**80),
            ("negative_huge", "a=1", -(10**80)), ("true", "a=1", True),
            ("false", "a=1", False), ("float_lt", "a=1&b=2", 1.5),
            ("float_gt", "a=1&b=2", 2.5), ("max_before_strict", "a&b=2", 1)]:
            emit(label, lambda: query(text, False, False, maximum=maximum))
        emit("strict_limit", lambda: query("a&b=2", False, True, maximum=1))
        emit("empty_bad_sep", lambda: query("", separator=""))
        emit("nonempty_bad_sep", lambda: query("a=1", separator=""))
    elif sys.argv[1] == "codec":
        for label, text, sep in [
            ("semicolon", "a=1;b=2;a=3", ";"), ("double", "a=1||b=2||a=3", "||"),
            ("emoji", "a=1😀b=2😀a=3", "😀"), ("multi_unicode", "x=1甲乙y=2甲乙x=3", "甲乙"),
            ("overlap", "a=1aaaab=2", "aa"), ("escaped_separator", "a=%7C%7C||b=2", "||"),
            ("separator_equals", "a=1=b=2", "="), ("separator_plus", "a=1+b=2", "+"),
            ("nul_separator", "a=1\x00b=2", "\x00")]:
            emit(label, lambda: query(text, True, separator=sep))
        for label, text, encoding, errors in [
            ("utf8", "a=%E4%B8%AD&b=%F0%9F%98%80", "utf-8", "replace"),
            ("latin1", "a=%E9&b=%FF", "latin-1", "replace"), ("ascii_replace", "a=%FF", "ascii", "replace"),
            ("ascii_ignore", "a=x%FFy", "ascii", "ignore"), ("malformed_percent", "a=%&b=%G1&c=%1", "utf-8", "replace"),
            ("valid_strict", "a=%41&b=%C3%A9", "utf-8", "strict"),
            ("invalid_utf8_replace", "a=%FF", "utf-8", "replace"), ("invalid_utf8_ignore", "a=%FF", "utf-8", "ignore"),
            ("unchanged_nonascii", "甲=值", "utf-8", "replace"), ("escaped_nul", "a=%00", "utf-8", "replace")]:
            emit(label, lambda: query(text, encoding=encoding, errors=errors))
    elif sys.argv[1] == "callbacks":
        for label, text, keep, strict in [
            ("all_values", "a=1&b=2", Flag("keep", True), Flag("strict", True)),
            ("empty_field", "&a=1", Flag("keep", True), Flag("strict", False)),
            ("bare_keep", "a&b=2", Flag("keep", True), Flag("strict", False)),
            ("bare_skip", "a&b=2", Flag("keep", False), Flag("strict", False)),
            ("bare_strict", "a&b=2", Flag("keep", True), Flag("strict", True)),
            ("equal_blank", "a=&b=2", Flag("keep", True), Flag("strict", False)),
            ("keep_error", "a=&b=2", Flag("keep", True, True), Flag("strict", False)),
            ("strict_error", "&a=1", Flag("keep", True), Flag("strict", False, True)),
            ("empty", "", Flag("keep", True), Flag("strict", False))]:
            events.clear()
            emit(label, lambda: query(text, keep, strict))
            print(label + ":events", repr(events))
    elif sys.argv[1] == "controls":
        for label, text in [("ordered_map", "a=1&b=2&a=3"), ("blank_map", "a=&b=2"), ("bare_map", "a&b=2"), ("unicode_map", "甲=乙&x=😀"), ("percent_map", "a=%G1&x=%2b")]:
            emit(label, lambda: u.parse_qs(text))
        emit("map_keep", lambda: u.parse_qs("a=&b=2&a=3", True))
        emit("map_strict", lambda: u.parse_qs("a&b=2", False, True))
        emit("map_limit", lambda: u.parse_qs("a=1&b=2", max_num_fields=1))
        emit("map_separator", lambda: u.parse_qs("a=1||b=2", separator="||"))
        emit("encode_order", lambda: u.urlencode([("a", "1"), ("b", "2"), ("a", "3")]))
        emit("encode_doseq", lambda: u.urlencode({"a": ["1", "2"], "b": "a b"}, True))
        emit("split_type", lambda: u._splittype("HTTP://x?y=z"))
        emit("split_lexical", lambda: u._splittype("A B:tail"))
        emit("split_slash", lambda: u._splittype("a/b:c"))
        emit("split_none", lambda: u._splittype("plain"))
group()
