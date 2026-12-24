# 确保默认 SQLite 模块全10个错误类别、构造/继承/实际动态catch身份不变。
import sqlite3

for name, cls in [
    ("Warning", sqlite3.Warning), ("Error", sqlite3.Error),
    ("InterfaceError", sqlite3.InterfaceError), ("DatabaseError", sqlite3.DatabaseError),
    ("DataError", sqlite3.DataError), ("OperationalError", sqlite3.OperationalError),
    ("IntegrityError", sqlite3.IntegrityError), ("InternalError", sqlite3.InternalError),
    ("ProgrammingError", sqlite3.ProgrammingError), ("NotSupportedError", sqlite3.NotSupportedError),
]:
    e = cls("marker")
    print(name, type(e) is cls, isinstance(e, cls), isinstance(e, sqlite3.Error),
          isinstance(e, sqlite3.DatabaseError), isinstance(e, Exception))
    try:
        raise e
    except sqlite3.DatabaseError as caught:
        print("database", caught is e)
    except sqlite3.Error as caught:
        print("error", caught is e)
    except Exception as caught:
        print("exception", caught is e)

db = sqlite3.connect(":memory:")
db.execute("create table records(value unique)")
db.execute("insert into records values (7)")
db.commit()
try:
    db.execute("insert into records values (7)")
except sqlite3.IntegrityError as error:
    print(type(error) is sqlite3.IntegrityError, isinstance(error, sqlite3.DatabaseError), db.in_transaction)
db.rollback()
try:
    db.execute("select * from missing")
except sqlite3.OperationalError as error:
    print(type(error) is sqlite3.OperationalError, isinstance(error, sqlite3.Error))
print(db.execute("select value from records").fetchall())
db.close()
