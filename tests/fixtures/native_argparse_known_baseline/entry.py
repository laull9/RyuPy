import argparse
import sys

events=[]
def convert(value):
    events.append(value)
    return int(value)

def parser(pos=False,abbrev=True,required=False):
    p=argparse.ArgumentParser(prog="fixture",usage="fixture [options]",add_help=False,allow_abbrev=abbrev)
    p.add_argument("-n","--count",type=convert,default="3",required=required)
    p.add_argument("-v","--verbose",action="store_true")
    p.add_argument("--quiet",action="store_false",dest="enabled")
    p.add_argument("--mode",choices=["fast","slow"],default="slow")
    if pos:
        p.add_argument("name")
    return p

def show_ns(ns,supplied):
    return (type(ns).__name__,ns.count,ns.verbose,ns.enabled,ns.mode,getattr(ns,"name",None),getattr(ns,"seed",None),ns is supplied)

def emit(label, fn, supplied=None, known=True):
    events.clear()
    try:
        result=fn()
        if known:
            n, extras=result
            print(label,"ok",type(result).__name__,repr(show_ns(n,supplied)),type(extras).__name__,repr(extras))
        else:
            print(label,"ok",repr(show_ns(result,supplied)))
    except SystemExit as exc:
        print(label,"exit",type(exc).__name__,repr(exc.code))
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc))
    print(label+":events",repr(events))

def ordinary():
    p=parser()
    emit("empty",lambda: p.parse_known_args([]))
    emit("known",lambda: p.parse_known_args(["--count=7","-v","--quiet","--mode","fast"]))
    emit("unknown",lambda: p.parse_known_args(["--downstream","value","extra"]))
    emit("interleave",lambda: p.parse_known_args(["first","-n","8","--other=1","tail","-v","last"]))
    emit("duplicates",lambda: p.parse_known_args(["-n","4","--extra","--count","5","--count=6","--extra","a"]))
    emit("abbrev",lambda: p.parse_known_args(["--cou=-2","--verb","--unknown"]))
    p2=parser(abbrev=False)
    emit("noabbrev",lambda: p2.parse_known_args(["--cou=2","--verb","--unknown"]))
    emit("negative_extra",lambda: p.parse_known_args(["-1","--downstream","-2.5"]))
    emit("short_known",lambda: p.parse_known_args(["-n9","--other","x"]))
    emit("tuple",lambda: p.parse_known_args(("--mode","fast","x","--count=1")))
    emit("keyword",lambda: p.parse_known_args(args=["--quiet","tail"]))
    ns=argparse.Namespace(count=21,seed="prior")
    emit("existing_default",lambda: p.parse_known_args(["extra"],ns),ns)
    ns2=argparse.Namespace(count=21,seed="prior")
    emit("existing_override",lambda: p.parse_known_args(args=["--count=22","extra"],namespace=ns2),ns2)
    emit("bound",lambda: getattr(p,"parse_known_args")(["-n","4","extra"]))
    p3=parser(pos=True)
    emit("pos_interleave",lambda: p3.parse_known_args(["--badger","cat","spam","-v"]))
    emit("pos_after_known",lambda: p3.parse_known_args(["-n","9","cat","--other","tail"]))
    emit("pos_negative",lambda: p3.parse_known_args(["-4","other"]))
    emit("explicit_none",lambda: p.parse_known_args(["extra"],None))
    emit("empty_unknown_value",lambda: p.parse_known_args(["--other=","--mode=fast",""]))
    events.clear()
    try:
        given=["--extra","tail"]
        r1=p.parse_known_args(given)
        r2=p.parse_known_args(given)
        a=r1[1]; b=r2[1]
        a.append("changed")
        print("fresh","ok",r1 is not r2,r1[0] is not r2[0],a is not b,repr(a),repr(b),repr(given))
    except Exception as exc:
        print("fresh","error",type(exc).__name__,str(exc))
    print("fresh:events",repr(events))

def errors(known):
    p=parser()
    if known:
        emit("missing_value",lambda: p.parse_known_args(["--count"]))
        emit("bad_value",lambda: p.parse_known_args(["--count","abc"]))
        emit("bad_choice",lambda: p.parse_known_args(["--mode","unknown"]))
        emit("ignored_boolean",lambda: p.parse_known_args(["--verbose=yes"]))
        req=parser(required=True)
        emit("required_option",lambda: req.parse_known_args(["--other"]))
        pos=parser(pos=True)
        emit("required_position",lambda: pos.parse_known_args(["--other"]))
    else:
        emit("missing_value",lambda: p.parse_args(["--count"]),known=False)
        emit("bad_value",lambda: p.parse_args(["--count","abc"]),known=False)
        emit("bad_choice",lambda: p.parse_args(["--mode","unknown"]),known=False)
        emit("ignored_boolean",lambda: p.parse_args(["--verbose=yes"]),known=False)
        req=parser(required=True)
        emit("required_option",lambda: req.parse_args(["--other"]),known=False)
        pos=parser(pos=True)
        emit("required_position",lambda: pos.parse_args(["--other"]),known=False)
        emit("unknown_error",lambda: p.parse_args(["--other","tail"]),known=False)

def controls():
    p=parser()
    emit("empty",lambda: p.parse_args([]),known=False)
    emit("known",lambda: p.parse_args(["--count=7","-v","--quiet","--mode","fast"]),known=False)
    emit("duplicates",lambda: p.parse_args(["-n","4","--count","5","--count=6"]),known=False)
    emit("abbrev",lambda: p.parse_args(["--cou=-2","--verb"]),known=False)
    emit("short_known",lambda: p.parse_args(["-n9"]),known=False)
    emit("tuple",lambda: p.parse_args(("--mode","fast","--count=1")),known=False)
    ns=argparse.Namespace(count=21,seed="prior")
    emit("existing_default",lambda: p.parse_args([],ns),ns,False)
    ns2=argparse.Namespace(count=21,seed="prior")
    emit("existing_override",lambda: p.parse_args(args=["--count=22"],namespace=ns2),ns2,False)
    pos=parser(pos=True)
    emit("pos_after_known",lambda: pos.parse_args(["-n","9","cat"]),known=False)
    emit("pos_negative",lambda: pos.parse_args(["-4"]),known=False)

def held():
    p=parser()
    emit("marker_without_pos",lambda: p.parse_known_args(["--","--tail","x"]))
    emit("unknown_short_cluster",lambda: p.parse_known_args(["-vx"]))
    emit("ambiguous_long",lambda: p.parse_known_args(["--"]))
    pos=parser(pos=True)
    emit("marker_with_pos",lambda: pos.parse_known_args(["--","-name","tail"]))
    # Alternate namespace layouts, nargs, subparsers, custom actions deliberately out of target.

group=sys.argv[1]
if group=="ordinary":
    ordinary()
elif group=="errors":
    errors(True)
elif group=="controls":
    controls()
elif group=="control_errors":
    errors(False)
elif group=="argv":
    p=parser()
    emit("argv",lambda: p.parse_known_args())
elif group=="held":
    held()
elif group=="error_exit":
    parser().parse_known_args(["--count"])
elif group=="control_exit":
    parser().parse_args(["--count"])
