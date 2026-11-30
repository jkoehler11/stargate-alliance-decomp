import re
import subprocess

CLONE = "/home/james/sg1/agent/sg1clone"

# ------------------------------------------------------------------ Makefile: one .PHONY line, both new tokens
mk = CLONE + "/Makefile"
t = open(mk).read()

block = re.search(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", t, re.S)
while block:
    ours, theirs = block.group(1), block.group(2)
    if ".PHONY:" in ours and ".PHONY:" in theirs:
        o = [l for l in ours.splitlines() if l.strip()]
        h = [l for l in theirs.splitlines() if l.strip()]
        # keep one line: the union of the two token lists, in the order they were added
        tokens = []
        for line in h + o:                      # theirs first, then ours' additions
            assert line.startswith(".PHONY:"), line[:40]
            for tok in line[len(".PHONY:"):].split():
                if tok not in tokens:
                    tokens.append(tok)
        merged = ".PHONY:" + " ".join(tokens) + "\n"
    else:
        # any other conflict: keep both sides' lines, ours first
        merged = ours + theirs
    t = t[:block.start()] + merged + t[block.end():]
    block = re.search(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", t, re.S)
open(mk, "w").write(t)

# ------------------------------------------------------------------ PLAN.md: keep both notes, in date order
pl = CLONE + "/PLAN.md"
t = open(pl).read()

def merge_conflicts(text, keep_both=True):
    out = []
    pos = 0
    pattern = re.compile(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", re.S)
    for m in pattern.finditer(text):
        out.append(text[pos:m.start()])
        ours, theirs = m.group(1), m.group(2)
        if keep_both:
            out.append(ours)
            if not ours.rstrip().endswith(theirs.rstrip().splitlines()[-1] if theirs.strip() else ""):
                out.append(theirs)
        else:
            out.append(ours)
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)

t = merge_conflicts(t)
assert "<<<<<<<" not in t
open(pl, "w").write(t)
print("makefile + plan merged")
