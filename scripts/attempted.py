"""Derive the modules Tilia attempted, the set both formatters are given.

A module is in the set if Tilia wrote it (it lost its padding), or its
report names it as declined or failed. Where a whole package's run failed
before it got to its modules, the modules Tilia's own target resolution
lists for the package (targets.tsv, from tilia-targets) are in the set
too. Only .hs files count.

Usage: attempted.py VERSUS
Writes VERSUS/attempted/PKG.txt, VERSUS/attempted.tsv (package, file, how
it entered the set) and prints the set's size and how it was derived.
"""
import collections, json, os, re, sys

V = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGES = [l.strip() for l in open(f"{HERE}/../packages.txt") if l.strip()]
BULLET = re.compile(r"^    · (.*)$")
SECTION = re.compile(r"^  \[(.)\] ")
NAMED = re.compile(r"^(?:formatting|cannot parse|cannot read|cannot write|"
                   r"will not format|cannot tell what) (\S+?\.hs)\b")
# Exit codes that mean the run got to its modules: success, and the codes
# of failures and declines of single files.
PER_FILE = {0} | set(range(9, 30))


def bullets(text):
    """The bullet items of a Tilia report, each joined to one line."""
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


targets = collections.defaultdict(set)
for line in open(f"{V}/targets.tsv"):
    d, f = line.rstrip("\n").split("\t")
    if f.endswith(".hs"):
        targets[os.path.basename(d.rstrip("/"))].add(f)

os.makedirs(f"{V}/attempted", exist_ok=True)
how = collections.Counter()
mismatch = []
rows = []
for pkg in PACKAGES:
    if not os.path.exists(f"{V}/tilia/results/{pkg}.json"):
        print(f"not run yet: {pkg}")
        continue
    r = json.load(open(f"{V}/tilia/results/{pkg}.json"))
    written = {l.strip() for l in open(f"{V}/tilia/written/{pkg}.txt")
               if l.strip()}
    named = set()
    for _, item in bullets(read(f"{V}/tilia/logs/{pkg}.inplace")):
        m = NAMED.match(item)
        if m:
            named.add(m.group(1))
    named -= written
    prevented = set()
    if r["inplace"] not in PER_FILE:
        prevented = targets[pkg] - written - named
    attempted = written | named | prevented
    if r["inplace"] in PER_FILE and attempted != targets[pkg]:
        mismatch.append((pkg, sorted(attempted - targets[pkg])[:5],
                         sorted(targets[pkg] - attempted)[:5]))
    with open(f"{V}/attempted/{pkg}.txt", "w") as out:
        for f in sorted(attempted):
            out.write(f + "\n")
    for f, k in ([(f, "written") for f in written]
                 + [(f, "named") for f in named]
                 + [(f, "prevented") for f in prevented]):
        rows.append((pkg, f, k))
        how[k] += 1

with open(f"{V}/attempted.tsv", "w") as out:
    for row in sorted(rows):
        out.write("\t".join(row) + "\n")
files = sum(json.load(open(f"{V}/tilia/results/{p}.json"))["files"]
            for p in PACKAGES
            if os.path.exists(f"{V}/tilia/results/{p}.json"))
print(f".hs files in the packages: {files}")
print(f"attempted: {len(rows)} ({dict(how)})")
print(f"packages whose attempted set differs from Tilia's targets: "
      f"{len(mismatch)}")
for m in mismatch[:20]:
    print("  ", m)

# The .hs files left out, by where they sit in their package.
left = collections.Counter()
by_pkg = collections.Counter()
chosen = {(p, f) for p, f, _ in rows}
for pkg in PACKAGES:
    root = f"{V}/orig/{pkg}"
    for d, _, fs in os.walk(root):
        for name in fs:
            if not name.endswith(".hs"):
                continue
            f = os.path.relpath(os.path.join(d, name), root)
            if (pkg, f) in chosen:
                continue
            top = f.split("/")[0] if "/" in f else "(package root)"
            if name == "Setup.hs" and "/" not in f:
                top = "Setup.hs"
            left[top] += 1
            by_pkg[pkg] += 1
print(f"left out: {sum(left.values())}, by top directory:",
      left.most_common(15))
print("left out, by package:", by_pkg.most_common(15))
