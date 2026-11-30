"""Reproduce a seeded sample of modules of each failure category, each in a
one-module package of its own outside every checkout:
repro.py VERSUS TOOL [N] [SEED] [PKG FILE...]

The package has the module's component's edition, extensions and
dependencies, and a cabal.project with `packages: .` and
`allow-newer: all`. The formatter runs on the module there the way the
run ran it, with a fresh cache, and the oracle judges what it writes. The
outcome is compared with the category the run gave the module.

Writes VERSUS/repro/TOOL/... and VERSUS/repro-TOOL.json.
"""
import collections, json, os, random, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import COMMENT_ONLY, fourmolu_failure, pair_altered  # noqa: E402

V = sys.argv[1]
TOOL = sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 10
SEED = int(sys.argv[4]) if len(sys.argv) > 4 else 1
EXTRA = sys.argv[5:]
HERE = os.path.dirname(os.path.abspath(__file__))
BARE = f"{HERE}/bare.sh"
FAILURES = ["error", "declined", "broken", "not idempotent"]
KINDS = ["lost", "gained", "altered", "reordered"]


def bare(cwd, args, stdin=None, cache=None):
    """Run a command in the bare environment, with a time limit of 600
    seconds, past which it comes back as exit 124 with nothing printed."""
    env = dict(os.environ, VERSUS=V)
    if cache:
        env["BARE_CACHE"] = cache
    try:
        return subprocess.run([BARE, cwd] + args, input=stdin, env=env,
                              capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, b"", b"out of time\n")


def module_name(rel):
    return rel[:-3].replace("/", ".")


def make_package(rec, where):
    pkg, f = rec["pkg"], rec["file"]
    d = json.loads(subprocess.run(
        [f"{V}/bin/oracle", "--describe", f"{V}/orig/{pkg}", f],
        capture_output=True, text=True).stdout or "null")
    rel = f
    if d:
        for s in sorted(d["directories"], key=len, reverse=True):
            s = os.path.normpath(s)
            if s != "." and f.startswith(s + "/"):
                rel = f[len(s) + 1:]
                break
    shutil.rmtree(where, ignore_errors=True)
    os.makedirs(os.path.dirname(os.path.join(where, rel)) or where,
                exist_ok=True)
    src = open(f"{V}/orig/{pkg}/{f}", "rb").read()
    open(os.path.join(where, "input.hs"), "wb").write(src + b"\n\n")
    own = pkg.rsplit("-", 1)[0]
    deps = [x for x in (d or {}).get("depends", ["base"]) if x != own]
    lang = (d or {}).get("language", "Haskell2010")
    exts = (d or {}).get("extensions", [])
    if d is None or d["main"]:
        stanza = f"executable repro\n  main-is: {rel}\n"
    else:
        stanza = f"library\n  exposed-modules: {module_name(rel)}\n"
    body = (f"cabal-version: 3.0\nname: repro\nversion: 0\n\n{stanza}"
            f"  hs-source-dirs: .\n  default-language: {lang}\n")
    if exts:
        body += "  default-extensions: " + ", ".join(exts) + "\n"
    body += "  build-depends: " + ", ".join(deps or ["base"]) + "\n"
    open(os.path.join(where, "repro.cabal"), "w").write(body)
    open(os.path.join(where, "cabal.project"), "w").write(
        "packages: .\nallow-newer: all\n")
    return rel


def oracle(where, rel, inp, out):
    jobs = os.path.join(where, "oracle.jobs")
    open(jobs, "w").write(f"{where}\t{rel}\t{inp}\t{out}\n")
    r = subprocess.run([f"{V}/bin/oracle", jobs], capture_output=True, text=True)
    return json.loads(r.stdout) if r.stdout.strip() else None


def tilia(where, rel):
    inp = open(os.path.join(where, "input.hs"), "rb").read()
    open(os.path.join(where, rel), "wb").write(inp)
    cache = os.path.join(where, ".cache")
    args = [f"{V}/bin/tilia", "for-editor", "--check-ast",
            "--check-idempotence", rel]
    r = bare(where, args, stdin=inp, cache=cache)
    err = r.stderr.decode("utf-8", "replace")
    open(os.path.join(where, "tilia.err"), "w").write(err)
    res = {"exit": r.returncode, "stderr": err[-600:]}
    if r.returncode != 0 or "will not format" in err or "✗" in err:
        if "will not format" in err:
            res["category"] = "declined"
        elif "changed the program" in err:
            why = " ".join(err.split("changed the program: ", 1)[-1].split())
            res["category"] = "error" if COMMENT_ONLY.match(why) else "broken"
        elif "is not idempotent" in err:
            res["category"] = "not idempotent"
        else:
            res["category"] = "error"
        return res
    out = r.stdout
    open(os.path.join(where, "output.hs"), "wb").write(out)
    r2 = bare(where, args, stdin=out, cache=cache)
    open(os.path.join(where, "output2.hs"), "wb").write(r2.stdout)
    o = oracle(where, rel, os.path.join(where, "input.hs"),
               os.path.join(where, "output.hs"))
    res["oracle"] = o
    if o and o["program"]["verdict"] == "differs":
        res["category"] = "broken"
    elif r2.returncode != 0 or r2.stdout != out:
        res["category"] = "not idempotent"
    else:
        res["category"] = "formatted"
    return res


