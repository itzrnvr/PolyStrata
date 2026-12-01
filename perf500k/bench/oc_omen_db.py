import sqlite3, re, datetime
p = r'C:\Users\babys\AppData\Local\Packages\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\LocalCache\Local\HPOmenServices\omen_ms.db'
con = sqlite3.connect('file:' + p.replace('\\', '/') + '?mode=ro', uri=True)
cur = con.cursor()
tabs = [r[0] for r in cur.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall()]
print('TABLES', len(tabs), tabs[:40])
def short(v):
    s = repr(v)
    return s if len(s) <= 70 else s[:70] + '..'
for name in tabs[:14]:
    try:
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{name}")').fetchall()]
        n = cur.execute(f'select count(*) from "{name}"').fetchone()[0]
        print(f'--- {name}: {n} rows; cols={cols[:22]}')
        for q in ('order by rowid asc limit 1', 'order by rowid desc limit 1'):
            r = cur.execute(f'select * from "{name}" {q}').fetchone()
            if r: print('   ', ' | '.join(short(x) for x in r[:14]))
        tcol = next((c for c in cols if re.search(r'time|ts$|_ts|date|stamp|tick', c, re.I)), None)
        if tcol and n:
            print('    time col', tcol, cur.execute(f'select min("{tcol}"), max("{tcol}") from "{name}"').fetchone())
    except Exception as e:
        print('   err', e)
