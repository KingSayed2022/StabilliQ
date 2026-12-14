"""SQLite storage: master rows and saved studies are kept as JSON."""
import json, sqlite3, sys
from pathlib import Path

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
con = sqlite3.connect(BASE / "stability.db")
con.execute("CREATE TABLE IF NOT EXISTS rec(id INTEGER PRIMARY KEY, kind TEXT, data TEXT)")

def rows(kind):
    return [json.loads(d) for (d,) in con.execute("SELECT data FROM rec WHERE kind=? ORDER BY id", (kind,))]

def replace(kind, items):
    with con:
        con.execute("DELETE FROM rec WHERE kind=?", (kind,))
        con.executemany("INSERT INTO rec(kind,data) VALUES(?,?)", [(kind, json.dumps(i)) for i in items])

def add(kind, item):
    with con:
        con.execute("INSERT INTO rec(kind,data) VALUES(?,?)", (kind, json.dumps(item)))
