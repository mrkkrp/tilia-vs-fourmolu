"""What Fourmolu would have written where its own check stopped it: run
`fourmolu --unsafe --mode stdout` on each module its check rejected and
judge the output with the oracle, to tell changes to the code from changes
to Haddocks alone: unsafe.py VERSUS

Writes VERSUS/oracle/fourmolu-unsafe.jsonl and prints a tally.
"""
import collections, json, os, subprocess, sys

V = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import fourmolu_failure  # noqa: E402

own = []
for pkg in (l.strip() for l in open(f"{HERE}/../packages.txt") if l.strip()):
    for i, line in enumerate(open(f"{V}/fourmolu/results/{pkg}.tsv")):
        f, code = line.split("\t")[:2]
        if code == "0":
            continue
        text = open(f"{V}/fourmolu/logs/{pkg}/{i}.inplace", errors="replace").read()
        if fourmolu_failure(text)[0] == "broken":
            own.append({"pkg": pkg, "file": f})
jobs = []
for m in own:
    pkg, f = m["pkg"], m["file"]
    out = f"{V}/fourmolu/unsafe/{pkg}/{f}"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(
        [f"{HERE}/bare.sh", f"{V}/fourmolu/work/{pkg}", f"{V}/bin/fourmolu",
         "--unsafe", "--mode", "stdout", f, "+RTS", "-N1", "-RTS"],
        capture_output=True, env=dict(os.environ, VERSUS=V))
    if r.returncode != 0:
        continue
    open(out, "wb").write(r.stdout)
    o = f"{V}/orig/{pkg}"
    jobs.append(f"{o}\t{f}\t{o}/{f}\t{out}\n")
path = f"{V}/oracle/fourmolu-unsafe.jobs"
open(path, "w").writelines(jobs)
res = subprocess.run([f"{V}/bin/oracle", path], capture_output=True,
                     text=True, env=dict(os.environ, LANG="C.UTF-8")).stdout
open(f"{V}/oracle/fourmolu-unsafe.jsonl", "w").write(res)
tally = collections.Counter()
for line in res.splitlines():
    v = json.loads(line)["program"]
    why = v.get("why", "")
    tally[v["verdict"] if v["verdict"] != "differs" else
          ("differs: Haddocks only" if "documentation only" in why
           else "differs: code")] += 1
print(len(own), "rejected by its own check;", len(jobs), "written with --unsafe")
print(dict(tally))
