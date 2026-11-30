"""What the classification and the reproductions share."""
import difflib
import re

# What Tilia's own check reports about comments alone, as opposed to the
# program and the flags of the header.
COMMENT_ONLY = re.compile(
    r"^(?:in one configuration, )?(?:lost `|gained `|`.*` became `|"
    r"the module's \d+ documentation comments became)")

def generic(text):
    """A message with file names, positions and quoted code taken out."""
    t = re.sub(r"\S+\.hs(:\(?\d+[,:]?\d*\)?(-\(?\d+,?\d*\)?)?)?", "<file>", text)
    t = re.sub(r"\b(line|lines|column) \d+\b", r"\1 N", t)
    t = re.sub(r"`[^`']*'", "`…'", t)
    t = re.sub(r"`[^`]*`", "`…`", t)
    t = re.sub(r"\d+", "N", t)
    return t[:140]


# Given files, Fourmolu exits with 100 or 102 whatever went wrong, so what
# went wrong is read from what it printed.
FOURMOLU_MESSAGES = [
    ("The GHC parser (in Haddock mode) failed", "error", "cannot parse"),
    ("Parsing of formatted code failed", "broken",
     "its own check: the output does not parse"),
    ("AST of input and AST of formatted code differ", "broken",
     "its own check: the AST differs"),
    ("The comments of the output do not correspond", "error",
     "its own comment check failed"),
    ("Formatting is not idempotent", "not idempotent",
     "its own idempotence check"),
    ("The following GHC options were not recognized", "error",
     "unrecognised GHC options"),
    ("Parsing this .cabal file failed", "error",
     "the .cabal file does not parse"),
    ("Failed to load", "error", "fourmolu.yaml does not load"),
    ("out of time", "error", "out of time"),
]



def fourmolu_failure(text):
    """The category and cause of a failure, from what Fourmolu printed."""
    for needle, category, cause in FOURMOLU_MESSAGES:
        if needle in text:
            if cause == "cannot parse":
                lines = [l.strip() for l in text.splitlines() if l.strip()]
                rest = " ".join(lines[2:])
                rest = re.sub(r"\{?Resolved: |ErrorWithoutFlag|\[GHC-\d+\]|[{}]", " ", rest)
                cause = "cannot parse: " + generic(" ".join(rest.split()))
            return category, cause
    first = next((l.strip() for l in text.splitlines() if l.strip()), "")
    return "error", "an exception: " + generic(first)



def pair_altered(lost, gained):
    """Pair lost and gained comments that are one comment changed: alike
    texts, or one split into or merged from several in a row."""
    lost, gained = list(lost), list(gained)
    altered = 0
    for a, b in [(lost, gained), (gained, lost)]:
        for t in list(a):
            for i in range(len(b)):
                for j in range(i + 2, min(len(b), i + 6) + 1):
                    if " ".join(b[i:j]) == t:
                        a.remove(t)
                        del b[i:j]
                        altered += 1
                        break
                else:
                    continue
                break
    for t in list(lost):
        best, score = None, 0.6
        for g in gained:
            s = difflib.SequenceMatcher(None, t, g, autojunk=False).ratio()
            if s >= score:
                best, score = g, s
        if best is not None:
            lost.remove(t)
            gained.remove(best)
            altered += 1
    return len(lost), len(gained), altered
