"""Put every attempted module in one category per formatter, and count the
comment defects of the modules each wrote: classify.py VERSUS

Categories, in order of precedence:
  error           the formatter failed and wrote nothing
  declined        it refused the module on purpose and left it as it was
  broken          the program it wrote differs from the input's, by its own
                  check or by the oracle
  not idempotent  formatting its output again changes it, or fails
  formatted       written, or already formatted, and passing every check

Writes VERSUS/results-tilia.json and VERSUS/results-fourmolu.json (one
record per module and a summary) and prints the tables. Given a second
directory, also writes there the summaries with the records of the modules
that did not simply come out formatted, and outcomes.tsv.gz, the category
of every module for both formatters.
"""
import collections, gzip, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (  # noqa: E402
    COMMENT_ONLY,
    fourmolu_failure,
    generic,
    pair_altered,
)

V = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGES = [l.strip() for l in open(f"{HERE}/../packages.txt") if l.strip()]
CATEGORIES = ["error", "declined", "broken", "not idempotent", "formatted"]
BULLET = re.compile(r"^    · (.*)$")
SECTION = re.compile(r"^  \[(.)\] ")
NAMED = re.compile(r"^(?:formatting|cannot parse|cannot read|cannot write|"
                   r"will not format|cannot tell what) (\S+?\.hs)\b")
DIFF = re.compile(r"^diff --git a/(\S+) b/")
PER_FILE = {0} | set(range(9, 30))
MAGIC = re.compile(r"\{-\s*(FOURMOLU|ORMOLU)_DISABLE\s*-\}")
CONDITIONAL = re.compile(r"^\s*#\s*(if|ifdef|ifndef)\b", re.M)


def bullets(text):
    out, section, cur = [], None, None
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            if cur:
                out.append((section, cur))
            section, cur = m.group(1), None
            continue
        m = BULLET.match(line)
        if m:
            if cur:
                out.append((section, cur))
            cur = m.group(1)
        elif cur is not None and line.startswith("      "):
            cur += " " + line.strip()
        else:
            if cur:
                out.append((section, cur))
            cur = None
    if cur:
        out.append((section, cur))
    return out


