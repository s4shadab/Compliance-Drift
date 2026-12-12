"""DDL parsing and schema-diff for the schema-history replay."""
import os, re

SKIP = re.compile(r"^(primary|key|unique|constraint|foreign|index|check|fulltext|spatial|period|exclude|like)\b", re.I)
CT = re.compile(r"create\s+(?:temporary\s+|temp\s+|unlogged\s+)?table\s+(?:if\s+not\s+exists\s+)?([`\"\[\]\w\.\$\{\}:#%@-]+)\s*\(", re.I)


def _strip_comments(sql):
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return "\n".join(l for l in sql.split("\n") if not re.match(r"\s*(--|#)", l))


def _clean(name):
    return name.strip('`"[]').split(".")[-1].strip('`"[]').lower()


def _split_top(body):
    parts, depth, cur, q = [], 0, [], None
    for ch in body:
        if q:
            cur.append(ch)
            if ch == q:
                q = None
            continue
        if ch in "'\"`":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch in ",\n" and depth == 0:  # newline split tolerates missing commas
            parts.append("".join(cur)); cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def type_cat(t):
    t = t.lower()
    if re.search(r"int|decimal|float|double|numeric|real|bit|bool|serial|number|money", t):
        return "num"
    if re.search(r"date|time|year", t):
        return "date"
    if re.search(r"char|text|string|clob|uuid|json|enum|set|citext|name", t):
        return "text"
    return "num"


def parse_sql(path):
    """Return {table: {attr: type_category}} for one schema version."""
    try:
        sql = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return {}
    sql = _strip_comments(sql)
    out = {}
    for m in CT.finditer(sql):
        i, depth = m.end(), 1
        while i < len(sql) and depth:
            depth += sql[i] == "("
            depth -= sql[i] == ")"
            i += 1
        body = sql[m.end(): i - 1]
        cols = {}
        for part in _split_top(body):
            if SKIP.match(part):
                continue
            toks = part.split()
            if len(toks) < 2:
                continue
            col = _clean(toks[0])
            if not re.match(r"^[\w\$ -]+$", col):
                continue
            cols[col] = type_cat(toks[1])
        if cols:
            out[_clean(m.group(1))] = cols
    return out


def load_history(pdir):
    sdir = os.path.join(pdir, "schemata")
    files = sorted((f for f in os.listdir(sdir) if f.endswith(".sql") and f[:-4].isdigit()), key=lambda f: int(f[:-4]))
    return [(int(f[:-4]), parse_sql(os.path.join(sdir, f))) for f in files]


def diff(old, new):
    """Classify changes between two versions.
    Returns list of (cls, table, attr, extra); cls in TB, TD, AI, AE, TC, RN_T, RN_A."""
    ev = []
    born = [t for t in new if t not in old]
    dead = [t for t in old if t not in new]
    # inferred table rename: identical attribute set (>=2 attributes), unambiguous
    ren = {}
    for d in list(dead):
        cand = [b for b in born if len(old[d]) >= 2 and set(new[b]) == set(old[d])]
        if len(cand) == 1:
            ren[d] = cand[0]; dead.remove(d); born.remove(cand[0])
    for d, b in ren.items():
        ev.append(("RN_T", b, None, d))
    for t in born:
        ev.append(("TB", t, None, None))
    for t in dead:
        ev.append(("TD", t, None, None))
    for t in new:
        if t not in old:
            continue
        add = [a for a in new[t] if a not in old[t]]
        rem = [a for a in old[t] if a not in new[t]]
        # inferred attribute rename: exactly one in, one out, same type category
        if len(add) == 1 and len(rem) == 1 and new[t][add[0]] == old[t][rem[0]]:
            ev.append(("RN_A", t, add[0], rem[0])); add, rem = [], []
        for a in add:
            ev.append(("AI", t, a, None))
        for a in rem:
            ev.append(("AE", t, a, None))
        for a in new[t]:
            if a in old[t] and new[t][a] != old[t][a]:
                ev.append(("TC", t, a, None))
    return ev
