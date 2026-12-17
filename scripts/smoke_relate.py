"""Smoke test: verify every Relate API call the pipeline uses."""
import os, tempfile, relate
p = os.path.join(tempfile.mkdtemp(), "smoke.rl")
with relate.connect(p) as c:
    c.execute("CREATE CONSTRAINT s_key IF NOT EXISTS FOR (s:State) REQUIRE s.key IS UNIQUE")
    rows = [{"k": "a", "n": 1}, {"k": "b", "n": 2}]
    c.execute("UNWIND $rows AS r MERGE (s:State {key: r.k}) ON CREATE SET s.n = r.n ON MATCH SET s.n = s.n + r.n", {"rows": rows})
    c.execute("UNWIND $rows AS r MERGE (s:State {key: r.k}) ON CREATE SET s.n = r.n ON MATCH SET s.n = s.n + r.n", {"rows": rows})
    c.execute("MATCH (a:State {key:'a'}),(b:State {key:'b'}) MERGE (a)-[e:NEXT {action:'view'}]->(b) SET e.n = 5")
    c.autocommit = False
    c.execute("CREATE (:Run {id:'r1'})"); c.commit(); c.autocommit = True
    print(c.execute("MATCH (s:State) RETURN s.key AS k, s.n AS n ORDER BY k").fetchall())
    print(c.execute("MATCH p=(a)-[e:NEXT]->(b) RETURN a.key AS a, e.action AS act, e.n AS n, b.key AS b").fetchall())
    print(c.execute("MATCH (s:State) RETURN [x IN collect(s.n) WHERE x > 1 | x*10] AS l, count(*) AS c").single().data())
    print(c.execute("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS c").fetchall())
with relate.connect(p, read_only=True) as r:
    print("ro:", r.execute("MATCH ()-[e]->() RETURN count(e) AS c").single()["c"])
    try: r.execute("CREATE (:X)"); print("ro write allowed?!")
    except relate.Error as e: print("ro write refused:", type(e).__name__)
print(os.path.getsize(p), "bytes")
