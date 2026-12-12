"""Compliance-drift replay: governance response model, control evaluation, detection strategies.

Ground truth comes from the payload binding (which attributes hold personal data) and from the
governance response model (which metadata was supplied, when, and whether it was correct).

Controls and their objects
  C1 attribute has a classification label          C4 personal-data table has a retention period
  C2 personal-data attribute is flagged as such    C5 personal-data table has a permitted region
  C3 personal-data attribute has a purpose         C6 table has an owner / attribute is catalogued /
                                                      no catalogue entry for a removed object
"""
import random, collections
from ddl import diff as _diff
from recogniser import ENTITIES, pick_entity, attr_name, lex_any, lex_id, lex_kinds

P_PERSONAL, MISLABEL, P_EMPTY = 0.20, 0.10, 0.30   # P_PERSONAL: share of tables bound to a person entity
DAY = 86400.0
A_CTRL, T_CTRL = ("C1", "C2", "C3", "C6"), ("C4", "C5", "C6")
_DC = {}


def diff(a, b):
    k = (id(a), id(b))          # valid only while one project's history is alive; cleared per project
    if k not in _DC:
        _DC[k] = _diff(a, b)
    return _DC[k]


class Attr:
    pass


class Tab:
    pass


def run(history, recog, q, naming, seed, method, variant="combined", p_personal=P_PERSONAL, mislabel=MISLABEL, table_mislabel=False, p_empty=P_EMPTY, max_lag=2):
    """method: none | release | cal<days> | structural.  variant (recogniser): context | combined | name | value."""
    rng = random.Random(seed)
    times = [float(t) for t, _ in history]
    T = len(history)
    cal = float(method[3:]) * DAY if method.startswith("cal") else None
    tabs, attrs = {}, {}            # name -> Tab ; (table, attr) -> Attr
    post = set()                    # ids of attributes created after the first release
    scope_t = set()                 # tables created or affected after the first release
    stale = {}                      # sid -> [clear_at, cls]: catalogue entries of removed objects
    open_ep, episodes = {}, []
    fp_seen = set()
    rep, counts, conf = collections.Counter(), collections.Counter(), collections.Counter()
    uid = [0]

    def draw_response(t):
        u, lag = rng.random(), rng.randrange(max_lag + 1)
        return (t + lag) if u < q else None

    def mk_attr(tn, an, cat, t, cls, carry=None, gov_at=None):
        a = Attr(); uid[0] += 1
        tb = tabs[tn]
        a.id = ("a", uid[0]); a.table = tn; a.cls = cls; a.cleared = False; a.seen = False
        r2, r3 = rng.random(), rng.randrange(10 ** 6)        # drawn always: common random numbers
        if carry is None:
            k = tb.made; tb.made += 1
            a.col = tb.order[k % len(tb.order)]; wrap = k // len(tb.order)
            a.vk = r3
            a.data_from = t + (1 if (t > 0 and r2 < p_empty) else 0)
            a.name = attr_name(a.col, naming, uid[0], wrap)
        else:
            a.col, a.vk, a.data_from, a.name = carry.col, carry.vk, carry.data_from, carry.name
        a.ent = tb.entity
        a.personal = ENTITIES[a.ent][0] == "person"            # every attribute of a person table is personal data
        a.gov_ok = rng.random() >= mislabel
        if table_mislabel and cls in ("TB", "RN") and gov_at is tb.gov_at and tb.cls == cls:
            a.gov_ok = tb.gov_ok                 # sensitivity: a new table is labelled right or wrong as a whole
        if t == 0:
            a.label, a.declared, a.purpose, a.cat, a.gov_at = True, a.personal, a.personal, True, None
        else:
            a.label = a.declared = a.purpose = a.cat = False
            a.gov_at = gov_at
            post.add(a.id); scope_t.add(tn)
        attrs[(tn, an)] = a
        tb.attrs.add(an)
        if a.personal and t > 0:
            tb.trig = cls
        return a

    def mk_tab(tn, t, cls, carry=None):
        tb = Tab(); tb.id = ("t", tn); tb.name = tn; tb.attrs = set(); tb.cls = cls; tb.trig = cls
        u, v, sh = rng.random(), rng.random(), rng.randrange(10 ** 6)
        tb.gov_ok = random.Random(sh + 1).random() >= mislabel
        if carry is None:
            tb.entity = pick_entity(u, v, p_personal)
            cols = list(ENTITIES[tb.entity][2])
            key, rest = (cols[:1], cols[1:]) if ENTITIES[tb.entity][0] != "ref" else ([], cols)
            random.Random(sh).shuffle(rest)
            tb.order = key + rest; tb.made = 0               # the entity key is always the first attribute
        else:
            tb.entity, tb.order, tb.made = carry.entity, carry.order, carry.made
        gov = t == 0
        tb.owner = tb.retention = tb.region = gov
        tb.gov_at = None if gov else draw_response(t)
        if not gov: scope_t.add(tn)
        tabs[tn] = tb
        return tb

    def tab_attrs(tb):
        return [attrs[(tb.name, n)] for n in tb.attrs]

    def govern_attr(a, correct):
        """The ordinary governance step for one attribute (label, flag, purpose, catalogue)."""
        a.label = a.cat = True
        a.declared = a.personal and correct
        a.purpose = a.declared
        a.gov_at = None
        if a.declared:
            tb = tabs[a.table]; tb.retention = tb.region = True

    def truth(c, o):
        if isinstance(o, Attr):
            if c == "C1": return not o.label
            if c == "C2": return o.personal and not o.declared
            if c == "C3": return o.personal and not o.purpose
            return not o.cat
        if c == "C6": return not o.owner
        hp = any(a.personal for a in tab_attrs(o))
        return hp and not (o.retention if c == "C4" else o.region)

    ctx = {}

    def evidence(a, t):
        """(identifier-grade?, corroborating kinds, is a person-name column?) from names and, once data exists, values."""
        vk = recog.value(a.ent, a.col, a.vk) if t >= a.data_from else None
        return (vk in ("ssn", "doc") or lex_id(a.name)), ({vk} - {None, "ssn", "doc", "addr"}) | (lex_kinds(a.name) - {"addr"})

    def person_like(tb, t):
        """Table-context rule: identifier evidence, a date of birth, two person-name columns, or an already flagged attribute."""
        if tb.name not in ctx:
            names_seen, res = 0, False
            for a in tab_attrs(tb):
                if a.declared: res = True; break
                if a.cleared: continue
                idg, kinds = evidence(a, t)
                if idg or "dob" in kinds: res = True; break
                names_seen += "pname" in kinds
                if names_seen >= 2: res = True; break
            ctx[tb.name] = res
        return ctx[tb.name]

    def rec(a, t):
        if a.cleared: return False
        if variant == "context":
            return person_like(tabs[a.table], t)
        nm = variant in ("combined", "name") and lex_any(a.name)
        vl = variant in ("combined", "value") and t >= a.data_from and recog.value(a.ent, a.col, a.vk) is not None
        return nm or vl

    def check(c, o, t):
        if isinstance(o, Attr):
            if c == "C2": return rec(o, t) and not o.declared
            if c == "C3": return (o.declared or rec(o, t)) and not o.purpose
            return truth(c, o)
        if c == "C6": return truth(c, o)
        seen = any(a.declared or rec(a, t) for a in tab_attrs(o))
        return seen and not (o.retention if c == "C4" else o.region)

    def live_scope():
        for a in attrs.values():
            if a.id in post: yield a
        for tn in list(scope_t):
            if tn in tabs: yield tabs[tn]
            else: scope_t.discard(tn)

    def close(key, when, how):
        ep = open_ep.pop(key, None)
        if ep is not None:
            ep["end"] = when; ep["how"] = how; episodes.append(ep)

    def sync(t, when, how):
        alive = set()
        for o in live_scope():
            isa = isinstance(o, Attr)
            for c in (A_CTRL if isa else T_CTRL):
                key = (c, o.id); alive.add(key)
                v = truth(c, o)
                if v and key not in open_ep:
                    cls = o.cls if (isa or c == "C6") else o.trig
                    open_ep[key] = {"ctrl": c, "start": when, "si": t, "cls": cls}
                elif not v and key in open_ep:
                    close(key, when, how)
        for key in list(open_ep):
            if key[1][0] != "s" and key not in alive:
                close(key, when, "removed")

    def evaluate(t, when):
        scope = list(live_scope())
        ctx.clear()
        if method == "release":                 # recogniser verdict at the release that created the attribute
            for o in scope:
                if isinstance(o, Attr) and not o.seen:
                    o.seen = True; pred = rec(o, t)
                    conf[("t" if pred == o.personal else "f") + ("p" if pred else "n")] += 1
        for phase in (Attr, Tab):   # attributes first, so table-level controls see corrected flags
            for o in scope:
                if not isinstance(o, phase): continue
                hit = []
                for c in (A_CTRL if phase is Attr else T_CTRL):
                    if not check(c, o, t): continue
                    if truth(c, o):
                        rep[(c, "tp")] += 1; hit.append(c)
                    elif (c, o.id) not in fp_seen:
                        rep[(c, "fp")] += 1; fp_seen.add((c, o.id))
                if phase is Attr:
                    if "C2" in hit or "C3" in hit:      # recogniser evidence is shown to the reviewer
                        o.label = o.declared = o.purpose = True; o.gov_at = None
                    elif "C1" in hit:                   # ordinary labelling step, subject to mislabelling
                        o.label = True; o.declared = o.personal and o.gov_ok; o.purpose = o.declared; o.gov_at = None
                    if "C6" in hit: o.cat = True
                    if rec(o, t) and not o.personal:    # false alarm reviewed once and dismissed
                        o.cleared = True; ctx.pop(o.table, None)
                else:
                    if "C4" in hit: o.retention = True
                    if "C5" in hit: o.region = True
                    if "C6" in hit: o.owner = True; o.gov_at = None
        for sid in list(stale):     # catalogue-versus-schema comparison finds stale entries
            rep[("C6", "tp")] += 1; close(("C6", sid), when, "strategy"); del stale[sid]
        sync(t, when, "strategy")

    def structural(t, when, touched):
        """Schema-contract check: flags every changed object, which then gets the ordinary governance step."""
        for oid in touched:
            if oid[0] == "s":
                if oid in stale:
                    rep[("obj", "tp")] += 1; close(("C6", oid), when, "strategy"); del stale[oid]
                continue
            o = attrs.get(oid[1]) if oid[0] == "a" else tabs.get(oid[1])
            if o is None: continue
            had = any(truth(c, o) for c in (A_CTRL if oid[0] == "a" else T_CTRL))
            rep[("obj", "tp" if had else "fp")] += 1
            if oid[0] == "a": govern_attr(o, o.gov_ok)
            else: o.owner = True; o.gov_at = None
        sync(t, when, "strategy")

    def magnitude():
        la = list(attrs.values()); lt = list(tabs.values())
        pa = [a for a in la if a.personal]
        pt = [tb for tb in lt if any(a.personal for a in tab_attrs(tb))]
        parts = []
        for c, sc in (("C1", la), ("C2", pa), ("C3", pa), ("C4", pt), ("C5", pt), ("C6", la + lt)):
            if sc: parts.append(sum(truth(c, o) for o in sc) / len(sc))
        return sum(parts) / len(parts) if parts else 0.0

    def new_stale(t, cls, touched):
        uid[0] += 1; sid = ("s", uid[0])
        clear = draw_response(t)
        if clear != t:
            stale[sid] = [clear, cls]
            open_ep[("C6", sid)] = {"ctrl": "C6", "start": times[t], "si": t, "cls": cls}
            touched.append(sid)

    # ---- replay ----
    for tn, cols in history[0][1].items():
        mk_tab(tn, 0, "S0")
        for an, cat in cols.items(): mk_attr(tn, an, cat, 0, "S0")
        tb = tabs[tn]
        if any(a.personal for a in tab_attrs(tb)): tb.retention = tb.region = True
    series = [0.0]
    next_audit = times[0] + cal if cal else None
    for t in range(1, T):
        if cal and next_audit <= times[t]:           # calendar audit of the state left by release t-1
            evaluate(t - 1, next_audit)
            while next_audit <= times[t]: next_audit += cal
        old, new = history[t - 1][1], history[t][1]
        touched = []
        for cls, tn, an, ex in diff(old, new):
            counts[cls] += 1
            if cls in ("TB", "RN_T"):
                lab = "TB" if cls == "TB" else "RN"
                tb = mk_tab(tn, t, lab, tabs.get(ex) if cls == "RN_T" else None)
                counts["attrs_via_" + lab] += len(new[tn])
                for n2, cat in new[tn].items():
                    carry = attrs.get((ex, n2)) if cls == "RN_T" else None
                    mk_attr(tn, n2, cat, t, lab, carry, tb.gov_at)   # a new table is governed as a unit
                    touched.append(("a", (tn, n2)))
                touched.append(("t", tn))
            if cls in ("TD", "RN_T"):
                gone = tn if cls == "TD" else ex
                tb = tabs.pop(gone, None)
                if tb is not None:
                    for n2 in tb.attrs: attrs.pop((gone, n2), None)
                    new_stale(t, "TD" if cls == "TD" else "RN", touched)
            if cls in ("AI", "RN_A") and tn in tabs:
                lab = "AI" if cls == "AI" else "RN"
                carry = attrs.get((tn, ex)) if cls == "RN_A" else None
                mk_attr(tn, an, new[tn][an], t, lab, carry, draw_response(t))
                counts["attrs_via_" + lab] += 1
                touched.append(("a", (tn, an)))
            if cls in ("AE", "RN_A") and tn in tabs:
                gone = an if cls == "AE" else ex
                if attrs.pop((tn, gone), None) is not None:
                    tabs[tn].attrs.discard(gone)
                    new_stale(t, "AE" if cls == "AE" else "RN", touched)
        # governance responses that arrive at this release
        for o in list(live_scope()):
            if o.gov_at == t:
                if isinstance(o, Attr): govern_attr(o, o.gov_ok)
                else: o.owner = True; o.gov_at = None
        for sid in list(stale):
            if stale[sid][0] == t:
                close(("C6", sid), times[t], "governance"); del stale[sid]
        sync(t, times[t], "governance")
        if method == "release":
            evaluate(t, times[t])
        elif method == "structural":
            structural(t, times[t], touched)
        series.append(magnitude())
    residual = collections.Counter(ep["ctrl"] for ep in open_ep.values() if ep["si"] < T - 1)
    for key in list(open_ep):
        close(key, times[-1], "censored")
    out = []
    for ep in episodes:
        if ep["si"] >= T - 1:         # introduced in the final release: no observation window
            continue
        out.append((ep["ctrl"], ep["cls"], ep["how"], (ep["end"] - ep["start"]) / DAY))
    return out, rep, counts, series, residual, conf