def fourmolu(where, rel):
    inp = open(os.path.join(where, "input.hs"), "rb").read()
    path = os.path.join(where, rel)
    open(path, "wb").write(inp)
    r = bare(where, [f"{V}/bin/fourmolu", "--mode", "inplace", rel])
    err = r.stderr.decode("utf-8", "replace")
    open(os.path.join(where, "fourmolu.err"), "w").write(err)
    res = {"exit": r.returncode, "stderr": err[-600:]}
    if r.returncode != 0:
        res["category"] = fourmolu_failure(err)[0]
        return res
    shutil.copy(path, os.path.join(where, "output.hs"))
    r2 = bare(where, [f"{V}/bin/fourmolu", "--mode", "check", rel])
    o = oracle(where, rel, os.path.join(where, "input.hs"),
               os.path.join(where, "output.hs"))
    res["oracle"] = o
    if o and o["program"]["verdict"] == "differs":
        res["category"] = "broken"
    elif r2.returncode != 0:
        res["category"] = "not idempotent"
        res["check"] = r2.returncode
    else:
        res["category"] = "formatted"
    return res


def comment_kinds(o):
    c = (o or {}).get("comments") or {}
    if c.get("verdict") != "judged":
        return set()
    l, g, a = pair_altered(c["lost"], c["gained"])
    return {k for k, n in [("lost", l), ("gained", g), ("altered", a),
                           ("reordered", c["reordered"])] if n}


def in_package(rec, tool):
    """Reproduce a module in a copy of its whole package, as the run saw it,
    where a package of its own does not reproduce it: what it imports from
    its own package can decide how it is formatted."""
    pkg, f = rec["pkg"], rec["file"]
    where = f"{V}/repro/{TOOL}/packages/{pkg}"
    if not os.path.isdir(where):
        shutil.copytree(f"{V}/orig/{pkg}", where, symlinks=True)
        open(os.path.join(where, "cabal.project"), "w").write(
            "packages: .\nallow-newer: all\n")
    src = open(f"{V}/orig/{pkg}/{f}", "rb").read() + b"\n\n"
    open(os.path.join(where, "input.hs"), "wb").write(src)
    return tool(where, f)


def main():
    data = json.load(open(f"{V}/results-{TOOL}.json"))["modules"]
    rng = random.Random(SEED)
    groups = collections.OrderedDict()
    for c in FAILURES:
        # A module a whole package's failure kept from being formatted is
        # reproduced by the module that failed it, which is quoted.
        pool = [m for m in data if m["category"] == c
                and not m.get("cause", "").startswith("the package's run")]
        groups[c] = rng.sample(pool, min(N, len(pool)))
    for k in KINDS:
        pool = [m for m in data if m.get("comments") and m["comments"][k]]
        groups["comments " + k] = rng.sample(pool, min(N, len(pool)))
    if EXTRA:
        want = set(zip(EXTRA[::2], EXTRA[1::2]))
        groups["quoted"] = [m for m in data if (m["pkg"], m["file"]) in want]
    results = []
    for group, recs in groups.items():
        for i, rec in enumerate(recs):
            where = f"{V}/repro/{TOOL}/{group.replace(' ', '-')}/{i}"
            rel = make_package(rec, where)
            tool = tilia if TOOL == "tilia" else fourmolu
            res = tool(where, rel)
            res["where"] = "a package of its own"
            if group.startswith("comments "):
                kind = group.split()[1]
                ok = kind in comment_kinds(res.get("oracle"))
            elif group == "quoted":
                ok = res["category"] == rec["category"]
            else:
                ok = res["category"] == group
            if not ok:
                res = in_package(rec, tool)
                res["where"] = "its own package"
                if group.startswith("comments "):
                    ok = group.split()[1] in comment_kinds(res.get("oracle"))
                elif group == "quoted":
                    ok = res["category"] == rec["category"]
                else:
                    ok = res["category"] == group
            results.append({"group": group, "pkg": rec["pkg"],
                            "file": rec["file"], "dir": where,
                            "recorded": rec["category"],
                            "cause": rec.get("cause"),
                            "reproduced": res["category"], "ok": ok,
                            "where": res["where"],
                            "exit": res["exit"], "stderr": res["stderr"]})
            print(f"{group:20} {'ok ' if ok else 'NO '} {res['category']:15}"
                  f" {rec['pkg']} {rec['file']} ({res['where']})", flush=True)
    json.dump(results, open(f"{V}/repro-{TOOL}.json", "w"), indent=1)
    by = collections.Counter((r["group"], r["ok"]) for r in results)
    for g in groups:
        print(f"{g}: reproduced {by[(g, True)]} of {by[(g, True)] + by[(g, False)]}")


main()
