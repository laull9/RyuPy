"""原版 pyparsing 3.1.2 真字节码 import-star 边界：只读观察，不拦截导入。"""
import ast, dis, io, json, re, sys, tarfile
from pathlib import Path
from hashlib import sha256
from contextlib import redirect_stdout,redirect_stderr

def need(test, why):
    if not test:raise ValueError(why)

def main(dist, entry):
    need(sys.version_info[:3] in [(3,9,25),(3,12,13)] and sys.implementation.name=='cpython','pinned CP only')
    need(sha256(dist.read_bytes()).hexdigest()=='a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad','archive')
    need(sha256(entry.read_bytes()).hexdigest()=='a8a097e28016d41efe5aca02b8a62615dee5da648b3f7a06119363c9ea121584','entry')
    package = dist.parent.parent/'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing'
    originals={}
    with tarfile.open(dist,'r:gz') as z:
        for item in z.getmembers():
            if item.isfile() and item.name.startswith('pyparsing-3.1.2/pyparsing/') and item.name.endswith('.py'):
                target=package/item.name.split('/',2)[2]
                need(target not in originals and target.resolve()==target,'source identity')
                originals[target]=z.extractfile(item).read()
    need(set(originals)==set(package.rglob('*.py')) and all(k.read_bytes()==v for k,v in originals.items()),'changed source')
    need(sys.gettrace() is None and 'pyparsing' not in sys.modules,'fresh')
    sys.path.insert(0,str(package.parent))
    source={}
    for k,data in originals.items():
        for s in ast.parse(data,filename=str(k)).body:
            if isinstance(s,ast.ImportFrom) and any(a.name=='*' for a in s.names):
                need(s.level==1 and s.module and len(s.names)==1,'non-sibling star')
                source[(str(k),s.lineno)]='pyparsing.'+s.module
    pending={}
    labels={}
    rows=[]
    conflicts={}
    def hook(frame,event,arg):
        code=frame.f_code
        if event=='call':
            if code.co_name!='<module>' or Path(code.co_filename) not in originals:return None
            stars={i.offset for i in dis.get_instructions(code) if i.opname=='IMPORT_STAR' or (i.opname=='CALL_INTRINSIC_1' and i.argrepr=='INTRINSIC_IMPORT_STAR')}
            if not stars:return None
            labels[code]=stars
            frame.f_trace_opcodes=True
            frame.f_trace_lines=False
            return hook
        if event not in ('opcode','return','exception'):return hook
        d=frame.f_globals
        owner=sys.modules[d['__name__']]
        need(vars(owner) is d and owner.__spec__.origin==code.co_filename and owner.__file__==code.co_filename,
             'caller dictionary not owned by running source')
        if frame in pending:
            row,planned,values=pending.pop(frame)
            need(event=='opcode' and tuple(d)==tuple(planned),('insertion order',row))
            need(all(d[k] is v for k,v in values.items()),('identity',row))
            rows.append(row)
        if event=='opcode' and frame.f_lasti in labels[code]:
            key=(code.co_filename,frame.f_lineno)
            name=source[key]
            module=sys.modules[name]
            origin=vars(module)
            resolved=package/(name.partition('.')[2]+'.py')
            need(origin.get('__name__')==name and '__getattr__' not in origin and resolved in originals
                 and Path(origin['__file__'])==resolved and module.__spec__.origin==str(resolved)
                 and module.__spec__.name==name and module.__spec__.loader.get_filename(name)==str(resolved),
                 'wrong cache/source object')
            keys=tuple(origin['__all__']) if '__all__' in origin else tuple(k for k in origin if not k.startswith('_'))
            need(all(k in origin for k in keys),'unaccounted attribute read')
            values={k:origin[k] for k in keys}
            existing=[k for k in keys if k in d]
            changed=[k for k in existing if d[k] is not values[k]]
            if Path(key[0]).name=='__init__.py' and key[1]==134:
                abc=sys.modules['collections.abc']
                typing=sys.modules['typing']
                util=sys.modules['pyparsing.util']
                result=sys.modules['pyparsing.results']
                need(changed==['Sequence','Iterable','str_type','Dict'],'wrong overwrite set')
                need(d['Sequence'] is result.Sequence is abc.Sequence and values['Sequence'] is typing.Sequence,'Sequence')
                need(d['Iterable'] is util.Iterable is typing.Iterable and values['Iterable'] is abc.Iterable,'Iterable')
                need(d['str_type'] is result.str_type and d['str_type']==values['str_type']==(str,bytes),'str_type')
                need(d['Dict'] is result.Dict is typing.Dict and values['Dict'].__module__=='pyparsing.core','Dict')
                for k in changed:
                    conflicts[k]=(d[k],values[k],tuple(d).index(k))
            planned=dict.fromkeys(d)
            planned.update(values)
            row={'file':Path(key[0]).name,'line':key[1],'from':name,'all':'__all__' in origin,'count':len(keys),'existing':existing,'changed':changed,'re':'same-stdlib' if 're' in existing and d['re'] is values['re'] is re else 'not-rebound','ordered_keys_sha256':sha256(json.dumps(keys).encode()).hexdigest()}
            pending[frame]=row,planned,values
        return hook
    out=io.StringIO()
    err=io.StringIO()
    with redirect_stdout(out),redirect_stderr(err):
        sys._getframe().f_trace_opcodes=True
        sys.settrace(hook)
        try:
            exec(compile(entry.read_bytes(),str(entry),'exec'),{'__name__':'__main__','__file__':str(entry)})
        finally:
            sys.settrace(None)
    need(out.getvalue()=="['alpha', 'beta']\n{'value': '42'}\n" and not err.getvalue(),'entry output')
    need(len(rows)==len(source)==10 and not pending,('incomplete trace',rows))
    need(all(k.read_bytes()==raw for k,raw in originals.items()),'changed after use')
    need(sys.modules['pyparsing.core'].re is re is sys.modules['pyparsing.exceptions'].re,'re identity')
    need(sys.modules['pyparsing.core'].OnlyOnce is sys.modules['pyparsing.actions'].OnlyOnce,'action identity')
    final=vars(sys.modules['pyparsing'])
    need(len(conflicts)==4 and all(old is not new and final[k] is new and tuple(final).index(k)==pos
                                  for k,(old,new,pos) in conflicts.items()),'identity or ordering changed after helpers')
    need('pyparsing.diagram' not in sys.modules,'unexpected optional import')
    handlers={}
    for file in ('core.py','helpers.py'):
        tree=ast.parse(originals[package/file])
        handlers[file]=sorted(n.lineno for n in ast.walk(tree) if isinstance(n,ast.ExceptHandler)
                              and isinstance(n.type,ast.Attribute) and isinstance(n.type.value,ast.Name)
                              and n.type.value.id=='re' and n.type.attr=='error')
    need(handlers=={'core.py':[2880,3052,3286],'helpers.py':[266]},'dynamic catch sites')
    print(json.dumps({'python':sys.version.split()[0],'entry':out.getvalue(),'trace':rows,
                      'conflicts':{k:v[2] for k,v in conflicts.items()},'not_loaded':'pyparsing.diagram',
                      'dynamic_catches':handlers},ensure_ascii=False))
if __name__=='__main__':main(*map(lambda p:Path(p).resolve(strict=True),sys.argv[1:]))
