"""发布选项的必需字段与显式扩展；接受已登记冷选项，未知键和错误类型仍拒绝。"""
from manifest_files import ManifestError

BOOL_OPTIONS = frozenset(('experimental_direct_accumulator', 'experimental_foreach_accumulator',
                         'experimental_leaf_inline', 'diagnostic_scalar_slp', 'experimental_packed_slp'))
OPTION_KEYS = BOOL_OPTIONS | {'instance_modules', 'module_environment_policy'}
OPTIONAL_BOOL_OPTIONS = frozenset(('experimental_records_increment',
                                  'experimental_stock_thin_functions',
                                  'experimental_stock_module_namespaces'))
# 与ModuleEnvironmentPolicy.identity的三个生产者值一致；不放行任意未知策略。
POLICIES = frozenset(('explicit-only', 'catalog-only', 'ordinary-dynamic-module-pilot'))


def validate_options(options):
    if (not isinstance(options, dict) or not OPTION_KEYS <= set(options)
            or set(options) - OPTION_KEYS - OPTIONAL_BOOL_OPTIONS - {'distribution_metadata', 'closed_native_registration', 'closed_native_package_registration'}):
        raise ManifestError('compiler.options缺少必需字段或包含未登记扩展')
    if any(type(options[key]) is not bool
           for key in BOOL_OPTIONS | (OPTIONAL_BOOL_OPTIONS & set(options))):
        raise ManifestError('优化开关必须是bool')
    if 'distribution_metadata' in options and not isinstance(options['distribution_metadata'], dict):
        raise ManifestError('distribution_metadata必须是冻结的元数据报告对象')
    if 'closed_native_registration' in options:
        plan = options['closed_native_registration']
        common = {'schema_version', 'entry_module', 'source_domain', 'registrars', 'runtime_dependency_closure_proven'}
        if (type(plan) is not dict or not common <= set(plan)
                or type(plan['schema_version']) is not int
                or type(plan['entry_module']) is not int or plan['entry_module'] != 0
                or plan['registrars'] not in (['core'], ['core', 'math'])
                or plan['runtime_dependency_closure_proven'] is not False):
            raise ManifestError('未知或越界的静态原生注册根审计记录')
        if plan['schema_version'] == 1:
            if set(plan) != common or plan['source_domain'] != 'single-hard-numeric-v1':
                raise ManifestError('未知或越界的静态原生注册根审计记录')
        elif plan['schema_version'] == 2:
            if set(plan) != common | {'source_graph'} or plan['source_domain'] != 'flat-hard-numeric-v2':
                raise ManifestError('未知多硬源注册根审计记录')
            validate_closed_graph(plan['source_graph'], plan['registrars'])
        else:
            raise ManifestError('未知静态原生注册根审计schema')
    if 'closed_native_package_registration' in options:
        if 'closed_native_registration' in options:
            raise ManifestError('互斥静态注册根profile')
        validate_closed_package(options['closed_native_package_registration'])
    modules = options['instance_modules']
    # Session允许重复的显式选择；这里只验真实序列/字符串，不凭空去重或扩大选择能力。
    if type(modules) is not list or any(type(name) is not str or not name for name in modules):
        raise ManifestError('instance_modules必须是非空字符串组成的列表（空列表允许）')
    if type(options['module_environment_policy']) is not str or options['module_environment_policy'] not in POLICIES:
        raise ManifestError('未知module_environment_policy')


