"""Judge again, in the one configuration the real build sees, every module
the oracle found a formatter changed: build-config.py VERSUS TOOL

The build is GHC 9.10.3 on x86_64 Linux with the versions of the plan Cabal
made for the package in Tilia's run, and the cpp-options of the module's
component. Writes VERSUS/oracle/TOOL-build.jsonl.
"""
import glob, json, os, subprocess, sys

V, TOOL = sys.argv[1], sys.argv[2]
jobs = []
for f in sorted(glob.glob(f"{V}/oracle/{TOOL}/*.jsonl")):
    pkg = os.path.basename(f)[:-6]
    differing = [json.loads(l) for l in open(f)]
    differing = [v for v in differing if v["program"]["verdict"] == "differs"]
    if not differing:
        continue
    try:
        plan = json.load(open(f"{V}/tilia/work/{pkg}/dist-newstyle/cache/plan.json"))
        versions = sorted({(p["pkg-name"], p["pkg-version"])
                           for p in plan["install-plan"]})
    except (FileNotFoundError, KeyError):
        versions = []
    spelled = ",".join(f"{n}={v}" for n, v in versions)
    o = f"{V}/orig/{pkg}"
    for v in differing:
        jobs.append(f"{o}\t{v['file']}\t{o}/{v['file']}\t"
                    f"{V}/{TOOL}/work/{pkg}/{v['file']}\t{spelled}\n")
path = f"{V}/oracle/{TOOL}-build.jobs"
open(path, "w").writelines(jobs)
out = subprocess.run([f"{V}/bin/oracle", "--build", path],
                     capture_output=True, text=True,
                     env=dict(os.environ, LANG="C.UTF-8")).stdout
open(f"{V}/oracle/{TOOL}-build.jsonl", "w").write(out)
verdicts = [json.loads(l)["build"]["verdict"] for l in out.splitlines()]
print(TOOL, len(jobs), {v: verdicts.count(v) for v in set(verdicts)})
