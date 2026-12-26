# 原 Flaskr 官方测试夹具行为的最薄非 pytest 启动器。业务代码、模板、数据均未改。
import sys
from flaskr import create_app
from flaskr.db import init_db, get_db

with open(sys.argv[1], "r", encoding="utf8") as f:
    seed = f.read()
app = create_app({"TESTING": True, "DATABASE": sys.argv[2]})
with app.app_context():
    init_db()
    get_db().executescript(seed)

client = app.test_client()
case = sys.argv[3]

def output(response):
    print(response.status_code)
    print(response.headers.get("Location"))
    print(response.data)

def login(name):
    response = client.post("/auth/login", data={"username": name, "password": "test"})
    assert response.status_code == 302 and response.headers["Location"] == "/"
    return response

if case == "hello":
    response = client.get("/hello")
    assert response.status_code == 200 and response.data == b"Hello, World!"
    output(response)
elif case == "anonymous":
    for url in ("/create", "/1/update", "/1/delete"):
        response = client.post(url)
        assert response.status_code == 302 and "/auth/login" in response.headers["Location"]
        output(response)
elif case == "static":
    response = client.get("/static/style.css")
    assert response.status_code == 200 and len(response.data) > 0
    output(response)
    with open("asset.raw", "wb") as f:
        f.write(response.data)
elif case == "index":
    response = client.get("/")
    assert response.status_code == 200
    assert b"Log In" in response.data and b"Log Out" not in response.data
    assert b"test title" in response.data and b"test\nbody" in response.data
    assert b"by test on 2018-01-01" in response.data
    output(response)
elif case == "login":
    response = login("test")
    output(response)
    with client.session_transaction() as session:
        assert session["user_id"] == 1
        print(session["user_id"])
    with open("dynamic.txt", "w", encoding="utf8") as f:
        f.write(response.headers["Set-Cookie"])
    response = client.get("/")
    assert b"Log Out" in response.data and b'href="/1/update"' in response.data
    output(response)
elif case == "update":
    login("test")
    response = client.get("/1/update")
    assert response.status_code == 200
    output(response)
    response = client.post("/1/update", data={"title": "updated", "body": ""})
    assert response.status_code == 302
    output(response)
    with app.app_context():
        post = get_db().execute("SELECT * FROM post WHERE id = 1").fetchone()
        assert post["title"] == "updated" and post["body"] == ""
        print(post["id"], post["author_id"], post["title"], post["body"], post["created"])
elif case == "create":
    login("test")
    response = client.get("/create")
    assert response.status_code == 200
    output(response)
    response = client.post("/create", data={"title": "created", "body": ""})
    assert response.status_code == 302
    output(response)
    with app.app_context():
        db = get_db()
        count = db.execute("SELECT COUNT(id) FROM post").fetchone()[0]
        assert count == 2
        post = db.execute("SELECT * FROM post WHERE id = 2").fetchone()
        assert post["title"] == "created" and post["body"] == "" and post["author_id"] == 1
        print(count, post["id"], post["author_id"], post["title"], post["body"])
        with open("dynamic.txt", "w", encoding="utf8") as f:
            f.write(str(post["created"]))
elif case == "delete":
    login("test")
    response = client.post("/1/delete")
    assert response.status_code == 302
    output(response)
    with app.app_context():
        post = get_db().execute("SELECT * FROM post WHERE id = 1").fetchone()
        assert post is None
        print(post)
elif case == "author":
    with app.app_context():
        db = get_db()
        db.execute("UPDATE post SET author_id = 2 WHERE id = 1")
        db.commit()
    login("test")
    response = client.get("/1/update")
    assert response.status_code == 403
    output(response)
    for url in ("/1/update", "/1/delete"):
        response = client.post(url)
        assert response.status_code == 403
        output(response)
elif case == "missing":
    login("test")
    response = client.get("/2/update")
    assert response.status_code == 404
    output(response)
    for url in ("/2/update", "/2/delete"):
        response = client.post(url)
        assert response.status_code == 404
        output(response)
else:
    raise AssertionError("unknown original business case")
