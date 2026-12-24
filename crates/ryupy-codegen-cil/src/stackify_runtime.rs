//! RuntimeFn到CLR方法调用的集中映射；实参和PIC编号已由rvalue发射器先压栈。
//! 这里只选择ABI，不解释Python容器、枚举或异常协议。
use crate::stackify::LowerCtx;
use crate::stackify_refs::runtime_method;
use dotnetdll::prelude::*;
use ryupy_mir::RuntimeFn;

pub(crate) fn emit_call(rt_fn: &RuntimeFn, ins: &mut Vec<Instruction>, ctx: &LowerCtx<'_>) {
    let system = &ctx.runtime_refs.system;
    match rt_fn {
        #[cfg(feature = "native-type-factory")]
        RuntimeFn::PrepareOwnedType => ins.push(Instruction::call(
            ctx.runtime_refs.classes.prepare_owned_type,
        )),
        #[cfg(feature = "native-type-factory")]
        RuntimeFn::CaptureOwnedTypeCall => ins.push(Instruction::call(
            ctx.runtime_refs.classes.capture_owned_type_call,
        )),
        RuntimeFn::ForeignClassPrepare => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.foreign_prepare))
        }
        RuntimeFn::LexicalClassPrepare => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_prepare))
        }
        RuntimeFn::LexicalNamedTuplePrepare => ins.push(Instruction::call(
            ctx.runtime_refs.classes.lexical_named_tuple,
        )),
        RuntimeFn::LexicalClassFinish => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_finish))
        }
        RuntimeFn::ClassDefinitionAbort => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.definition_abort))
        }
        RuntimeFn::LexicalNamespaceContains => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_contains))
        }
        RuntimeFn::LexicalNamespaceGet => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_get))
        }
        RuntimeFn::LexicalNamespaceSet => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.lexical_set))
        }
        RuntimeFn::CheckModuleDelete
        | RuntimeFn::CheckModuleDeleteValue
        | RuntimeFn::LoadDeletedModuleName
        | RuntimeFn::InstanceDeleteName => ins.push(Instruction::call(
            crate::module_deletion_refs::required(ctx.runtime_refs, *rt_fn),
        )),
        RuntimeFn::InstanceClassCellGuard => ins.push(Instruction::call(
            ctx.runtime_refs
                .class_cells
                .guard
                .expect("已收集class cell守卫ABI"),
        )),
        RuntimeFn::InstanceFinishSubclassCell => ins.push(Instruction::call(
            ctx.runtime_refs
                .class_cells
                .finish
                .expect("已收集子类 cell 终结 ABI"),
        )),
        RuntimeFn::InstanceClassGuard => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).class_guard,
        )),
        RuntimeFn::InstanceMakeClass => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).create_class,
        )),
        RuntimeFn::InstanceSetupAnnotations => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).setup_annotations,
        )),
        RuntimeFn::InstanceCaptureDefinitionContext => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).capture_definition,
        )),
        RuntimeFn::InstanceDefinitionModule => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).definition_module,
        )),
        RuntimeFn::InstanceRelativeImport => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).relative_import,
        )),
        RuntimeFn::FrozenRelativeFromList => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).frozen_relative,
        )),
        RuntimeFn::ReadFrozenRelative => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).read_frozen_relative,
        )),
        RuntimeFn::InstanceRelativeImportAttr => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).relative_attribute,
        )),
        RuntimeFn::InstanceImportName => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).import_name,
        )),
        RuntimeFn::InstanceImportAttribute => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).import_attribute,
        )),
        RuntimeFn::InstancePublishOrderedName => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .publish_name
                .expect("validated named publication"),
        )),
        RuntimeFn::InstanceReadOrderedParent => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .read_parent
                .expect("validated named reader"),
        )),
        RuntimeFn::InstanceImportReceiverStar => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .import_receiver_star
                .expect("validated ordinary receiver star ABI"),
        )),
        RuntimeFn::InstanceImportOrderedStar => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .import_ordered_star
                .expect("validated ordered instance star ABI"),
        )),
        RuntimeFn::InstanceImportStableStar => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .import_stable_star
                .expect("validated stable instance star ABI"),
        )),
        RuntimeFn::InstanceImportStar => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs)
                .import_star
                .expect("validated instance star ABI"),
        )),
        RuntimeFn::InstanceImportGuard => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).import_guard,
        )),
        RuntimeFn::InstanceDirectGlobals => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).direct_globals,
        )),
        RuntimeFn::InstanceLoadName => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).load_name,
        )),
        RuntimeFn::InstanceStoreName => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).store_name,
        )),
        RuntimeFn::InstanceExecutionSource => ins.push(Instruction::call(
            crate::instance_refs::required(ctx.runtime_refs).execution_source,
        )),
        RuntimeFn::PrintTarget => ins.push(Instruction::call(ctx.runtime_refs.system.print_target)),
        RuntimeFn::WriteI64 => ins.push(Instruction::call(system.write_i64)),
        RuntimeFn::WriteF64 => ins.push(Instruction::call(system.write_f64)),
        RuntimeFn::WriteBool => ins.push(Instruction::call(system.write_bool)),
        RuntimeFn::WriteStr => ins.push(Instruction::call(system.write_str)),
        RuntimeFn::WriteNewline => ins.push(Instruction::call(system.write_newline)),
        RuntimeFn::WriteSep => ins.push(Instruction::call(system.write_sep)),
        RuntimeFn::StrConcat => ins.push(Instruction::call(ctx.runtime_refs.str_concat)),
        RuntimeFn::StrConcat3 => ins.push(Instruction::call(ctx.runtime_refs.str_concat3)),
        RuntimeFn::FloorDivI64 => ins.push(Instruction::call(ctx.runtime_refs.floor_div_i64)),
        RuntimeFn::ModI64 => ins.push(Instruction::call(ctx.runtime_refs.mod_i64)),
        RuntimeFn::PowI64 => ins.push(Instruction::call(ctx.runtime_refs.pow_i64)),
        RuntimeFn::TrueDivF64 => ins.push(Instruction::call(ctx.runtime_refs.true_div_f64)),
        RuntimeFn::FloorDivF64 => ins.push(Instruction::call(ctx.runtime_refs.floor_div_f64)),
        RuntimeFn::ModF64 => ins.push(Instruction::call(ctx.runtime_refs.mod_f64)),
        RuntimeFn::PowF64 => ins.push(Instruction::call(ctx.runtime_refs.pow_f64)),
        RuntimeFn::F64ToI64 => ins.push(Instruction::call(ctx.runtime_refs.f64_to_i64)),
        RuntimeFn::AbsI64 => ins.push(Instruction::call(ctx.runtime_refs.abs_i64)),
        RuntimeFn::AbsF64 => ins.push(Instruction::call(ctx.runtime_refs.abs_f64)),
        RuntimeFn::ShlI64 => ins.push(Instruction::call(ctx.runtime_refs.shl_i64)),
        RuntimeFn::ShrI64 => ins.push(Instruction::call(ctx.runtime_refs.shr_i64)),
        RuntimeFn::CoroutineEnterAwaitStart => ins.push(Instruction::call(
            ctx.runtime_refs.generators.coroutine_enter_await_start,
        )),
        RuntimeFn::CoroutineExitAwaitStart => ins.push(Instruction::call(
            ctx.runtime_refs.generators.coroutine_exit_await_start,
        )),
        RuntimeFn::CoroutineNextAwaitStart => ins.push(Instruction::call(
            ctx.runtime_refs.generators.coroutine_next_await_start,
        )),
        RuntimeFn::AsyncIterStart => ins.push(Instruction::call(
            ctx.runtime_refs.generators.async_iter_start,
        )),
        RuntimeFn::AsyncIterNext => ins.push(Instruction::call(
            ctx.runtime_refs.generators.async_iter_next,
        )),
        RuntimeFn::AsyncIterIsStop => ins.push(Instruction::call(
            ctx.runtime_refs.generators.async_iter_is_stop,
        )),
        RuntimeFn::HandlerEnterGuard => ins.push(Instruction::call(
            ctx.runtime_refs.native_traceback.enter_guard,
        )),
        RuntimeFn::TracebackHandled => {
            ins.push(Instruction::call(ctx.runtime_refs.native_traceback.handled))
        }
        RuntimeFn::RaisePrepareExplicit => ins.push(Instruction::call(
            ctx.runtime_refs.native_traceback.explicit_raise,
        )),
        RuntimeFn::TracebackReceive => {
            ins.push(Instruction::call(ctx.runtime_refs.native_traceback.receive))
        }
        RuntimeFn::GeneratorTracebackReceive => ins.push(Instruction::call(
            ctx.runtime_refs.native_traceback.generator_receive,
        )),
        RuntimeFn::TracebackOf => ins.push(Instruction::call(ctx.runtime_refs.native_traceback.of)),
        RuntimeFn::AsyncGeneratorCreate => ins.push(Instruction::call(
            ctx.runtime_refs
                .generators
                .async_generator_create
                .expect("MIR 已校验异步生成器 ABI"),
        )),
        RuntimeFn::AsyncGeneratorItem => ins.push(Instruction::call(
            ctx.runtime_refs
                .generators
                .async_generator_item
                .expect("MIR 已校验异步生成器 ABI"),
        )),
        RuntimeFn::CoroutineCreate => ins.push(Instruction::call(
            ctx.runtime_refs.generators.coroutine_create,
        )),
        RuntimeFn::CoroutineAwaitStart => ins.push(Instruction::call(
            ctx.runtime_refs.generators.coroutine_await_start,
        )),
        RuntimeFn::GeneratorDelegateStart => {
            ins.push(Instruction::call(ctx.runtime_refs.delegation.start))
        }
        RuntimeFn::GeneratorDelegateStep => {
            ins.push(Instruction::call(ctx.runtime_refs.delegation.step))
        }
        RuntimeFn::GeneratorDelegateCurrent => {
            ins.push(Instruction::call(ctx.runtime_refs.delegation.current))
        }
        RuntimeFn::GeneratorDelegateResult => {
            ins.push(Instruction::call(ctx.runtime_refs.delegation.result))
        }
        RuntimeFn::GeneratorInput => ins.push(Instruction::call(ctx.runtime_refs.generators.input)),
        RuntimeFn::GeneratorRetry => ins.push(Instruction::call(ctx.runtime_refs.generators.retry)),
        RuntimeFn::GeneratorStateData => {
            ins.push(Instruction::call(ctx.runtime_refs.generators.state_data))
        }
        RuntimeFn::GeneratorStateGetPC => {
            ins.push(Instruction::call(ctx.runtime_refs.generators.state_pc))
        }
        RuntimeFn::GeneratorSumTryConsume => ins.push(Instruction::call(
            ctx.runtime_refs.generators.sum_try_consume,
        )),
        RuntimeFn::GeneratorSumRangeGuard => ins.push(Instruction::call(
            ctx.runtime_refs.generators.sum_range_guard,
        )),
        RuntimeFn::GeneratorStateSetPC => {
            ins.push(Instruction::call(ctx.runtime_refs.generators.state_set_pc))
        }
        RuntimeFn::ArrayGet => ins.push(Instruction::call(ctx.runtime_refs.array_get)),
        RuntimeFn::ArraySet => ins.push(Instruction::call(ctx.runtime_refs.array_set)),
        RuntimeFn::NumericListCreate => {
            ins.push(Instruction::call(ctx.runtime_refs.numeric_list.create))
        }
        RuntimeFn::NumericListAppendF64 => {
            ins.push(Instruction::call(ctx.runtime_refs.numeric_list.append_f64))
        }
        RuntimeFn::NumericListPeekList => {
            ins.push(Instruction::call(ctx.runtime_refs.numeric_list.peek_list))
        }
        RuntimeFn::NumericListCanReadF64 => ins.push(Instruction::call(
            ctx.runtime_refs.numeric_list.can_read_f64,
        )),
        RuntimeFn::NumericListReadCheckedF64 => ins.push(Instruction::call(
            ctx.runtime_refs.numeric_list.read_checked_f64,
        )),
        RuntimeFn::NumericListReadF64 => {
            ins.push(Instruction::call(ctx.runtime_refs.numeric_list.read_f64))
        }
        RuntimeFn::RecordsTryIncrementMaterialized => {
            ins.push(Instruction::call(ctx.runtime_refs.accumulator.records_try))
        }
        RuntimeFn::NumericAccumulatorCreate => {
            ins.push(Instruction::call(ctx.runtime_refs.accumulator.create))
        }
        RuntimeFn::NumericAccumulatorAdd => {
            ins.push(Instruction::call(ctx.runtime_refs.accumulator.add))
        }
        RuntimeFn::NumericAccumulatorValue => {
            ins.push(Instruction::call(ctx.runtime_refs.accumulator.value))
        }
        RuntimeFn::CellNew => ins.push(Instruction::call(ctx.runtime_refs.cell_new)),
        RuntimeFn::CellGet => ins.push(Instruction::call(ctx.runtime_refs.cell_get)),
        RuntimeFn::CellSet => ins.push(Instruction::call(ctx.runtime_refs.cell_set)),
        RuntimeFn::CellGetFree => ins.push(Instruction::call(ctx.runtime_refs.cell_get_free)),
        RuntimeFn::CallValueGeneric => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.generic_call,
        )),
        RuntimeFn::CallValue => ins.push(Instruction::call(ctx.runtime_refs.call_value)),
        RuntimeFn::BuiltinFunction => {
            ins.push(Instruction::call(ctx.runtime_refs.function_objects.builtin))
        }
        RuntimeFn::ClassNamespaceContains => ins.push(Instruction::call(
            ctx.runtime_refs.classes.namespace_contains,
        )),
        RuntimeFn::ClassNamespaceGet => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.class_namespace_get,
        )),
        RuntimeFn::DictSetScalarKey => {
            ins.push(Instruction::call(ctx.runtime_refs.dict_set_scalar_key))
        }
        RuntimeFn::DictUnpackMapping => {
            ins.push(Instruction::call(ctx.runtime_refs.dict_unpack_mapping))
        }
        RuntimeFn::BeginTypeKeywords => ins.push(Instruction::call(
            ctx.runtime_refs.classes.begin_type_keywords,
        )),
        RuntimeFn::CaptureTypeKeyword => ins.push(Instruction::call(
            ctx.runtime_refs.classes.capture_type_keyword,
        )),
        RuntimeFn::ValidateOrdinaryBase => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.validate))
        }
        RuntimeFn::TypedDictBegin => ins.push(Instruction::call(ctx.runtime_refs.typed_dict.begin)),
        RuntimeFn::TypedDictFinish => {
            ins.push(Instruction::call(ctx.runtime_refs.typed_dict.finish))
        }
        RuntimeFn::EnumAuto => ins.push(Instruction::call(ctx.runtime_refs.enum_auto)),
        RuntimeFn::EnumCreate => ins.push(Instruction::call(ctx.runtime_refs.enum_create)),
        RuntimeFn::EnumFinalize => ins.push(Instruction::call(ctx.runtime_refs.enum_finalize)),
        RuntimeFn::FinalizeReflectedOrdinaryClass => ins.push(Instruction::call(
            ctx.runtime_refs
                .function_objects
                .finalize_reflected_ordinary_class,
        )),
        RuntimeFn::FinalizeOrdinaryClass => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.finalize_ordinary_class,
        )),
        RuntimeFn::DeclareDataclass => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.declare_dataclass,
        )),
        RuntimeFn::ApplyDataclass => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.apply_dataclass,
        )),
        RuntimeFn::FunctionMetadata => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.metadata,
        )),
        RuntimeFn::FunctionIntrospectionKind => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.introspection_kind,
        )),
        RuntimeFn::StockThinLoadGlobal => ins.push(Instruction::call(
            ctx.runtime_refs
                .stock_thin
                .as_ref()
                .expect("薄函数ABI")
                .load_global,
        )),
        RuntimeFn::FunctionModule => {
            ins.push(Instruction::call(ctx.runtime_refs.function_objects.module))
        }
        RuntimeFn::FunctionDefaults => {
            ins.push(Instruction::CastClass {
                skip_type_check: false,
                param0: ctx.runtime_refs.py_function_type.clone(),
            });
            ins.push(Instruction::call(ctx.runtime_refs.py_function_get_defaults));
        }
        RuntimeFn::FunctionDefaultsUnobserved => ins.push(Instruction::call(
            ctx.runtime_refs.function_objects.defaults_unobserved,
        )),
        RuntimeFn::TypeObject => ins.push(Instruction::call(ctx.runtime_refs.type_object)),
        RuntimeFn::LoadDefaultBuiltin => {
            ins.push(Instruction::call(ctx.runtime_refs.load_default_builtin))
        }
        RuntimeFn::ArgError => ins.push(Instruction::call(ctx.runtime_refs.arg_error)),
        RuntimeFn::StarArg => ins.push(Instruction::call(ctx.runtime_refs.star_arg)),
        RuntimeFn::FormatValue => ins.push(Instruction::call(ctx.runtime_refs.format_value)),
        RuntimeFn::WriteObject => ins.push(Instruction::call(system.write_object)),
        RuntimeFn::DynBinary => ins.push(Instruction::call(ctx.runtime_refs.dyn_binary)),
        RuntimeFn::DynRichCompareValue => {
            ins.push(Instruction::call(ctx.runtime_refs.dyn_rich_compare_value))
        }
        RuntimeFn::DynCompare => ins.push(Instruction::call(ctx.runtime_refs.dyn_compare)),
        RuntimeFn::DynUnary => ins.push(Instruction::call(ctx.runtime_refs.dyn_unary)),
        RuntimeFn::DynTruthy => ins.push(Instruction::call(ctx.runtime_refs.dyn_truthy)),
        RuntimeFn::DynNone => ins.push(Instruction::call(ctx.runtime_refs.dyn_none)),
        RuntimeFn::UnicodeFromCodePoints => {
            ins.push(Instruction::call(ctx.runtime_refs.unicode_from_codepoints))
        }
        RuntimeFn::DynFromDecimal => ins.push(Instruction::call(ctx.runtime_refs.dyn_from_decimal)),
        RuntimeFn::DynToInt => ins.push(Instruction::call(ctx.runtime_refs.dyn_to_int)),
        RuntimeFn::DynToFloat => ins.push(Instruction::call(ctx.runtime_refs.dyn_to_float)),
        RuntimeFn::DynAbs => ins.push(Instruction::call(ctx.runtime_refs.dyn_abs)),
        RuntimeFn::MakeException => ins.push(Instruction::call(ctx.runtime_refs.make_exception)),
        RuntimeFn::WithCause => ins.push(Instruction::call(ctx.runtime_refs.with_cause)),
        RuntimeFn::RangeStep => ins.push(Instruction::call(ctx.runtime_refs.range_step)),
        RuntimeFn::HandlerEnter => ins.push(Instruction::call(ctx.runtime_refs.handler_enter)),
        RuntimeFn::HandlerLeave => ins.push(Instruction::call(ctx.runtime_refs.handler_leave)),
        RuntimeFn::ExceptionMatch => ins.push(Instruction::call(ctx.runtime_refs.exception_match)),
        RuntimeFn::Reraise => ins.push(Instruction::call(ctx.runtime_refs.reraise)),
        #[cfg(feature = "trace-adapter-test")]
        RuntimeFn::TraceAdapterExplicit => {
            ins.push(Instruction::call(ctx.runtime_refs.trace_adapter_explicit));
        }
        #[cfg(feature = "trace-adapter-test")]
        RuntimeFn::TraceAdapterHandle => {
            ins.push(Instruction::call(ctx.runtime_refs.trace_adapter_handle));
        }
        #[cfg(feature = "trace-adapter-test")]
        RuntimeFn::TraceAdapterForward => {
            ins.push(Instruction::call(ctx.runtime_refs.trace_adapter_forward));
        }
        RuntimeFn::RaisePrepare => ins.push(Instruction::call(ctx.runtime_refs.raise_prepare)),
        RuntimeFn::TraceV1Explicit
        | RuntimeFn::TraceV1Park
        | RuntimeFn::TraceV1Match
        | RuntimeFn::TraceV1Abort
        | RuntimeFn::TraceV1AllMiss
        | RuntimeFn::TraceV1Handle
        | RuntimeFn::TraceV1Forward
        | RuntimeFn::TraceV1GeneratorCatch
        | RuntimeFn::TraceV1GeneratorDepth => ins.push(Instruction::call(
            ctx.runtime_refs
                .trace_product
                .as_ref()
                .expect("已验证的产品 trace 引用")
                .get(*rt_fn),
        )),
        RuntimeFn::MakeUnbound => ins.push(Instruction::call(ctx.runtime_refs.make_unbound)),
        RuntimeFn::TraceCheckDepth => {
            ins.push(Instruction::call(ctx.runtime_refs.trace_check_depth))
        }
        RuntimeFn::TracePush => ins.push(Instruction::call(ctx.runtime_refs.trace_push)),
        RuntimeFn::TracePushWithOrigin => {
            ins.push(Instruction::call(ctx.runtime_refs.origins.push_frame))
        }
        RuntimeFn::ModuleExecutionSource => {
            ins.push(Instruction::call(ctx.runtime_refs.origins.module_source))
        }
        RuntimeFn::ModuleExecutionSourceWithCode => ins.push(Instruction::call(
            ctx.runtime_refs.origins.module_source_with_code,
        )),
        RuntimeFn::TraceLine => ins.push(Instruction::call(ctx.runtime_refs.trace_line)),
        RuntimeFn::TracePopTo => ins.push(Instruction::call(ctx.runtime_refs.trace_pop_to)),
        RuntimeFn::DynStr => ins.push(Instruction::call(ctx.runtime_refs.dyn_str)),
        RuntimeFn::DynType => ins.push(Instruction::call(ctx.runtime_refs.dyn_type)),
        RuntimeFn::DynGetAttr => ins.push(Instruction::call(ctx.runtime_refs.pic_get_attr)),
        RuntimeFn::SetAttr => ins.push(Instruction::call(ctx.runtime_refs.pic_set_attr)),
        RuntimeFn::LoadChecked => ins.push(Instruction::call(ctx.runtime_refs.load_checked)),
        RuntimeFn::LoadName => ins.push(Instruction::call(ctx.runtime_refs.bindings.load_name)),
        RuntimeFn::CheckGlobalBound => {
            ins.push(Instruction::call(ctx.runtime_refs.bindings.check_name))
        }
        RuntimeFn::ModuleMetadata => ins.push(Instruction::call(ctx.runtime_refs.module_metadata)),
        RuntimeFn::ModuleFile => ins.push(Instruction::call(ctx.runtime_refs.module_file)),
        RuntimeFn::ImportModule => ins.push(Instruction::call(ctx.runtime_refs.import_module)),
        RuntimeFn::PackageKeyGuard => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.package_key_guard,
        )),
        RuntimeFn::OpenFacade => ins.push(Instruction::call(ctx.runtime_refs.bindings.open_facade)),
        RuntimeFn::ImportStar => ins.push(Instruction::call(ctx.runtime_refs.import_star)),
        RuntimeFn::OpenFlowStar => {
            ins.push(Instruction::call(ctx.runtime_refs.bindings.open_flow_star))
        }
        RuntimeFn::OpenHiddenFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.open_hidden_flow_star,
        )),
        RuntimeFn::ImportHiddenFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.import_hidden_flow_star,
        )),
        RuntimeFn::OpenAnnotationFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.open_annotation_flow_star,
        )),
        RuntimeFn::ImportAnnotationFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.import_annotation_flow_star,
        )),
        RuntimeFn::ImportPackageFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs
                .package_flow_import
                .expect("validated package flow"),
        )),
        RuntimeFn::OpenDeletionFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.open_deletion_flow_star,
        )),
        RuntimeFn::RecordDeletionFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.record_deletion_flow_star,
        )),
        RuntimeFn::ImportDeletionFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.import_deletion_flow_star,
        )),
        RuntimeFn::RecordFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.record_flow_star,
        )),
        RuntimeFn::ImportFlowStar => ins.push(Instruction::call(
            ctx.runtime_refs.bindings.import_flow_star,
        )),
        RuntimeFn::ReadLinkedPackageMember => {
            ins.push(Instruction::call(ctx.runtime_refs.fromlist.linked))
        }
        RuntimeFn::ImportAttr => ins.push(Instruction::call(ctx.runtime_refs.fromlist.legacy)),
        RuntimeFn::PrepareNativeFromList => {
            ins.push(Instruction::call(ctx.runtime_refs.fromlist.prepare))
        }
        RuntimeFn::ReadNativeFromList => {
            ins.push(Instruction::call(ctx.runtime_refs.fromlist.read))
        }
        RuntimeFn::PrepareHardRelativeFromList => ins.push(Instruction::call(
            ctx.runtime_refs
                .hard_named
                .expect("validated relative prepare")
                .3,
        )),
        RuntimeFn::PrepareHardNamedFromList => ins.push(Instruction::call(
            ctx.runtime_refs
                .hard_named
                .expect("validated hard named prepare")
                .0,
        )),
        RuntimeFn::ReadHardNamedFromList => ins.push(Instruction::call(
            ctx.runtime_refs
                .hard_named
                .expect("validated hard named read")
                .1,
        )),
        RuntimeFn::CallMethod => ins.push(Instruction::call(ctx.runtime_refs.call_method)),
        // 容器相关的调用与 CallWithArgs 走同一张表
        RuntimeFn::MakeList
        | RuntimeFn::MakeTuple
        | RuntimeFn::MakeSet
        | RuntimeFn::MakeDict
        | RuntimeFn::MakeSlice
        | RuntimeFn::MakeBytes
        | RuntimeFn::GetItem
        | RuntimeFn::SetItem
        | RuntimeFn::DelItem
        | RuntimeFn::Contains
        | RuntimeFn::Len
        | RuntimeFn::IsSame
        | RuntimeFn::ReprValue
        | RuntimeFn::FunctionLocalsValidate
        | RuntimeFn::FunctionLocalsEnsure
        | RuntimeFn::FunctionLocalsSync
        | RuntimeFn::DynBuiltin
        | RuntimeFn::CaptureModuleTarget
        | RuntimeFn::IsModule
        | RuntimeFn::CallCapturedMethod
        | RuntimeFn::PrepareMethod
        | RuntimeFn::ContextMethod
        | RuntimeFn::SetAdd
        | RuntimeFn::SetExtend
        | RuntimeFn::GuardedListSetFalseLoop
        | RuntimeFn::ListAppend
        | RuntimeFn::ListExtend
        | RuntimeFn::UnpackSequence
        | RuntimeFn::UnpackEx
        | RuntimeFn::UnpackCheck
        | RuntimeFn::IterStart
        | RuntimeFn::IterNextOk
        | RuntimeFn::MakeComprehensionList
        | RuntimeFn::IsEnumerateIterator
        | RuntimeFn::EnumerateCurrentIndex
        | RuntimeFn::EnumerateCurrentValue
        | RuntimeFn::IterValue
        | RuntimeFn::MakeClass
        | RuntimeFn::PrepareSiblingClass
        | RuntimeFn::PrepareOrdinaryMiClass
        | RuntimeFn::PrepareRuntimeDerivedClass
        | RuntimeFn::DelAttr
        | RuntimeFn::PublishLinkedFunction
        | RuntimeFn::CaptureLinkedQualifiedBase
        | RuntimeFn::CaptureLinkedFunctionValue
        | RuntimeFn::CaptureLinkedNamespaceValue
        | RuntimeFn::PublishLinkedSetterHelper
        | RuntimeFn::ConstructLinkedSetterValue
        | RuntimeFn::CaptureLinkedPropertySetter
        | RuntimeFn::CaptureLinkedDescriptor
        | RuntimeFn::Decorate => {
            ins.push(Instruction::call(runtime_method(*rt_fn, ctx.runtime_refs)))
        }
        #[cfg(feature = "native-abc-views")]
        RuntimeFn::PrepareNativeViewClass => {
            ins.push(Instruction::call(runtime_method(*rt_fn, ctx.runtime_refs)))
        }
        #[cfg(feature = "native-int-subclass")]
        RuntimeFn::PrepareIntSubclass => ins.push(Instruction::call(
            ctx.runtime_refs.classes.prepare_int_layout,
        )),
        RuntimeFn::TraceAttach => {
            // M2.2 用 PrepareRaise 合并了「挂栈帧 + 挂上下文」，这里不再单独发射
            ins.push(Instruction::NoOperation);
        }
        RuntimeFn::CastToI64 => ins.push(Instruction::call(ctx.runtime_refs.cast_to_i64)),
        RuntimeFn::CastToF64 => ins.push(Instruction::call(ctx.runtime_refs.cast_to_f64)),
        RuntimeFn::CastToBool => ins.push(Instruction::call(ctx.runtime_refs.cast_to_bool)),
        RuntimeFn::CastToStr => ins.push(Instruction::call(ctx.runtime_refs.cast_to_str)),
    }
}
