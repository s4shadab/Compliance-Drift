"""Harvest governance metadata histories from public Glean metrics files.
For each repository: every first-parent commit that touches a metrics file -> state of all metrics -> per-metric timeline."""
import subprocess, yaml, datetime, sys, os, csv, json, re
L = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
EXCL = re.compile(r"(^|/)(samples?|tests?|rlb-tests|examples?|fixtures?|docs?|benchmarks?|automation|demo)(/|$)", re.I)
def sh(args, cwd=None, inp=None, timeout=3000):
    return subprocess.run(args, cwd=cwd, input=inp, capture_output=True, timeout=timeout)
def parse(blob):
    try: d = yaml.load(blob, Loader=L)
    except Exception: return None
    if not isinstance(d, dict) or "glean/metrics" not in str(d.get("$schema", "")): return None
    out = {}
    for cat, ms in d.items():
        if cat.startswith("$") or cat == "no_lint" or not isinstance(ms, dict): continue
        for name, m in ms.items():
            if not (isinstance(m, dict) and "type" in m): continue
            e = m.get("expires"); kind, ed = "none", None
            if isinstance(e, datetime.datetime): e = e.date()
            if isinstance(e, datetime.date): kind, ed = "date", e.isoformat()
            elif isinstance(e, str):
                s = e.strip()
                if s == "never": kind = "never"
                elif s == "expired": kind = "expired"
                elif re.match(r"\d{4}-\d{2}-\d{2}", s): kind, ed = "date", s[:10]
                elif s.isdigit(): kind, ed = "version", s
                else: kind = "other"
            elif isinstance(e, int): kind, ed = "version", str(e)
            out[cat + "." + name] = (bool(m.get("data_sensitivity")), bool(m.get("data_reviews")), bool(m.get("notification_emails")),
                                     bool(m.get("bugs")), kind, ed, str(m.get("type")), bool(m.get("disabled", False)),
                                     ",".join(sorted(str(x) for x in (m.get("data_sensitivity") or []))) if isinstance(m.get("data_sensitivity"), list) else str(m.get("data_sensitivity") or ""))
    return out
