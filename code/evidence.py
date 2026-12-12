"""Evidence log: hash-chained decision records with a Merkle commitment (RFC 6962 style hashing).
Usage: python3 evidence.py <out_csv>"""
import hashlib, json, random, statistics, sys, time

H = lambda b: hashlib.sha256(b).digest()
leaf = lambda rec: H(b"\x00" + rec)
node = lambda l, r: H(b"\x01" + l + r)


def record(i):
    return {"release": i // 50, "control": "C%d" % (1 + i % 6), "object": "tbl_%d.col_%d" % (i % 997, i % 31),
            "outcome": "violation" if i % 7 == 0 else "pass", "evidence": hashlib.sha256(b"in%d" % i).hexdigest(),
            "policy": "9f2c41d0a7be", "ts": 1700000000 + i}


canon = lambda d: json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


def build_levels(leaves):
    levels = [leaves]
    while len(levels[-1]) > 1:
        cur, nxt = levels[-1], []
        for i in range(0, len(cur) - 1, 2):
            nxt.append(node(cur[i], cur[i + 1]))
        if len(cur) % 2:
            nxt.append(cur[-1])          # odd node is promoted unchanged
        levels.append(nxt)
    return levels


def proof(levels, idx):
    path = []
    for lv in levels[:-1]:
        sib = idx ^ 1
        if sib < len(lv):
            path.append((idx & 1, lv[sib]))
        idx >>= 1
    return path


def verify(rec, path, root):
    h = leaf(rec)
    for is_right, sib in path:
        h = node(sib, h) if is_right else node(h, sib)
    return h == root


def chain(recs):
    h, out = b"\x00" * 32, []
    for r in recs:
        h = H(h + r); out.append(h)
    return out


def commit(recs):
    return chain(recs)[-1], build_levels([leaf(r) for r in recs])[-1][0]


def bench(n, reps=5):
    res = []
    for _ in range(reps):
        t0 = time.perf_counter_ns(); dicts = [record(i) for i in range(n)]
        t1 = time.perf_counter_ns(); recs = [canon(d) for d in dicts]
        t2 = time.perf_counter_ns(); ch = chain(recs); leaves = [leaf(r) for r in recs]
        t3 = time.perf_counter_ns(); levels = build_levels(leaves)
        t4 = time.perf_counter_ns()
        rng = random.Random(1); idx = [rng.randrange(n) for _ in range(1000)]
        proofs = [proof(levels, i) for i in idx]
        t5 = time.perf_counter_ns(); ok = all(verify(recs[i], p, levels[-1][0]) for i, p in zip(idx, proofs))
        t6 = time.perf_counter_ns(); assert ok
        res.append(((t2 - t1) / n, (t3 - t2) / n, (t4 - t3) / n, (t4 - t0) / n, (t6 - t5) / 1000,
                    statistics.mean(32 * len(p) + (len(p) + 7) // 8 for p in proofs),
                    statistics.mean(len(r) for r in recs) + 32, n / ((t4 - t0) / 1e9)))
    return [statistics.median(c) for c in zip(*res)]


def tamper(n=10000, trials=1000):
    recs = [canon(record(i)) for i in range(n)]
    trusted = commit(recs)
    rng = random.Random(3); out = {}
    for kind in ("modify", "delete", "insert", "reorder"):
        hit = 0
        for _ in range(trials):
            r = list(recs); i = rng.randrange(n - 1)
            if kind == "modify":
                d = json.loads(r[i]); d["outcome"] = "pass" if d["outcome"] == "violation" else "violation"; r[i] = canon(d)
            elif kind == "delete": del r[i]
            elif kind == "insert": r.insert(i, canon(record(n + i)))
            else: r[i], r[i + 1] = r[i + 1], r[i]
            hit += commit(r) != trusted
        out[kind] = hit / trials
    return out


if __name__ == "__main__":
    rows = [("decisions", "canon_us", "hash_us", "merkle_us", "total_us", "verify_us", "proof_bytes", "bytes_per_decision", "decisions_per_s")]
    for n in (10 ** 3, 10 ** 4, 10 ** 5, 10 ** 6):
        b = bench(n, 5 if n < 10 ** 6 else 3)
        rows.append((n,) + tuple(round(x / 1000 if i < 5 else x, 3) for i, x in enumerate(b)))
        print(rows[-1], flush=True)
    t = tamper(); print(t)
    with open(sys.argv[1], "w") as f:
        for r in rows: f.write(",".join(map(str, r)) + "\n")
        f.write("tamper," + ",".join("%s=%.3f" % kv for kv in t.items()) + "\n")
