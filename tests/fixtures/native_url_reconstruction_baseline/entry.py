import sys
import urllib.parse as u

def emit(label, action):
    try:
        output = action()
        print(label, "ok", repr(output))
    except Exception as e:
        print(label, "error", type(e).__name__, str(e))

def split_case(parts):
    return u.urlunsplit(parts)

def parse_case(parts):
    return u.urlunparse(parts)

def group():
    if sys.argv[1] == "split":
        cases = [
            ("all_empty", ("", "", "", "", "")),
            ("path_only", ("", "", "relative", "", "")),
            ("query_only", ("", "", "", "x=1", "")),
            ("fragment_only", ("", "", "", "", "frag")),
            ("scheme_only", ("custom", "", "", "", "")),
            ("http_empty", ("http", "", "", "", "")),
            ("http_relative", ("http", "", "path", "", "")),
            ("http_absolute", ("http", "", "/path", "", "")),
            ("http_double", ("http", "", "//path", "", "")),
            ("http_triple", ("http", "", "///path", "", "")),
            ("path_double", ("", "", "//path", "", "")),
            ("path_triple", ("", "", "///path", "", "")),
            ("unknown_relative", ("custom", "", "path", "", "")),
            ("unknown_double", ("custom", "", "//path", "", "")),
            ("authority_only", ("", "example.test", "", "", "")),
            ("authority_relative", ("http", "example.test", "path", "", "")),
            ("authority_absolute", ("http", "example.test", "/path", "", "")),
            ("authority_double", ("http", "example.test", "//path", "", "")),
            ("authority_query", ("http", "example.test", "", "x=1", "")),
            ("authority_fragment", ("http", "example.test", "", "", "frag")),
            ("file_relative", ("file", "", "relative", "", "")),
            ("file_absolute", ("file", "", "/tmp/a", "", "")),
            ("mms_empty", ("mms", "", "", "", "")),
            ("mms_relative", ("mms", "", "relative", "", "")),
            ("rtsps_empty", ("rtsps", "", "", "", "")),
            ("rtsps_absolute", ("rtsps", "", "/p", "", "")),
            ("itms_empty", ("itms-services", "", "", "", "")),
            ("itms_absolute", ("itms-services", "", "/p", "", "")),
            ("uppercase", ("HTTP", "", "path", "", "")),
            ("uppercase_absolute", ("HTTP", "", "/path", "", "")),
            ("literal_authority", ("x", "User:pw@[unclosed", "a/../b", "x=?#", "f?#")),
            ("literal_markers", ("", "", "a?b#c", "?x=", "#y")),
            ("literal_spaces", ("X ", "a b", "p q", "q r", "f z")),
            ("unicode", ("协议", "域", "😀/路径", "甲=乙", "片段")),
            ("nul", ("x", "host", "/a\x00b", "x=\x00", "f")),
            ("percent", ("http", "s", "/%2f/%2F", "a=%20", "%23")),
        ]
        for label, parts in cases:
            emit(label, lambda: split_case(parts))
        emit("list", lambda: split_case(["http", "example.test", "p", "a=1", "f"]))
    elif sys.argv[1] == "parse":
        cases = [
            ("all_empty", ("", "", "", "", "", "")),
            ("params_only", ("", "", "", "p", "", "")),
            ("params_relative", ("", "", "a", "p", "", "")),
            ("params_absolute", ("", "", "/a", "p", "", "")),
            ("params_double", ("", "", "//a", "p", "", "")),
            ("params_empty", ("http", "", "a", "", "", "")),
            ("params_http_relative", ("http", "", "a", "p", "", "")),
            ("params_http_absolute", ("http", "", "/a", "p", "", "")),
            ("params_authority", ("http", "host", "a", "p", "x=1", "f")),
            ("params_semicolon", ("x", "", "/a;b", ";c;d", "", "")),
            ("params_markers", ("", "", "p", "?q#f", "?q#", "#f")),
            ("params_unicode", ("x", "域", "路", "😀;值", "甲=乙", "片")),
            ("params_nul", ("x", "", "/a", "p\x00", "", "")),
            ("params_mms", ("mms", "", "", "p", "", "")),
            ("params_itms", ("itms-services", "", "", "", "", "")),
        ]
        for label, parts in cases:
            emit(label, lambda: parse_case(parts))
        emit("list", lambda: parse_case(["ftp", "host", "path", "p", "q=1", "f"]))
    elif sys.argv[1] == "shape":
        for n in range(9):
            parts = ["x"] * n
            emit("split_count:" + str(n), lambda: split_case(parts))
            emit("parse_count:" + str(n), lambda: parse_case(parts))
        emit("split_keyword", lambda: u.urlunsplit(components=["x", "", "p", "", ""]))
        emit("parse_keyword", lambda: u.urlunparse(components=["x", "", "p", "s", "", ""]))
        emit("split_result", lambda: split_case(u.urlsplit("https://host/a?x=1#f")))
        emit("parse_result", lambda: parse_case(u.urlparse("https://host/a;p?x=1#f")))
        emit("split_result_wrong", lambda: split_case(u.urlparse("https://host/a;p?x=1#f")))
        emit("parse_result_wrong", lambda: parse_case(u.urlsplit("https://host/a?x=1#f")))
    elif sys.argv[1] == "identity":
        path = "prefix" + str(12345)
        a = ["", "", path, "", ""]
        b = ["", "", path, "", "", ""]
        emit("split_identity", lambda: split_case(a) is path)
        emit("parse_identity", lambda: parse_case(b) is path)
        emit("split_tuple_identity", lambda: split_case(("", "", path, "", "")) is path)
        emit("parse_tuple_identity", lambda: parse_case(("", "", path, "", "", "")) is path)
        emit("split_changes_identity", lambda: split_case(("", "", path, "q", "")) is path)
        emit("parse_changes_identity", lambda: parse_case(("", "", path, "p", "", "")) is path)
        emit("split_repeat", lambda: (split_case(a), split_case(a), a))
        emit("parse_repeat", lambda: (parse_case(b), parse_case(b), b))
        print("source_list", repr((a,b)))
    elif sys.argv[1] == "controls":
        emit("split", lambda: u.urlsplit("https://User:pw@host:443/a?x=1#f"))
        emit("parse", lambda: u.urlparse("https://host/a;p?x=1#f"))
        emit("geturl_split", lambda: u.urlsplit("https://host/a?x=1#f").geturl())
        emit("geturl_parse", lambda: u.urlparse("https://host/a;p?x=1#f").geturl())
        emit("relative_join", lambda: u.urljoin("https://host/a/b", "../c?x=1#f"))
        emit("fragment_join", lambda: u.urljoin("https://host/a?x=1", "#f"))
        emit("qsl", lambda: u.parse_qsl("a=1&b=2&a=3"))
        emit("qsl_roundtrip", lambda: u.urlencode(u.parse_qsl("a=1&b=2&a=3")))
        emit("qs", lambda: u.parse_qs("a=1&b=2&a=3"))
        emit("splittype", lambda: u._splittype("HTTP://host/a"))
group()