def run(url, extra, outdir):
    name = url.rstrip("/").split("/")[-2] + "__" + url.rstrip("/").split("/")[-1]
    done = os.path.join(outdir, name + ".done")
    if os.path.exists(done): return
    rd = os.path.join("repos", name)
    if not os.path.exists(rd):
        r = sh(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", url + ".git", rd], timeout=1500)
        if r.returncode: print(name, "clone failed", r.stderr[-200:], flush=True); return
    specs = ["*metrics.yaml", "*metrics.yml", ":(glob)**/Glean/probes/*.yaml", ":(glob)**/glean/**/*.yaml", ":(glob)**/registry/*metrics*.yaml"] + list(extra)
    log = sh(["git", "log", "--first-parent", "--reverse", "--raw", "--no-abbrev", "--no-renames", "--format=@%H %ct", "--"] + specs, cwd=rd).stdout.decode("utf-8", "replace")
    commits = []; cur = None
    for line in log.splitlines():
        if line.startswith("@"): cur = [line[1:].split()[0], int(line.split()[1]), []]; commits.append(cur)
        elif line.startswith(":") and cur is not None:
            meta, path = line.split("\t", 1); f = meta.split()
            if EXCL.search(path) or (name == "mozilla__glean_parser" and not path.startswith("server_telemetry/")): continue
            cur[2].append((path, f[3], f[4]))
    oids = sorted({o for c in commits for p, o, s in c[2] if s != "D" and set(o) != {"0"}})
    if not oids: print(name, "no metrics files", flush=True); open(done, "w").close(); return
    for i in range(0, len(oids), 2000):
        sh(["git", "-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "origin", "--no-tags", "--no-write-fetch-head", "--filter=blob:none", "--stdin"], cwd=rd, inp=("\n".join(oids[i:i+2000]) + "\n").encode())
    cache = {}
    def get(o):
        if o not in cache: cache[o] = parse(sh(["git", "cat-file", "blob", o], cwd=rd).stdout)
        return cache[o]
    files = {}; M = {}; series = []; tprev = None; clock = 0
    def close(k, t):
        m = M[k]
        if m["alive"]:
            dt = (t - m["t_state"]) / 86400.0
            if not m["cur"][0]: m["uncls_days"] += dt
            if m["cur"][4] == "date" and m["cur"][5]:
                try:
                    ex = datetime.datetime.fromisoformat(m["cur"][5]).replace(tzinfo=datetime.timezone.utc).timestamp()
                    a = max(m["t_state"], ex)
                    if t > a: m["exp_days"] += (t - a) / 86400.0; m["ever_exp"] = True
                except Exception: pass
            if m["cur"][4] == "expired": m["exp_days"] += dt; m["ever_exp"] = True
            m["alive_days"] += dt; m["t_state"] = t
    for h, t, changes in commits:
        clock = max(clock, t); t = clock; touched = False
        for path, o, s in changes:
            if s == "D" or set(o) == {"0"}:
                if path in files: del files[path]; touched = True
            else:
                p = get(o)
                if p is not None: files[path] = (o, p); touched = True
                elif path in files: del files[path]; touched = True
        if not touched: continue
        state = {}
        for path, (o, p) in files.items():
            for k, v in p.items(): state[k] = (v, path)
        for k in list(M):
            close(k, t)
            if M[k]["alive"] and k not in state: M[k]["alive"] = False; M[k]["t_removed"] = t
        for k, (v, path) in state.items():
            m = M.get(k)
            if m is None:
                m = M[k] = dict(path=path, type=v[6], t_first=t, first=v, cur=v, alive=True, t_state=t, t_removed=None, t_sens=t if v[0] else None, t_rev=t if v[1] else None,
                                t_own=t if v[2] else None, uncls_days=0.0, exp_days=0.0, alive_days=0.0, ever_exp=False, n_exp_change=0, revived=0, n_sens_change=0, sens_first="")
            else:
                if not m["alive"]: m["alive"] = True; m["t_state"] = t; m["revived"] += 1; m["t_removed"] = None
                if v[0] and m["cur"][0] and v[8] != m["cur"][8]: m["n_sens_change"] += 1
                if v[0] and m["t_sens"] is None: m["t_sens"] = t
                if v[1] and m["t_rev"] is None: m["t_rev"] = t
                if v[2] and m["t_own"] is None: m["t_own"] = t
                if (v[4], v[5]) != (m["cur"][4], m["cur"][5]): m["n_exp_change"] += 1
                m["cur"] = v
        today = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date().isoformat()
        n = len(state); nocls = sum(1 for v, _ in state.values() if not v[0]); norev = sum(1 for v, _ in state.values() if not v[1]); noown = sum(1 for v, _ in state.values() if not v[2])
        expd = sum(1 for v, _ in state.values() if (v[4] == "date" and v[5] and v[5] < today) or v[4] == "expired")
        series.append((name, h, t, today, len(files), n, nocls, expd, norev, noown))
    for k in M: close(k, clock)
    with open(os.path.join(outdir, name + "_metrics.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow("repo metric path type t_first t_removed alive sens0 rev0 own0 bugs0 exp_kind0 exp0 t_sens t_rev t_own uncls_days exp_days alive_days ever_exp n_exp_change revived exp_kind_last exp_last t_end n_sens_change sens_last".split())
        for k, m in M.items():
            v = m["first"]; w.writerow([name, k, m["path"], m["type"], m["t_first"], m["t_removed"] or "", int(m["alive"]), int(v[0]), int(v[1]), int(v[2]), int(v[3]), v[4], v[5] or "", m["t_sens"] or "", m["t_rev"] or "", m["t_own"] or "",
                                       round(m["uncls_days"], 2), round(m["exp_days"], 2), round(m["alive_days"], 2), int(m["ever_exp"]), m["n_exp_change"], m["revived"], m["cur"][4], m["cur"][5] or "", clock, m["n_sens_change"], m["cur"][8]])
    with open(os.path.join(outdir, name + "_series.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow("repo commit t date files metrics nocls expired norev noown".split()); w.writerows(series)
    open(done, "w").close(); print(name, "ok: versions", len(series), "metrics", len(M), "blobs", len(oids), flush=True)
if __name__ == "__main__":
    os.makedirs("repos", exist_ok=True); os.makedirs("tables", exist_ok=True)
    d = yaml.safe_load(open("repos.yaml")); by = {}
    for a in d.get("applications", []) + d.get("libraries", []):
        if a.get("url") and a.get("metrics_files"): by.setdefault(a["url"].rstrip("/"), set()).update(a["metrics_files"])
    for u in ["https://github.com/mozilla-mobile/fenix", "https://github.com/mozilla-mobile/focus-android", "https://github.com/mozilla-mobile/focus-ios", "https://github.com/mozilla-mobile/android-components", "https://github.com/mozilla/bedrock", "https://github.com/mozilla/glean-dictionary"]: by.setdefault(u, set())
    skip = ("mozilla-firefox/firefox", "enterprise-firefox", "thunderbird-desktop", "mozilla-extensions/firefox-translations")
    for u, paths in sorted(by.items()):
        if any(s in u for s in skip): continue
        try: run(u, sorted(paths), "tables")
        except Exception as e: print(u, "ERROR", repr(e)[:200], flush=True)
    print("ALLDONE", flush=True)
