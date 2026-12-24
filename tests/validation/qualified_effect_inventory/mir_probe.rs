
// Test-only actual linked effect/escape inventory. No code in production builds.
#[cfg(test)]
mod qualified_effect_inventory {
    use crate::{Session, compile_linked_locations, test_temp::Root};
    #[test]
    fn actual_linked_qualified_effect_inventory() {
        let cases: &[(&str, &[(&str, &str)])] = &[
            ("ordinary_qualified_try", &[
                ("orchard/__init__.py", r###"print('orchard init')
"###),
                ("orchard/leaf.py", r###"print('leaf init')
try:
 token=['warm']
 raise ValueError('chosen')
except ValueError:
 token=['caught']
 flag=None
else:
 flag=7
"###),
                ("left.py", r###"from orchard.leaf import *
"###),
                ("right.py", r###"from orchard.leaf import *
"###),
                ("entry.py", r###"import orchard,sys
import left
from orchard import leaf
saved=leaf
old=left.token
leaf.token=['fresh']
import right
print(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)
"###),
            ]),
            ("nested_qualified_retry", &[
                ("mesa/__init__.py", r###"print('mesa init')
"###),
                ("mesa/arc/__init__.py", r###"print('arc init')
"###),
                ("mesa/arc/journal.py", r###"attempt=0
"###),
                ("mesa/arc/leaf.py", r###"from . import journal as _journal
_journal.attempt=_journal.attempt+1
print('attempt',_journal.attempt)
base=['base']
try:
 alpha=['prefix']
 if _journal.attempt==1: raise TypeError('retry')
 beta=None
except ValueError:
 alpha=['other']
 beta=7
"###),
                ("first.py", r###"from mesa.arc.leaf import *
"###),
                ("second.py", r###"from mesa.arc.leaf import *
"###),
                ("entry.py", r###"import mesa,sys
from mesa import arc
from mesa.arc import journal
try: import first
except TypeError: print('failed',journal.attempt,'mesa.arc.leaf' in sys.modules,'first' in sys.modules,hasattr(arc,'leaf'))
import first,second
from mesa.arc import leaf
print(journal.attempt,first.base,first.alpha,second.beta,first.alpha is second.alpha,leaf.alpha is second.alpha,arc.leaf is leaf,sys.modules['mesa.arc.leaf'] is leaf)
"###),
            ]),
            ("getter_setter_star", &[
                ("creek/__init__.py", r###"print('creek init')
"###),
                ("creek/leaf.py", r###"import helper as _helper
_helper.redirect()
from . import input as _input
try:
 answer=_input.answer
except ValueError:
 answer=['fallback']
"###),
                ("creek/input.py", r###"answer=['creek']
"###),
                ("delta/__init__.py", r###""###),
                ("delta/input.py", r###"answer=['delta']
"###),
                ("reader.py", r###"from creek.leaf import *
"###),
                ("entry.py", r###"import creek,delta.input,reader
from creek import leaf
print(reader.answer,reader.answer is leaf.answer,leaf.__package__)
"###),
                ("helper.py", r###"import sys,operator,builtins
def redirect():
 edit=operator.attrgetter('set'+'attr')(builtins)
 edit(sys.modules['creek.leaf'],'__pack'+'age__','delta')
"###),
            ]),
            ("getter_dict_star", &[
                ("creek/__init__.py", r###"print('creek init')
"###),
                ("creek/leaf.py", r###"import helper as _helper
_helper.redirect()
from . import input as _input
try:
 answer=_input.answer
except ValueError:
 answer=['fallback']
"###),
                ("creek/input.py", r###"answer=['creek']
"###),
                ("delta/__init__.py", r###""###),
                ("delta/input.py", r###"answer=['delta']
"###),
                ("reader.py", r###"from creek.leaf import *
"###),
                ("entry.py", r###"import creek,delta.input,reader
from creek import leaf
print(reader.answer,reader.answer is leaf.answer,leaf.__package__)
"###),
                ("helper.py", r###"import sys,operator
def redirect():
 metadata=operator.attrgetter('__di'+'ct__')(sys.modules['creek.leaf'])
 metadata['__pack'+'age__']='delta'
"###),
            ]),
            ("warm_setter_star", &[
                ("orchard/__init__.py", r###"print('orchard init')
"###),
                ("orchard/leaf.py", r###"print('leaf init')
try:
 token=['warm']
 raise ValueError('chosen')
except ValueError:
 token=['caught']
 flag=None
else:
 flag=7
"###),
                ("reader.py", r###"from orchard.leaf import *
"###),
                ("entry.py", r###"import operator,builtins
from orchard import leaf
edit=operator.attrgetter('setattr')(builtins)
edit(leaf,'__package__','renamed')
import reader
print(reader.token,leaf.__package__,reader.token is leaf.token)
"###),
            ]),
            ("warm_setter_named", &[
                ("orchard/__init__.py", r###"print('orchard init')
"###),
                ("orchard/leaf.py", r###"print('leaf init')
try:
 token=['warm']
 raise ValueError('chosen')
except ValueError:
 token=['caught']
 flag=None
else:
 flag=7
"###),
                ("reader.py", r###"from orchard.leaf import token,flag
"###),
                ("entry.py", r###"import operator,builtins
from orchard import leaf
edit=operator.attrgetter('setattr')(builtins)
edit(leaf,'__package__','renamed')
import reader
print(reader.token,leaf.__package__,reader.token is leaf.token)
"###),
            ]),
            ("warm_spec_star", &[
                ("orchard/__init__.py", r###"print('orchard init')
"###),
                ("orchard/leaf.py", r###"print('leaf init')
try:
 token=['warm']
 raise ValueError('chosen')
except ValueError:
 token=['caught']
 flag=None
else:
 flag=7
"###),
                ("reader.py", r###"from orchard.leaf import *
"###),
                ("entry.py", r###"import operator
from orchard import leaf
spec=operator.attrgetter('__spec__')(leaf)
spec.name='renamed.leaf'
import reader
print(reader.token,spec.name,reader.token is leaf.token)
"###),
            ]),
            ("warm_spec_named", &[
                ("orchard/__init__.py", r###"print('orchard init')
"###),
                ("orchard/leaf.py", r###"print('leaf init')
try:
 token=['warm']
 raise ValueError('chosen')
except ValueError:
 token=['caught']
 flag=None
else:
 flag=7
"###),
                ("reader.py", r###"from orchard.leaf import token,flag
"###),
                ("entry.py", r###"import operator
from orchard import leaf
spec=operator.attrgetter('__spec__')(leaf)
spec.name='renamed.leaf'
import reader
print(reader.token,spec.name,reader.token is leaf.token)
"###),
            ]),
        ];
        for (name, files) in cases {
            let root = Root::new("qualified-effect-inventory");
            for (path, text) in *files {
                let out = root.join(path);
                std::fs::create_dir_all(out.parent().unwrap()).unwrap();
                std::fs::write(out, text).unwrap();
            }
            let mut sess = Session::default();
            let result = compile_linked_locations(&mut sess, &root.join("entry.py"), &[], true, None, false);
            let (p, _, _) = match result {
                Ok(v) => v,
                Err(e) => {
                    println!("EFFECT_STATIC_REFUSAL {name} {:?} {}",e,sess.render_diagnostics(false));
                    continue;
                }
            };
            let owners: Vec<_> = p.modules.iter().collect();
            assert_eq!(owners.len(), p.source_fn_ranges.len());
            for (i, (id,m)) in owners.iter().enumerate() {
                println!("EFFECT_OWNER {name} {:?} actual={} init={:?} source_range={:?} reg={:?} exports={:?}",id,m.name,m.init,p.source_fn_ranges[i],m.location,m.exports);
            }
            for (id,g) in p.globals.iter() {
                println!("EFFECT_GLOBAL {name} {:?} {:?}",id,g);
            }
            for (ordinal,(fid,f)) in p.functions.iter().enumerate() {
                let owner = p.source_fn_ranges.iter().position(|r|r.contains(&ordinal))
                    .map(|i| owners[i].1.name.as_str()).unwrap_or("<unowned synthetic>");

                println!("EFFECT_FUNCTION {name} owner={owner} {:?} {} {:?} params={:?} ret={:?}",fid,f.codegen_name,f.core,f.params,f.ret);
                for (bid,b) in f.body.blocks.iter() {
                    for stmt in &b.stmts {
                        println!("EFFECT_STMT {name} {owner} {:?} {:?} {:?}",fid,bid,stmt);
                    }
                    println!("EFFECT_TERM {name} {owner} {:?} {:?} {:?}",fid,bid,b.terminator);
                }
            }
        }
    }
}
