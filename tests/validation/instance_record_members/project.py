"""仅在已验字段投影上加载成员协议；先核对每个前像，再写入独立归档。"""
from hashlib import sha256
import os
from pathlib import Path

ROOT = Path.cwd().resolve()
HERE = Path(__file__).resolve().parent
assert __debug__ and not (ROOT / '.git').exists() and ROOT != HERE.parents[2]
assert ROOT == Path(os.environ['RECORD_TRIAL']).resolve()
assert ROOT.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
rows = [s.split() for s in (HERE / 'sources.txt').read_text().splitlines()]
files = {}
for key, pre, post in rows:
    assert key.startswith(("crates/", "runtime/")) and key.endswith((".cs", ".rs"))
    path = ROOT / key
    assert path.resolve() == path and path.is_relative_to(ROOT) and key not in files
    if pre == '-':
        assert not path.exists() and not path.is_symlink()
        files[key] = (HERE / path.name).read_text()
    else:
        assert sha256(path.read_bytes()).hexdigest() == pre, key
        files[key] = path.read_text()


def change(key, old, new):
    assert files[key].count(old) == 1, key
    files[key] = files[key].replace(old, new)


change('crates/ryupy-codegen-cil/src/class_refs.rs', r'''    pub foreign_prepare: MethodRefIndex,
    pub lexical_prepare: MethodRefIndex,
    pub lexical_named_tuple: MethodRefIndex,
    pub lexical_finish: MethodRefIndex,
    pub definition_abort: MethodRefIndex,
    pub lexical_contains: MethodRefIndex,
''', r'''    pub foreign_prepare: MethodRefIndex,
    pub lexical_prepare: MethodRefIndex,
    pub lexical_named_tuple: MethodRefIndex,
    pub record_member: MethodRefIndex,
    pub lexical_finish: MethodRefIndex,
    pub definition_abort: MethodRefIndex,
    pub lexical_contains: MethodRefIndex,
''')
change('crates/ryupy-codegen-cil/src/class_refs.rs', r'''            lexical_named_tuple: res.push_method_reference(
                method_ref! { static object @factory::PrepareNamedTuple(string, string, object, object) },
            ),
            lexical_finish: res
                .push_method_reference(method_ref! { static object @factory::Finish(object) }),
            definition_abort: res
''', r'''            lexical_named_tuple: res.push_method_reference(
                method_ref! { static object @factory::PrepareNamedTuple(string, string, object, object) },
            ),
            record_member: res.push_method_reference(
                method_ref! { static void @factory::RecordMember(object, string, object, object, long, long) },
            ),
            lexical_finish: res
                .push_method_reference(method_ref! { static object @factory::Finish(object) }),
            definition_abort: res
''')
change('crates/ryupy-codegen-cil/src/source_provenance_tests.rs', r'''            storage: GlobalStorage::CodeSource {
                entry: entry_id,
                functions: vec![fixed_id],
                legacy_entry: Some(LegacySourceEntry {
                    initial_name: prefix.into(),
                    name_global: name,
''', r'''            storage: GlobalStorage::CodeSource {
                entry: entry_id,
                functions: vec![fixed_id],
                record_members: vec![],
                legacy_entry: Some(LegacySourceEntry {
                    initial_name: prefix.into(),
                    name_global: name,
''')
change('crates/ryupy-codegen-cil/src/stackify_runtime.rs', r'''        RuntimeFn::LexicalNamedTuplePrepare | RuntimeFn::InstanceRecordPrepare => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_named_tuple))
        }
        RuntimeFn::LexicalClassFinish => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_finish))
        }
''', r'''        RuntimeFn::LexicalNamedTuplePrepare | RuntimeFn::InstanceRecordPrepare => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_named_tuple))
        }
        RuntimeFn::InstanceRecordMember => ins.push(Instruction::call(ctx.runtime_refs.classes.record_member)),
        RuntimeFn::LexicalClassFinish => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_finish))
        }
''')
change('crates/ryupy-driver/src/instance_record_tests.rs', r'''    p.external_provider = None;
    validate_linked_exports(&p).unwrap();
}
''', r'''    p.external_provider = None;
    validate_linked_exports(&p).unwrap();
}

// 直接生成两种不同的成员；把真实同源兄弟函数交换、伪造装饰器或换掉私壳都必须失败。
#[test]
fn instance_record_member_identity_cannot_be_substituted() {
    let tree = crate::test_temp::Root::new("record_member");
    let pkg = tree.join("labels");
    std::fs::create_dir(&pkg).unwrap();
    let entry = tree.join("main.py");
    std::fs::write(&entry,"import labels\nprint(labels.Label)\n").unwrap();
    std::fs::write(pkg.join("__init__.py"),
        "from typing import NamedTuple as Factory\nclass Label(Factory):\n value: str\n @property\n def text(row):\n  return row.value\n def show(row):\n  return row.text\n").unwrap();
    let mut session = Session {
        instance_modules: vec!["labels".into()], experimental_package_globals: true,
        ..Default::default()
    };
    let (mut p,_,_) = compile_linked(&mut session,&entry,&[],false,None)
        .unwrap_or_else(|e| panic!("{e:#}: {}",session.render_diagnostics(false)));
    validate_linked_exports(&p).unwrap();
    let init=p.modules.iter().find(|(_,m)|m.name=="labels").unwrap().1.init;
    let (block, first)=p.functions[init].body.blocks.iter().find_map(|(id,b)|b.stmts.iter().position(|s|operation(s)==Some(RuntimeFn::InstanceRecordMember)).map(|i|(id,i))).unwrap();
    let orig=p.functions[init].body.blocks[block].stmts.clone();
    let second=orig.iter().rposition(|s|operation(s)==Some(RuntimeFn::InstanceRecordMember)).unwrap();
    let Statement::Assign{value:Rvalue::MakeFunction{func:other,..},..}=&orig[second-2] else {panic!()};
    assert!(first<second);
    for mode in 0..10 {
        let mut trial=orig.clone();
        let Statement::Eval(Rvalue::Call{args,..})=&mut trial[first] else {panic!()};
        match mode {
            0=>args[1]=Operand::Const(Constant::Str("show".into())),
            1=>args[0]=args[2].clone(),
            2=>args[2]=args[3].clone(),
            3=>args[3]=Operand::Const(Constant::Null),
            4=>args[4]=Operand::Const(Constant::I64(0)),
            5=>args[5]=Operand::Const(Constant::I64(77)),
            6=>{let Statement::Assign{value:Rvalue::MakeFunction{func,..},..}=&mut trial[first-2] else {panic!()}; *func=*other;},
            7=>{trial.remove(first);},
            8=>{let Statement::Assign{value:Rvalue::Call{args,..},..}=&mut trial[first-5] else {panic!()}; args[1]=Operand::Const(Constant::Str("int".into()));},
            _=>{let finish=trial.iter().position(|s|operation(s)==Some(RuntimeFn::LexicalClassFinish)).unwrap(); trial.remove(finish);},
        }
        p.functions[init].body.blocks[block].stmts=trial;
        assert!(validate_linked_exports(&p).is_err(),"substitution {mode}");
    }
    p.functions[init].body.blocks[block].stmts=orig;
    validate_linked_exports(&p).unwrap();
}
''')
change('crates/ryupy-driver/src/ordinary_dynamic_tests.rs', r'''            entry,
            functions,
            legacy_entry,
        } = &global.storage
        else {
            unreachable!()
''', r'''            entry,
            functions,
            legacy_entry,
            ..
        } = &global.storage
        else {
            unreachable!()
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''}

// 只在显式原生包入口认证本次相邻的两条 AST。导入的拼写不是基身份，
// 真实模块、类 frame 和单根仍由独立的冷入口核验。没有 RHS/方法或任何嵌套语句。
fn record_fields(previous: Option<&ast::Stmt>, current: &ast::Stmt) -> bool {
    let (Some(ast::Stmt::ImportFrom(import)), ast::Stmt::ClassDef(class)) = (previous, current)
    else {
''', r'''}

// 只在显式原生包入口认证本次相邻的两条 AST。导入的拼写不是基身份，
// 真实模块、类 frame 和单根仍由独立的冷入口核验。只接受连续注解，再接封闭的同步单参方法。
fn record_fields(previous: Option<&ast::Stmt>, current: &ast::Stmt) -> bool {
    let (Some(ast::Stmt::ImportFrom(import)), ast::Stmt::ClassDef(class)) = (previous, current)
    else {
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''        && class.type_params.is_none()
        && class.decorator_list.is_empty()
        && args.keywords.is_empty()
        && !class.body.is_empty()
        && class.body.iter().all(|stmt| {
            matches!(stmt, ast::Stmt::AnnAssign(field)
                if field.simple && field.value.is_none()
                    && matches!(field.target.as_ref(), ast::Expr::Name(n) if !n.id.as_str().starts_with("__"))
                    && matches!(field.annotation.as_ref(), ast::Expr::Name(n) if !n.id.as_str().starts_with("__")))
        })
}

enum Requirement {
    OrdinaryNameHandler,
''', r'''        && class.type_params.is_none()
        && class.decorator_list.is_empty()
        && args.keywords.is_empty()
        && record_items(&class.body)
}

#[path = "record_items.rs"]
mod members;
use members::record_items;

enum Requirement {
    OrdinaryNameHandler,
''')
change('crates/ryupy-hir/src/instance_globals.rs', r'''            ast::Stmt::ClassDef(class) if class.type_params.is_some() => {
                self.reject(class.range, "PEP695 泛型类的注解作用域");
            }
            ast::Stmt::AnnAssign(_) if self.provider_namespace || self.record_fields => {}
            ast::Stmt::AnnAssign(a) if self.local_annotation(a) => {}
            ast::Stmt::AnnAssign(_)
                if self.entry_namespace
''', r'''            ast::Stmt::ClassDef(class) if class.type_params.is_some() => {
                self.reject(class.range, "PEP695 泛型类的注解作用域");
            }
            ast::Stmt::AnnAssign(_) if self.provider_namespace || (self.record_fields && matches!(self.scope, crate::module_deletions::DeleteScope::Class)) => {}
            ast::Stmt::AnnAssign(a) if self.local_annotation(a) => {}
            ast::Stmt::AnnAssign(_)
                if self.entry_namespace
''')
change('crates/ryupy-mir/src/build_instance_record.rs', r'''//! 显式包初始化器的纯字段记录。类体仍使用既有 class items 和 lexical namespace，
//! 私壳在准备时已经建立空注解字典，不再替换；成功终结后仅发布一次。
use crate::build::FunctionBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};
''', r'''//! 显式包初始化器的字段和冷成员记录。类体仍使用既有 class items 和 lexical namespace，
//! 私壳在准备时已经建立空注解字典，不再替换；成功终结后仅发布一次。
use crate::build::FunctionBuilder;
use crate::mir::{Callee, Constant, MirType, Operand, RuntimeFn, Rvalue, Statement};
''')
change('crates/ryupy-mir/src/build_instance_record.rs', r'''                && cls.decorators.is_empty()
                && cls.ordinary_mi_bases.is_none()
                && !cls.body.is_empty()
                && cls.body.iter().all(|item| matches!(item.kind, ClassItemKind::Annotation { .. })),
        ) else {
            self.diagnostics.push(
                ryupy_base::Diagnostic::error(
''', r'''                && cls.decorators.is_empty()
                && cls.ordinary_mi_bases.is_none()
                && !cls.body.is_empty()
                && cls.body.iter().all(|item| match &item.kind {
                    ClassItemKind::Annotation { .. } => true,
                    ClassItemKind::Method { binding: None, func, decorators } => {
                        let f = &self.hir.functions[*func];
                        f.definition.is_some() && f.params.len() == 1 && f.docstring.is_none()
                            && matches!(decorators.as_slice(), [] | [ryupy_hir::Decorator::Expr(_)])
                    }
                    _ => false,
                }),
        ) else {
            self.diagnostics.push(
                ryupy_base::Diagnostic::error(
''')
change('crates/ryupy-mir/src/build_instance_record.rs', r'''        let outer = self.module_state.replace(context);
        let previous = self.class_namespace.replace(frame.clone());
        let kind = std::mem::replace(&mut self.lexical_namespace, true);
        self.build_class_items(&items, frame.clone(), false);
        self.lexical_namespace = kind;
        self.class_namespace = previous;
        self.module_state = outer;
''', r'''        let outer = self.module_state.replace(context);
        let previous = self.class_namespace.replace(frame.clone());
        let kind = std::mem::replace(&mut self.lexical_namespace, true);
        for item in &items {
            let ClassItemKind::Method { func, decorators, .. } = &item.kind else {
                self.build_class_items(std::slice::from_ref(item), frame.clone(), false);
                continue;
            };
            let f = &self.hir.functions[*func];
            let key = f.name.to_string();
            let line = i64::from(f.definition.as_ref().expect("已核对定义").firstlineno);
            let getter = !decorators.is_empty();
            // 本次类体无 property 赋值，纯注解不写类槽。只查捕获的真实 globals/builtins 一次。
            let frozen = if getter {
                self.expr_builder().runtime_call(RuntimeFn::InstanceLoadName, vec![
                    Operand::Local(context), Operand::Const(Constant::Str("property".into())),
                ], MirType::Dynamic)
            } else { Operand::Const(Constant::Null) };
            let raw = self.create_function(*func);
            self.push_stmt(Statement::Eval(Rvalue::Call {
                callee: Callee::Runtime(RuntimeFn::InstanceRecordMember),
                args: vec![frame.clone(), Operand::Const(Constant::Str(key)), raw, frozen,
                    Operand::Const(Constant::I64(i64::from(getter))), Operand::Const(Constant::I64(line))],
            }));
        }
        self.lexical_namespace = kind;
        self.class_namespace = previous;
        self.module_state = outer;
''')
change('crates/ryupy-mir/src/generator_product_link.rs', r'''        if let GlobalStorage::CodeSource {
            entry,
            functions,
            legacy_entry,
        } = &mut expected.storage
        {
            *entry = mapped(&map.functions, *entry)?;
            for function in functions {
                *function = mapped(&map.functions, *function)?;
            }
''', r'''        if let GlobalStorage::CodeSource {
            entry,
            functions,
            record_members,
            legacy_entry,
        } = &mut expected.storage
        {
            *entry = mapped(&map.functions, *entry)?;
            for member in record_members { member.0 = mapped(&map.functions, member.0)?; }
            for function in functions {
                *function = mapped(&map.functions, *function)?;
            }
''')
change('crates/ryupy-mir/src/instance_module_tests.rs', r'''                entry,
                functions,
                legacy_entry,
            } => {
                sources += 1;
                assert_eq!(*entry, program.entry);
''', r'''                entry,
                functions,
                legacy_entry,
                ..
            } => {
                sources += 1;
                assert_eq!(*entry, program.entry);
''')
change('crates/ryupy-mir/src/lexical_class_abi.rs', r'''        RuntimeFn::PrepareOwnedType => (&[Str, Dynamic, Dynamic, MirType::I64], Dynamic),
        #[cfg(feature = "native-type-factory")]
        RuntimeFn::CaptureOwnedTypeCall => (&[Dynamic, MirType::I64], Dynamic),
        RuntimeFn::LexicalClassFinish => (&[Dynamic], Dynamic),
        RuntimeFn::ClassDefinitionAbort => (&[Dynamic], Unit),
        RuntimeFn::LexicalNamespaceContains => (&[Dynamic, Str], Bool),
''', r'''        RuntimeFn::PrepareOwnedType => (&[Str, Dynamic, Dynamic, MirType::I64], Dynamic),
        #[cfg(feature = "native-type-factory")]
        RuntimeFn::CaptureOwnedTypeCall => (&[Dynamic, MirType::I64], Dynamic),
        RuntimeFn::InstanceRecordMember => (&[Dynamic, Str, Dynamic, Dynamic, MirType::I64, MirType::I64], Unit),
        RuntimeFn::LexicalClassFinish => (&[Dynamic], Dynamic),
        RuntimeFn::ClassDefinitionAbort => (&[Dynamic], Unit),
        RuntimeFn::LexicalNamespaceContains => (&[Dynamic, Str], Bool),
''')
change('crates/ryupy-mir/src/link.rs', r'''            if let crate::GlobalStorage::CodeSource {
                entry,
                functions: members,
                legacy_entry,
            } = &decl.storage
            {
                globals[global_map[&old]].storage = crate::GlobalStorage::CodeSource {
                    entry: fn_map[entry],
                    functions: members.iter().map(|id| fn_map[id]).collect(),
                    legacy_entry: legacy_entry.as_ref().map(|value| crate::LegacySourceEntry {
                        initial_name: value.initial_name.clone(),
                        name_global: global_map[&value.name_global],
''', r'''            if let crate::GlobalStorage::CodeSource {
                entry,
                functions: members,
                record_members,
                legacy_entry,
            } = &decl.storage
            {
                globals[global_map[&old]].storage = crate::GlobalStorage::CodeSource {
                    entry: fn_map[entry],
                    functions: members.iter().map(|id| fn_map[id]).collect(),
                    record_members: record_members.iter().map(|(f, cl, k, d, l)| (fn_map[f], cl.clone(), k.clone(), *d, *l)).collect(),
                    legacy_entry: legacy_entry.as_ref().map(|value| crate::LegacySourceEntry {
                        initial_name: value.initial_name.clone(),
                        name_global: global_map[&value.name_global],
''')
change('crates/ryupy-mir/src/module_execution.rs', r'''    CodeSource {
        entry: crate::FnId,
        functions: Vec<crate::FnId>,
        legacy_entry: Option<LegacySourceEntry>,
    },
}
''', r'''    CodeSource {
        entry: crate::FnId,
        functions: Vec<crate::FnId>,
        /// 由 HIR 提供真实成员、定义顺序及装饰器角色，跨链接按函数映射搬运。
        record_members: Vec<(crate::FnId, String, String, bool, u32)>,
        legacy_entry: Option<LegacySourceEntry>,
    },
}
''')
change('crates/ryupy-mir/src/runtime_fn.rs', r'''    InstanceDirectGlobals,
    /// 复用词法单根签名；第三项必须是类定义点的实例捕获，不是公开模块元数据。
    InstanceRecordPrepare,
}
''', r'''    InstanceDirectGlobals,
    /// 复用词法单根签名；第三项必须是类定义点的实例捕获，不是公开模块元数据。
    InstanceRecordPrepare,
    InstanceRecordMember,
}
''')
change('crates/ryupy-mir/src/source_provenance.rs', r'''
#[path = "source_provenance_entry.rs"]
mod entry;
use entry::{entry_name, name_export};
#[cfg(feature = "native-type-factory")]
#[path = "owned_type_proof.rs"]
''', r'''
#[path = "source_provenance_entry.rs"]
mod entry;
#[path = "record_members.rs"]
mod records;
use entry::{entry_name, name_export};
#[cfg(feature = "native-type-factory")]
#[path = "owned_type_proof.rs"]
''')
change('crates/ryupy-mir/src/source_provenance.rs', r'''        ty: MirType::Dynamic,
        storage: GlobalStorage::CodeSource {
            entry: functions[&hir.main],
            functions: definitions
                .iter()
                .filter_map(|(id, f)| {
''', r'''        ty: MirType::Dynamic,
        storage: GlobalStorage::CodeSource {
            entry: functions[&hir.main],
            record_members: records::issue(hir, functions),
            functions: definitions
                .iter()
                .filter_map(|(id, f)| {
''')
change('crates/ryupy-mir/src/source_provenance.rs', r'''        let GlobalStorage::CodeSource {
            entry,
            functions: members,
            legacy_entry,
        } = &global.storage
        else {
            continue;
        };
        private.insert(global_id);
        if global.ty != MirType::Dynamic {
            errors.push("代码来源槽必须Dynamic".into());
''', r'''        let GlobalStorage::CodeSource {
            entry,
            functions: members,
            record_members,
            legacy_entry,
        } = &global.storage
        else {
            continue;
        };
        records::validate(functions, *entry, members, record_members, errors);
        private.insert(global_id);
        if global.ty != MirType::Dynamic {
            errors.push("代码来源槽必须Dynamic".into());
''')
change('crates/ryupy-mir/src/validate_exports.rs', r'''                };
                // 在已有遍历内复核同一初始化器及实际导入槽；本地同名模块不签发原生类型资格。
                if let Rvalue::Call { callee: Callee::Runtime(op), .. } = v {
                    if *op == RuntimeFn::InstanceRecordPrepare {
                        let mut owners = program.modules.iter().filter(|(_, m)| m.init == id);
                        if !crate::validate_instance_module::valid_record_site(f, &b.stmts[..index], s)
''', r'''                };
                // 在已有遍历内复核同一初始化器及实际导入槽；本地同名模块不签发原生类型资格。
                if let Rvalue::Call { callee: Callee::Runtime(op), .. } = v {
                    if *op == RuntimeFn::InstanceRecordMember && (!f.instance_capabilities.package_globals
                        || !program.modules.iter().any(|(_, m)| m.init==id && m.is_package)
                        || !matches!(s,Statement::Eval(_))) {
                        errors.push("非包入口含未获授权的记录成员".into());
                    }
                    if *op == RuntimeFn::InstanceRecordPrepare {
                        let mut owners = program.modules.iter().filter(|(_, m)| m.init == id);
                        if !crate::validate_instance_module::valid_record_site(f, &b.stmts[..index], s)
''')
change('crates/ryupy-mir/src/validate_instance_module.rs', r'''                if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt {
                    validate_frame_write(function, value, block_id, statement_index, errors);
                    crate::provider_import::validate(function, value, errors);
                    if let Rvalue::Call { callee: Callee::Runtime(op), .. } = value
                        && ((*op == RuntimeFn::InstanceRecordPrepare
                            && (id != program.entry || !valid_record_site(function, &block.stmts[..statement_index], stmt)))
''', r'''                if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt {
                    validate_frame_write(function, value, block_id, statement_index, errors);
                    crate::provider_import::validate(function, value, errors);
                    if matches!(value, Rvalue::Call { callee:Callee::Runtime(RuntimeFn::InstanceRecordMember),.. })
                        && (id!=program.entry || !caps.package_globals || !matches!(stmt,Statement::Eval(_))) {
                        errors.push("记录成员只能写入实例包模块入口".into());
                    }
                    if let Rvalue::Call { callee: Callee::Runtime(op), .. } = value
                        && ((*op == RuntimeFn::InstanceRecordPrepare
                            && (id != program.entry || !valid_record_site(function, &block.stmts[..statement_index], stmt)))
''')
import runpy
runpy.run_path(str(HERE / 'runtime_members.py'))['install'](change)

import json
assert json.loads((HERE/'contract.json').read_text())['builtin_identity'] in files['runtime/RyuPy.Runtime/PyInstanceRecord.cs']
assert len(files)==27
for key, _, post in rows:
    assert sha256(files[key].encode()).hexdigest() == post, key
for key, _, post in rows:
    (ROOT / key).write_text(files[key])
    assert sha256((ROOT / key).read_bytes()).hexdigest() == post
    print(post, key)
