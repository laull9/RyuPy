# 仅调用验收器逐行提取的两个原方法；不运行 FastAPI 或 SQLAlchemy。
if "--unsupported" not in sys.argv:
    for value in (None, "550E8400e29B41d4a716446655440000", UUID("550e8400-e29b-41d4-a716-446655440000")):
        stored = process_bind_param(None, value, None)
        result = process_result_value(None, stored, None)
        print(stored, result, isinstance(result, UUID))
    body = {"id": str(uuid4())}
    assert UUID(body["id"]).version == 4
    print(len(UUID(body["id"]).hex))