def read(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except FileNotFoundError:
        return ""


def oracle_cause(why):
    """The kind of difference the oracle found."""
    w = why.split("]: ", 1)[1] if why.startswith("in the configuration [") else why
    w = w.removeprefix("with macros expanded, ")
    if w.startswith("documentation only: "):
        return "documentation only: " + oracle_cause(w.removeprefix("documentation only: "))
    if w.startswith("the output does not parse"):
        return "the output does not parse"
    if w.startswith("the header's flags changed"):
        return "the header's flags changed"
    if w.startswith("the imports of"):
        return "the imports bring different names into scope"
    if w.startswith("the directive") or w.startswith("the output's conditionals"):
        return "the CPP directives changed"
    if "documentation comment" in w:
        return "a Haddock changed"
    return "the syntax tree changed: " + generic(w.split(" > ")[-1])


def oracle_verdicts(tool):
    out = {}
    d = f"{V}/oracle/{tool}"
    for pkg in PACKAGES:
        for line in read(f"{d}/{pkg}.jsonl").splitlines():
            v = json.loads(line)
            out[(pkg, v["file"])] = v
    for line in read(f"{d}-build.jsonl").splitlines():
        v = json.loads(line)
        key = (os.path.basename(v["pkg"]), v["file"])
        if key in out:
            out[key]["build"] = v["build"]
    return out


def broken_by_oracle(rec, v):
    """Mark a module the oracle found broken: how, and whether the build's
    own configuration is among those that changed."""
    why = v["program"]["why"]
    rec["category"], rec["cause"] = "broken", oracle_cause(why)
    rec["detail"] = why[:300]
    rec["broken_by"] = "oracle"
    rec["documentation_only"] = "documentation only: " in why
    rec["in_build"] = (v.get("build") or {}).get("verdict") != "same"


def comment_kinds(c):
    if not c or c.get("verdict") != "judged":
        return None
    lost, gained, altered = pair_altered(c["lost"], c["gained"])
    lost += c["lostCount"] - len(c["lost"])
    gained += c["gainedCount"] - len(c["gained"])
    return {"lost": lost, "gained": gained, "altered": altered,
            "reordered": c["reordered"]}


def classify_tilia(attempted, oracle):
    records = {}
    for pkg in PACKAGES:
        r = json.load(open(f"{V}/tilia/results/{pkg}.json"))
        written = {l.strip() for l in open(f"{V}/tilia/written/{pkg}.txt")
                   if l.strip()}
        said = {}
        for sec, item in bullets(read(f"{V}/tilia/logs/{pkg}.inplace")):
            m = NAMED.match(item)
            if m and m.group(1) not in said:
                said[m.group(1)] = (sec, item)
        second = {}
        check = read(f"{V}/tilia/logs/{pkg}.check")
        for line in check.splitlines():
            m = DIFF.match(line)
            if m:
                second.setdefault(m.group(1), "its output would be reformatted")
        for sec, item in bullets(check):
            m = NAMED.match(item)
            if m:
                second.setdefault(m.group(1), "the second pass: " + generic(item))
        for f in attempted[pkg]:
            rec = {"pkg": pkg, "file": f, "written": f in written}
            if f in written:
                v = oracle.get((pkg, f))
                rec["oracle"] = v
                p = (v or {}).get("program", {})
                if p.get("verdict") == "differs":
                    broken_by_oracle(rec, v)
                elif f in second:
                    rec["category"], rec["cause"] = "not idempotent", second[f]
                else:
                    rec["category"], rec["cause"] = "formatted", ""
                rec["comments"] = comment_kinds((v or {}).get("comments"))
            elif f in said:
                sec, item = said[f]
                rec["detail"] = item[:300]
                if item.startswith("will not format"):
                    rec["category"] = "declined"
                    rec["cause"] = generic(re.sub(r"^will not format \S+?: ", "", item))
                elif " changed the program: " in item:
                    why = item.split(" changed the program: ", 1)[1]
                    if COMMENT_ONLY.match(why):
                        rec["category"], rec["cause"] = "error", "its own comment check failed"
                    else:
                        rec["category"], rec["cause"] = "broken", "its own check: " + generic(why)
                elif " is not idempotent: " in item:
                    rec["category"], rec["cause"] = "not idempotent", "its own idempotence check"
                elif item.startswith("cannot parse"):
                    rec["category"], rec["cause"] = "error", "cannot parse: " + generic(item.split(": ", 1)[-1])
                else:
                    rec["category"], rec["cause"] = "error", generic(item)
            else:
                rec["category"] = "error"
                rec["cause"] = (f"the package's run failed (exit {r['inplace']})"
                                if r["inplace"] not in PER_FILE
                                else "not written and not reported")
            records[(pkg, f)] = rec
    return records


def fourmolu_message(pkg, i, kind):
    return read(f"{V}/fourmolu/logs/{pkg}/{i}.{kind}")


def classify_fourmolu(attempted, oracle):
    records = {}
    for pkg in PACKAGES:
        rows = {}
        for i, line in enumerate(read(f"{V}/fourmolu/results/{pkg}.tsv").splitlines()):
            f, code, check, written, usec = line.split("\t")
            rows[f] = (i, int(code), int(check), written == "1", int(usec))
        for f in attempted[pkg]:
            rec = {"pkg": pkg, "file": f}
            if f not in rows:
                rec.update(category="error", cause="not run", written=False)
                records[(pkg, f)] = rec
                continue
            i, code, check, written, usec = rows[f]
            rec["written"] = written
            rec["usec"] = usec
            if written:
                v = oracle.get((pkg, f))
                rec["oracle"] = v
                p = (v or {}).get("program", {})
                if p.get("verdict") == "differs":
                    broken_by_oracle(rec, v)
                elif check == 100:
                    rec["category"], rec["cause"] = "not idempotent", "its output would be reformatted"
                elif check != 0:
                    text = fourmolu_message(pkg, i, "check")
                    rec["category"] = "not idempotent"
                    rec["cause"] = "the second pass: " + fourmolu_failure(text)[1]
                    rec["detail"] = " ".join(text.split())[:300]
                else:
                    rec["category"], rec["cause"] = "formatted", ""
                rec["comments"] = comment_kinds((v or {}).get("comments"))
            else:
                text = fourmolu_message(pkg, i, "inplace")
                rec["detail"] = " ".join(text.split())[:300]
                if code == 0:
                    rec["category"] = "formatted"
                    rec["cause"] = ("a magic comment turns formatting off"
                                    if MAGIC.search(read(f"{V}/orig/{pkg}/{f}"))
                                    else "already formatted")
                else:
                    rec["category"], rec["cause"] = fourmolu_failure(text)
                    if rec["category"] == "broken":
                        rec["broken_by"] = "own check"
            records[(pkg, f)] = rec
    return records


def summary(records, total):
    cats = collections.Counter(r["category"] for r in records.values())
    causes = {c: collections.Counter(r["cause"] for r in records.values()
                                     if r["category"] == c)
              for c in CATEGORIES}
    written = [r for r in records.values() if r.get("written")]
    kinds = collections.Counter()
    any_defect = 0
    unjudged_comments = 0
    for r in written:
        k = r.get("comments")
        if k is None:
            unjudged_comments += 1
            continue
        hit = False
        for kind in ("lost", "gained", "altered", "reordered"):
            if k[kind]:
                kinds[kind] += 1
                hit = True
        any_defect += hit
    unjudged = collections.Counter(
        ((r.get("oracle") or {}).get("program") or {}).get("verdict", "missing")
        for r in written)
    with_cpp = collections.Counter(r["category"] for r in records.values()
                                   if r.get("cpp"))
    broken = [r for r in records.values() if r["category"] == "broken"]
    split = {
        "by its own check, nothing written": sum(
            1 for r in broken if r.get("broken_by") != "oracle"),
        "by the oracle, code, in the build's configuration": sum(
            1 for r in broken if r.get("broken_by") == "oracle"
            and not r["documentation_only"] and r["in_build"]),
        "by the oracle, code, in other configurations only": sum(
            1 for r in broken if r.get("broken_by") == "oracle"
            and not r["documentation_only"] and not r["in_build"]),
        "by the oracle, Haddocks only": sum(
            1 for r in broken if r.get("broken_by") == "oracle"
            and r["documentation_only"]),
    }
    return {
        "modules": total,
        "categories": {c: cats[c] for c in CATEGORIES},
        "categories_with_cpp": {c: with_cpp[c] for c in CATEGORIES},
        "broken": split,
        "causes": {c: causes[c].most_common(30) for c in CATEGORIES},
        "written": len(written),
        "oracle_program_verdicts": dict(unjudged),
        "comment_defects": {"any": any_defect, **{k: kinds[k] for k in
                            ("lost", "gained", "altered", "reordered")},
                            "unjudged": unjudged_comments},
    }


def main():
    attempted = collections.defaultdict(list)
    for line in open(f"{V}/attempted.tsv"):
        pkg, f, _ = line.rstrip("\n").split("\t")
        attempted[pkg].append(f)
    total = sum(len(v) for v in attempted.values())
    cpp = {(pkg, f): bool(CONDITIONAL.search(read(f"{V}/orig/{pkg}/{f}")))
           for pkg, fs in attempted.items() for f in fs}
    out = {}
    for tool, classify in [("tilia", classify_tilia), ("fourmolu", classify_fourmolu)]:
        records = classify(attempted, oracle_verdicts(tool))
        for (pkg, f), rec in records.items():
            rec["cpp"] = cpp[(pkg, f)]
        assert len(records) == total, (tool, len(records), total)
        s = summary(records, total)
        unsafe = read(f"{V}/oracle/{tool}-unsafe.jsonl").splitlines()
        if unsafe:
            verdicts = collections.Counter()
            for line in unsafe:
                p = json.loads(line)["program"]
                verdicts[p["verdict"] if p["verdict"] != "differs" else
                         "differs, Haddocks only"
                         if "documentation only" in p["why"]
                         else "differs, code"] += 1
            s["own_check_rejections_written_with_unsafe"] = dict(verdicts)
        out[tool] = s
        with open(f"{V}/results-{tool}.json", "w") as f:
            json.dump({"summary": s,
                       "modules": [records[k] for k in sorted(records)]}, f)
    if len(sys.argv) > 2:
        repo = sys.argv[2]
        keep = ("pkg", "file", "cpp", "category", "cause", "detail",
                "broken_by", "documentation_only", "in_build", "comments")
        for tool in ("tilia", "fourmolu"):
            records = json.load(open(f"{V}/results-{tool}.json"))["modules"]
            notable = [
                {k: r[k] for k in keep if k in r}
                for r in records
                if r["category"] != "formatted"
                or (r.get("comments") and any(r["comments"].values()))
                or (r.get("written") and r.get("comments") is None)
            ]
            with open(f"{repo}/results-{tool}.json", "w") as f:
                json.dump({"summary": out[tool], "modules": notable}, f,
                          indent=0)
        both = {}
        for tool in ("tilia", "fourmolu"):
            for r in json.load(open(f"{V}/results-{tool}.json"))["modules"]:
                both.setdefault((r["pkg"], r["file"]), {})[tool] = r
        with gzip.open(f"{repo}/outcomes.tsv.gz", "wt") as f:
            f.write("package\tmodule\tcpp\ttilia\tfourmolu\n")
            for (pkg, mod), rs in sorted(both.items()):
                f.write(f"{pkg}\t{mod}\t{int(rs['tilia']['cpp'])}\t"
                        f"{rs['tilia']['category']}\t"
                        f"{rs['fourmolu']['category']}\n")
    print(f"modules attempted: {total}")
    print(f"{'':16} {'Tilia':>16} {'Fourmolu':>16}")
    for c in CATEGORIES:
        t, f = out["tilia"]["categories"][c], out["fourmolu"]["categories"][c]
        print(f"{c:16} {t:8} {100*t/total:6.2f}% {f:8} {100*f/total:6.2f}%")
    for tool in ("tilia", "fourmolu"):
        s = out[tool]
        print(f"\n== {tool}: written {s['written']}, oracle "
              f"{s['oracle_program_verdicts']}, comments {s['comment_defects']}")
        print(f"  broken: {s['broken']}")
        print(f"  with CPP: {s['categories_with_cpp']}")
        for c in CATEGORIES[:4]:
            print(f"  -- {c}")
            for cause, n in s["causes"][c][:12]:
                print(f"    {n:6}  {cause}")


main()
