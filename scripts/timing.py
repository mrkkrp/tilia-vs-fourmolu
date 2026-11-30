"""Sum the time each formatter took: timing.py VERSUS

Tilia: its `inplace` run, which includes Cabal solving the build plan and
filling a cold cache, and its `check` run over the result, which reuses
both. Fourmolu: one process over a package's attempted modules.
Prints wall and CPU (user + system) hours summed over packages, and the
wall-clock time of each 16-job drive.
"""
import json, os, re, sys

V = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGES = [l.strip() for l in open(f"{HERE}/../packages.txt") if l.strip()]
LINE = re.compile(r"^([0-9.]+) ([0-9.]+) ([0-9.]+)$")


def times(path):
    wall = cpu = 0.0
    try:
        for line in open(path):
            m = LINE.match(line.strip())
            if m:
                wall += float(m.group(1))
                cpu += float(m.group(2)) + float(m.group(3))
    except FileNotFoundError:
        pass
    return wall, cpu


def drive(name):
    try:
        marks = dict(l.split()[:2] for l in open(f"{V}/drive-{name}.log"))
        return (int(marks["end"]) - int(marks["start"])) / 60
    except (FileNotFoundError, KeyError):
        return None


out = {}
tw = tc = cw = cc = 0.0
for p in PACKAGES:
    w, c = times(f"{V}/tilia/logs/{p}.time")
    tw, tc = tw + w, tc + c
    w, c = times(f"{V}/tilia/logs/{p}.ctime")
    cw, cc = cw + w, cc + c
out["tilia inplace"] = {"wall_h": tw / 3600, "cpu_h": tc / 3600,
                        "drive_min": drive("tilia-one")}
out["tilia check"] = {"wall_h": cw / 3600, "cpu_h": cc / 3600}
fw = fc = 0.0
differ = 0
for p in PACKAGES:
    r = json.load(open(f"{V}/fourmolu/timing/{p}.json"))
    fw += r["wall"]
    fc += r["user"] + r["sys"]
    differ += len(r["differ"])
out["fourmolu inplace, one process per package"] = {
    "wall_h": fw / 3600, "cpu_h": fc / 3600,
    "drive_min": drive("fourmolu-time"),
    "files whose output differs from the per-file run": differ}
pf = 0
for p in PACKAGES:
    for line in open(f"{V}/fourmolu/results/{p}.tsv"):
        pf += int(line.split("\t")[4])
out["fourmolu inplace, one process per file"] = {
    "wall_h": pf / 3.6e9, "drive_min": drive("fourmolu-one")}
json.dump(out, open(f"{V}/timing.json", "w"), indent=1)
print(json.dumps(out, indent=1))
