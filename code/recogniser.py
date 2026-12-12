"""Run 2: entity-coherent payloads (each table is one Synthea entity) and graded evidence for the recogniser."""
import csv, os, re, random

# entity -> (group, csv file, columns). The first column of a person entity is its key.
ENTITIES = {
    "patient": ("person", "patients", ["Id", "BIRTHDATE", "SSN", "DRIVERS", "PASSPORT", "PREFIX", "FIRST", "LAST", "MAIDEN",
                                       "MARITAL", "RACE", "ETHNICITY", "GENDER", "BIRTHPLACE", "ADDRESS", "CITY", "STATE",
                                       "COUNTY", "ZIP", "LAT", "LON", "HEALTHCARE_EXPENSES", "HEALTHCARE_COVERAGE", "INCOME"]),
    "provider": ("person", "providers", ["Id", "NAME", "GENDER", "SPECIALITY", "ADDRESS", "CITY", "STATE", "ZIP", "LAT", "LON", "ENCOUNTERS"]),
    "organization": ("org", "organizations", ["Id", "NAME", "ADDRESS", "CITY", "STATE", "ZIP", "LAT", "LON", "PHONE", "REVENUE", "UTILIZATION"]),
    "payer": ("org", "payers", ["Id", "NAME", "OWNERSHIP", "AMOUNT_COVERED", "REVENUE", "COVERED_ENCOUNTERS", "UNIQUE_CUSTOMERS", "MEMBER_MONTHS"]),
    "condition_ref": ("ref", "conditions", ["CODE", "DESCRIPTION", "START"]),
    "medication_ref": ("ref", "medications", ["CODE", "DESCRIPTION", "BASE_COST", "START"]),
    "observation_ref": ("ref", "observations", ["CODE", "DESCRIPTION", "UNITS", "TYPE", "VALUE"]),
    "encounter_ref": ("ref", "encounters", ["ENCOUNTERCLASS", "CODE", "DESCRIPTION", "BASE_ENCOUNTER_COST", "START"]),
    "careplan_ref": ("ref", "careplans", ["CODE", "DESCRIPTION", "START", "STOP", "REASONDESCRIPTION"]),
}
GROUPS = {"person": [("patient", 0.7), ("provider", 0.3)], "org": [("organization", 0.7), ("payer", 0.3)],
          "ref": [(e, 0.2) for e in ("condition_ref", "medication_ref", "observation_ref", "encounter_ref", "careplan_ref")]}
P_ORG = 0.2

# lexicon fixed in run 1 (not edited after seeing results); graded here for the context rule
LEXICON = {"ssn", "social", "security", "passport", "license", "licence", "driver", "drivers", "firstname",
           "lastname", "first", "last", "surname", "maiden", "name", "fname", "lname", "birth", "birthdate",
           "dob", "address", "addr", "street", "patient", "person", "national", "identity"}
LEX_ID = {"ssn", "social", "passport", "license", "licence", "driver", "drivers", "national", "identity", "patient", "person"}
LEX_KIND = {**{k: "pname" for k in ("firstname", "lastname", "first", "last", "surname", "maiden", "fname", "lname")},
            **{k: "dob" for k in ("birth", "birthdate", "dob")}, **{k: "addr" for k in ("address", "addr", "street")}}
N_SAMPLES, SAMPLE_SIZE = 200, 30


def pick_entity(u, v, p_person):
    grp = "person" if u < p_person else ("org" if u < p_person + P_ORG else "ref")
    acc = 0.0
    for e, w in GROUPS[grp]:
        acc += w
        if v < acc: return e
    return GROUPS[grp][-1][0]


def abbreviate(col):
    c = col.lower()
    if len(c) <= 4: return c
    return (c[0] + re.sub(r"[aeiou_]", "", c[1:]))[:4]


def attr_name(col, naming, k, wrap):
    if naming == "opaque": return "c%d" % k
    base = col.lower() if naming == "informative" else abbreviate(col)
    return base + ("_%d" % (wrap + 1) if wrap else "")


def tokens(name):
    return [re.sub(r"\d+", "", t) for t in re.split(r"[_\W]+", name.lower())]


def lex_any(name):
    return any(t in LEXICON for t in tokens(name))


def lex_id(name):
    return any(t in LEX_ID for t in tokens(name))


def lex_kinds(name):
    return {LEX_KIND[t] for t in tokens(name) if t in LEX_KIND}


def _load_census():
    import names
    d = os.path.dirname(names.__file__)
    s = set()
    for f in ("dist.all.last", "dist.female.first", "dist.male.first"):
        for line in open(os.path.join(d, f)):
            s.add(line.split()[0].lower())
    return s


RE_SSN = re.compile(r"^\d{3}-\d{2}-\d{4}$")
RE_DOC = re.compile(r"^[A-Z]\d{7,9}[A-Z]?$")
RE_ADDR = re.compile(r"^\d+ [A-Za-z']+( [A-Za-z'\.]+)+")
RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_name(v, census):
    toks = [re.sub(r"\d+$", "", t).lower() for t in v.split()]   # Synthea appends digits to person names
    return 1 <= len(toks) <= 3 and all(t in census for t in toks)


def value_kind(vals, census):
    """Generic value rules (same thresholds as run 1). Returns ssn | doc | addr | pname | dob | None."""
    vals = [v for v in vals if v]
    if not vals: return None
    n = len(vals)
    if sum(bool(RE_SSN.match(v)) for v in vals) / n >= 0.8: return "ssn"
    if sum(bool(RE_DOC.match(v)) for v in vals) / n >= 0.8: return "doc"
    if sum(bool(RE_ADDR.match(v)) for v in vals) / n >= 0.8: return "addr"
    # person names are high-cardinality: a column of few repeated values (state, gender) is not a name column
    if sum(_is_name(v, census) for v in vals) / n >= 0.5 and len(set(vals)) / n >= 0.5: return "pname"
    if sum(bool(RE_DATE.match(v)) for v in vals) / n >= 0.95:
        yrs = sorted(int(v[:4]) for v in vals)
        return "dob" if sum(y <= yrs[-1] - 40 for y in yrs) / len(yrs) >= 0.25 else None
    return None


class Recogniser:
    def __init__(self, csv_dir, seed=7):
        census = _load_census()
        rng = random.Random(seed)
        self.kind = {}
        for ent, (_, fn, cols) in ENTITIES.items():
            path = os.path.join(csv_dir, fn + ".csv")
            if os.path.exists(path):
                fh = open(path, encoding="utf-8", newline="")
            else:                                   # large files are shipped gzip-compressed
                import gzip
                fh = gzip.open(path + ".gz", "rt", encoding="utf-8", newline="")
            rows = list(csv.DictReader(fh)); fh.close()
            assert all(c in rows[0] for c in cols), (ent, [c for c in cols if c not in rows[0]])
            rows = rows[len(rows) // 4:]            # first quarter is a development split, never used here
            for c in cols:
                vals = [r[c] for r in rows if r[c]]
                self.kind[(ent, c)] = [value_kind(rng.sample(vals, min(SAMPLE_SIZE, len(vals))), census) if vals else None
                                       for _ in range(N_SAMPLES)]

    def value(self, ent, col, k):
        return self.kind[(ent, col)][k % N_SAMPLES]
