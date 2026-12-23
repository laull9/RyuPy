# 两种费率与可选第三种模式，复用同一代码对象服务互不相干的账户。
tariff_events = []
def tariff_select(tag, yes):
    tariff_events.append(tag)
    return yes
def issue_tariff(factory, retail, credit):
    return factory(
        ("def bill(n):\n" "    return base + n * unit\n" "label = 'retail tariff!'")
        if tariff_select("retail", retail) else
        (("def bill(n):\n" "    return base - n * unit\n" "label = 'credit tariff!'")
         if tariff_select("credit", credit) else
         ("def bill(n):\n" "    return base + n\n" "label = 'flat tariff!'")),
        "tariff-rule.py", "exec")
def tariff_book(code, base, unit):
    globals_map={"base":base, "unit":unit}
    local_map={}
    exec(code, globals_map, local_map)
    return local_map["bill"], local_map["label"], globals_map
for retail, credit in [(True,True),(False,True),(False,False)]:
    tariff_events.clear()
    rule=issue_tariff(compile, retail, credit)
    first, label, owner=tariff_book(rule, 11, 3)
    other, label2, owner2=tariff_book(rule, 23, 7)
    fresh, label3, owner3=tariff_book(issue_tariff(compile,retail,credit), 9, 2)
    owner["base"]=17
    print("tariff",label,first(2),other(2),fresh(2),tariff_events,
          first.__globals__ is owner,other.__globals__ is owner2,
          first.__code__ is other.__code__,first.__code__ is fresh.__code__,
          label is label2,label is label3)
