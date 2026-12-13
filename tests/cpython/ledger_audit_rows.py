"""仅支持固定 ledger CI 的脱敏显示；文件名和函数坐标不是执行资格或身份见证。"""
from pathlib import Path

PHASES = ('startup', 'runtime', 'shutdown')

# 公开展示词表：只允许精确、已复核的标签离开运行机。新名字和其它来源统一隐去，
# 即使标签全部匹配，也不能判定代码对象归属。适用 Linux PBS 3.12.13 的固定样本。
DISPLAY = {
    '<external CPython call>': ('<module>',),
    '<frozen abc>': """
        <module> ABC ABCMeta ABCMeta.__new__ ABCMeta.__subclasscheck__ ABCMeta.register
        abstractclassmethod abstractproperty abstractstaticmethod
        """.split(),
    '<frozen codecs>': """
        <module> BufferedIncrementalDecoder BufferedIncrementalDecoder.__init__
        BufferedIncrementalEncoder Codec CodecInfo CodecInfo.__new__ IncrementalDecoder
        IncrementalDecoder.__init__ IncrementalEncoder IncrementalEncoder.__init__ StreamReader
        StreamReaderWriter StreamRecoder StreamWriter
        """.split(),
    '<frozen getpath>': ('<module>',),
    '<frozen importlib._bootstrap>': """
        BuiltinImporter.create_module BuiltinImporter.exec_module BuiltinImporter.find_spec
        BuiltinImporter.is_package FrozenImporter._resolve_filename FrozenImporter.create_module
        FrozenImporter.exec_module FrozenImporter.find_spec ModuleSpec.__init__ ModuleSpec.cached
        ModuleSpec.has_location ModuleSpec.parent _BlockingOnManager.__enter__
        _BlockingOnManager.__exit__ _BlockingOnManager.__init__ _ImportLockContext.__enter__
        _ImportLockContext.__exit__ _ModuleLock.__init__ _ModuleLock.acquire _ModuleLock.release
        _ModuleLockManager.__enter__ _ModuleLockManager.__exit__ _ModuleLockManager.__init__
        _WeakValueDictionary.__init__.<locals>.KeyedRef.__init__
        _WeakValueDictionary.__init__.<locals>.KeyedRef.__new__
        _WeakValueDictionary.__init__.<locals>.KeyedRef.remove _WeakValueDictionary.setdefault
        _call_with_frames_removed _find_and_load _find_and_load_unlocked _find_spec _get_module_lock
        _get_module_lock.<locals>.cb _handle_fromlist _init_module_attrs _install_external_importers
        _load_unlocked _lock_unlock_module _new_module
        _requires_builtin.<locals>._requires_builtin_wrapper _verbose_message module_from_spec
        spec_from_loader
        """.split(),
    '<frozen importlib._bootstrap_external>': """
        <genexpr> <module> ExtensionFileLoader FileFinder FileFinder.__init__
        FileFinder.__init__.<locals>.<genexpr> FileFinder._fill_cache FileFinder._get_spec
        FileFinder.find_spec FileFinder.path_hook
        FileFinder.path_hook.<locals>.path_hook_for_FileFinder FileLoader FileLoader.__init__
        FileLoader.get_data FileLoader.get_filename NamespaceLoader PathFinder PathFinder._get_spec
        PathFinder._path_hooks PathFinder._path_importer_cache PathFinder.find_spec SourceFileLoader
        SourceFileLoader.path_stats SourceLoader SourceLoader.get_code SourceLoader.source_to_code
        SourcelessFileLoader WindowsRegistryFinder _LoaderBasics _LoaderBasics.create_module
        _LoaderBasics.exec_module _NamespacePath _check_name
        _check_name.<locals>._check_name_wrapper _check_name.<locals>._wrap _classify_pyc
        _compile_bytecode _get_cached _get_supported_file_loaders _install _make_relax_case
        _make_relax_case.<locals>._relax_case _path_abspath _path_is_mode_type _path_isabs
        _path_isdir _path_isfile _path_join _path_split _path_split.<locals>.<genexpr> _path_stat
        _set_bootstrap_module _unpack_uint32 _validate_timestamp_pyc cache_from_source
        spec_from_file_location
        """.split(),
    '<frozen io>': '<module> BufferedIOBase IOBase RawIOBase TextIOBase'.split(),
    '<frozen zipimport>': '<module> ZipImportError zipimporter zipimporter.__init__'.split(),
    '<string>': ('<module>',),
    'entry.py': ('<module>',),
    'lib/python3.12/encodings/__init__.py': """
        <module> CodecRegistryError normalize_encoding search_function
        """.split(),
    'lib/python3.12/encodings/aliases.py': ('<module>',),
    'lib/python3.12/encodings/utf_8.py': """
        <module> IncrementalDecoder IncrementalEncoder StreamReader StreamWriter getregentry
        """.split(),
    'rollup.py': ('<module>',),
    'ryupy_compiled/__main__.py': ('<module>',),
    'ryupy_compiled/ledger/__init__.py': ('<module>',),
    'ryupy_compiled/ledger/rollup.py': ('<module>',),
}


def display_origin(name):
    return name if name in ('python', 'call_carrier_glue', 'stock_thin_glue') else 'unknown'


def summarize_rows(host):
    audit = host['execution_audit']
    home = Path(host['python_library']).parent.parent
    filenames = {str(home / name) if '/' in name else name: name for name in DISPLAY}
    rows = []
    calls = dict.fromkeys(PHASES, 0)
    unknown = 0
    for row in audit['frames']:
        phase, line, count = row['phase'], row['first_line'], row['calls']
        if phase not in PHASES or type(line) is not int or type(count) is not int or count < 1:
            raise ValueError('invalid ledger audit row')
        filename = filenames.get(row['file'], 'unknown')
        qualname = row['qualname'] if row['qualname'] in DISPLAY.get(filename, ()) else 'unknown'
        origin = display_origin(row['origin'])
        if 'unknown' in (origin, filename, qualname):
            unknown += count
        calls[phase] += count
        rows.append(dict(phase=phase, origin=origin, filename=filename, qualname=qualname,
                         first_line=line, count=count))
    for phase, total in calls.items():
        recorded = audit[phase + '_frames']
        if type(recorded) is not int or recorded != total:
            raise ValueError('ledger audit phase count mismatch')
    return dict(schema=1, coverage='observed_labels_only', authoritative=False,
                phase_calls=calls, unknown_label_calls=unknown, rows=rows)
