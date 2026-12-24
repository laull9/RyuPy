//! 仅为 MIR 实际调用的 class cell 冷入口发射 ABI 引用。
use dotnetdll::prelude::*;
use ryupy_mir::{Callee, LinkedProgram, RuntimeFn, Rvalue, Statement};

/// 按需构造的独立冷引用；没有相关 MIR 时对应项保持空。
#[derive(Default)]
pub(crate) struct ClassCells {
    pub guard: Option<MethodRefIndex>,
    pub finish: Option<MethodRefIndex>,
    pub descriptor: Option<MethodRefIndex>,
    pub value: Option<MethodRefIndex>,
    pub function: Option<MethodRefIndex>,
    pub publish_function: Option<MethodRefIndex>,
    pub qualified_base: Option<MethodRefIndex>,
    pub publish_setter: Option<MethodRefIndex>,
    pub construct_setter: Option<MethodRefIndex>,
    pub property_setter: Option<MethodRefIndex>,
}

pub(crate) fn for_program(
    res: &mut Resolution<'static>,
    program: &LinkedProgram,
    runtime: AssemblyRefIndex,
) -> ClassCells {
    let mut descriptor = false;
    let mut read_value = false;
    let mut read_function = false;
    let mut qualified = false;
    let mut publish_function = false;
    let mut publish_setter = false;
    let mut construct_setter = false;
    let mut property_setter = false;
    let mut guard = false;
    let mut finish = false;
    for (_, function) in program.functions.iter() {
        for (_, block) in function.body.blocks.iter() {
            for statement in &block.stmts {
                if let Statement::Assign {
                    value:
                        Rvalue::Call {
                            callee: Callee::Runtime(op),
                            ..
                        },
                    ..
                } = statement
                {
                    construct_setter |= *op == RuntimeFn::ConstructLinkedSetterValue;
                    property_setter |= *op == RuntimeFn::CaptureLinkedPropertySetter;
                    descriptor |= *op == RuntimeFn::CaptureLinkedDescriptor;
                    read_function |= *op == RuntimeFn::CaptureLinkedFunctionValue;
                    qualified |= *op == RuntimeFn::CaptureLinkedQualifiedBase;
                    read_value |= *op == RuntimeFn::CaptureLinkedNamespaceValue;
                }
                if let Statement::Eval(Rvalue::Call {
                    callee: Callee::Runtime(op),
                    ..
                }) = statement
                {
                    publish_setter |= *op == RuntimeFn::PublishLinkedSetterHelper;
                    publish_function |= *op == RuntimeFn::PublishLinkedFunction;
                    guard |= *op == RuntimeFn::InstanceClassCellGuard;
                    finish |= *op == RuntimeFn::InstanceFinishSubclassCell;
                }
            }
        }
    }
    let capture = descriptor.then(|| {
        let ops = res.push_type_reference(type_ref! { RyuPy.Runtime.PyOps in #runtime });
        let ops: MethodType = BaseType::class(ops).into();
        res.push_method_reference(
            method_ref! { static object @ops::CaptureLinkedDescriptor(object, string, bool) },
        )
    });
    let read = read_value.then(|| {
        let ops = res.push_type_reference(type_ref! { RyuPy.Runtime.PyOps in #runtime });
        let ops: MethodType = BaseType::class(ops).into();
        res.push_method_reference(
            method_ref! { static object @ops::CaptureLinkedNamespaceValue(object,string) },
        )
    });
    let function = read_function.then(||{
        let t=res.push_type_reference(type_ref! { RyuPy.Runtime.PyOps in #runtime });
        let t:MethodType=BaseType::class(t).into();
        res.push_method_reference(method_ref! { static object @t::CaptureLinkedFunctionValue(object,string,string,string) })
    });
    let qualified_base = qualified.then(|| {
        let t = res.push_type_reference(type_ref! {RyuPy.Runtime.PyModules in #runtime});
        let t: MethodType = BaseType::class(t).into();
        res.push_method_reference(
            method_ref! {static object @t::CaptureLinkedQualifiedBase(object,string,string)},
        )
    });
    let publish_function = publish_function.then(|| {
        let t = res.push_type_reference(type_ref! { RyuPy.Runtime.PyOps in #runtime });
        let t: MethodType = BaseType::class(t).into();
        res.push_method_reference(
            method_ref! { static void @t::PublishLinkedFunction(object,string) },
        )
    });
    let publish_setter = publish_setter.then(|| {
        let t = res.push_type_reference(type_ref! {RyuPy.Runtime.PyOps in #runtime});
        let t: MethodType = BaseType::class(t).into();
        res.push_method_reference(
            method_ref! {static void @t::PublishLinkedSetterHelper(object,string,string)},
        )
    });
    let construct_setter = construct_setter.then(|| {
        let t = res.push_type_reference(type_ref! {RyuPy.Runtime.PyOps in #runtime});
        let t: MethodType = BaseType::class(t).into();
        res.push_method_reference(
            method_ref! {static object @t::ConstructLinkedSetterValue(object,string,string)},
        )
    });
    let property_setter = property_setter.then(|| {
        let t = res.push_type_reference(type_ref! {RyuPy.Runtime.PyOps in #runtime});
        let t: MethodType = BaseType::class(t).into();
        res.push_method_reference(
            method_ref! {static object @t::CaptureLinkedPropertySetter(object,string)},
        )
    });
    if !guard && !finish {
        return ClassCells {
            guard: None,
            finish: None,
            descriptor: capture,
            value: read,
            function,
            publish_function,
            qualified_base,
            publish_setter,
            construct_setter,
            property_setter,
        };
    }
    let owner = res.push_type_reference(type_ref! { RyuPy.Runtime.PyModuleInstances in #runtime });
    let owner: MethodType = BaseType::class(owner).into();
    let check = guard.then(|| {
        res.push_method_reference(method_ref! { static void @owner::ClassCellGuard(object) })
    });
    let complete = finish.then(|| {
        res.push_method_reference(
            method_ref! { static void @owner::FinishSubclassCell(object, object) },
        )
    });
    ClassCells {
        guard: check,
        finish: complete,
        descriptor: capture,
        value: read,
        function,
        publish_function,
        qualified_base,
        publish_setter,
        construct_setter,
        property_setter,
    }
}