def validate_closed_graph(rows, registrars):
    """只验证审计输出形状，不把报告当作运行时授权。"""
    import re
    def bad():
        raise ManifestError('多硬源静态注册根图审计不符')
    if type(rows) is not list or not 2 <= len(rows) <= 256:
        bad()
    names = set()
    end = 0
    edges = []
    math = False
    for i, row in enumerate(rows):
        if (type(row) is not dict or set(row) != {'module_id', 'name', 'logical_source', 'source_sha256', 'function_range', 'imports'}
                or type(row['module_id']) is not int or row['module_id'] != i
                or type(row['name']) is not str or not re.fullmatch(r'[A-Za-z_]\w*', row['name'], re.ASCII)
                or row['name'] in names or (i == 0) != (row['name'] == '__main__')
                or type(row['logical_source']) is not str
                or type(row['source_sha256']) is not str or not re.fullmatch(r'[0-9a-f]{64}', row['source_sha256'])
                or type(row['function_range']) is not list or len(row['function_range']) != 2
                or any(type(x) is not int for x in row['function_range'])
                or row['function_range'][0] != end or row['function_range'][1] <= end
                or type(row['imports']) is not list):
            bad()
        logical = row['logical_source']
        if i == 0:
            if not logical.startswith('entry/') or not logical[6:] or '/' in logical[6:] or '\\' in logical[6:]:
                bad()
        elif logical != 'modules/' + row['name'] + '.py':
            bad()
        names.add(row['name'])
        end = row['function_range'][1]
        bindings = set()
        children = []
        for edge in row['imports']:
            if (type(edge) is not dict or not {'binding', 'kind'} <= set(edge)
                    or type(edge['binding']) is not str or edge['binding'] in bindings):
                bad()
            bindings.add(edge['binding'])
            if edge['kind'] == 'source':
                if (set(edge) != {'binding', 'kind', 'module_id'}
                        or type(edge['module_id']) is not int or not 0 < edge['module_id'] < len(rows)
                        or edge['module_id'] == i):
                    bad()
                children.append((edge['module_id'], edge['binding']))
            elif edge['kind'] == 'native':
                if set(edge) != {'binding', 'kind', 'registrar'} or edge['binding'] != 'math' or edge['registrar'] != 'math':
                    bad()
                math = True
            else:
                bad()
        edges.append(children)
    if math != (registrars == ['core', 'math']) or (math and 'math' in names):
        bad()
    state = [0] * len(rows)
    def visit(i):
        if state[i] == 1:
            bad()
        if state[i] == 2:
            return
        state[i] = 1
        for child, binding in edges[i]:
            if rows[child]['name'] != binding:
                bad()
            visit(child)
        state[i] = 2
    visit(0)
    if state != [2] * len(rows):
        bad()


def validate_closed_package(plan):
    """Explicit package authority receipt shape, not runtime or asset authorization."""
    import re
    common = {'schema_version','source_domain','runtime_sha256','managed_sha256','audit_source_sha256',
              'registrar_mask','native_registry_names','literal_absent_roots','source_graph','runtime_dependency_closure_proven'}
    def bad():
        raise ManifestError('硬源包静态注册根审计记录不符')
    if (type(plan) is not dict or set(plan) != common or type(plan['schema_version']) is not int
            or plan['schema_version'] != 1 or plan['source_domain'] != 'hard-package-plain-authority-v1'
            or plan['runtime_dependency_closure_proven'] is not False):
        bad()
    if any(type(plan[key]) is not str or not re.fullmatch(r'[0-9a-f]{64}',plan[key])
           for key in ('runtime_sha256','managed_sha256','audit_source_sha256')):
        bad()
    mask = plan['registrar_mask']
    groups = [(1,['sys','builtins']),(32,['functools']),(128,['__future__']),(1024,['warnings']),(2048,['os','os.path'])]
    if type(mask) is not int or not (mask & 1) or mask == 1 or mask & ~sum(x[0] for x in groups):
        bad()
    names = [n for bit,group in groups if mask & bit for n in group]
    if plan['native_registry_names'] != names:
        bad()
    absent = plan['literal_absent_roots']
    if (type(absent) is not list or any(type(n) is not str or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',n) for n in absent)
            or absent != sorted(set(absent)) or set(absent)&set(names)):
        bad()
    rows=plan['source_graph']
    if type(rows) is not list or not 2<=len(rows)<=256:
        bad()
    seen=set()
    end=0
    for i,row in enumerate(rows):
        if (type(row) is not dict or set(row)!={'module_id','name','logical_source','source_sha256','function_range'}
                or type(row['module_id']) is not int or row['module_id']!=i
                or type(row['name']) is not str or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*',row['name'])
                or row['name'] in seen or (i==0)!=(row['name']=='__main__')
                or type(row['source_sha256']) is not str or not re.fullmatch(r'[0-9a-f]{64}',row['source_sha256'])
                or type(row['function_range']) is not list or len(row['function_range'])!=2
                or any(type(x) is not int for x in row['function_range']) or row['function_range'][0]!=end
                or row['function_range'][1]<=end or type(row['logical_source']) is not str):
            bad()
        logical=row['logical_source']
        if i==0:
            if not logical.startswith('entry/') or not logical[6:] or '/' in logical[6:] or '\\' in logical[6:]:
                bad()
        else:
            root='modules/'+row['name'].replace('.','/')
            if logical not in (root+'.py',root+'/__init__.py'):
                bad()
        end=row['function_range'][1];seen.add(row['name'])
    if seen&set(names) or seen&set(absent):
        bad()
