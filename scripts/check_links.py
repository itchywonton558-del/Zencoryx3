"""Check that every docs/*.html internal link resolves to an existing file.
Run in CI / before PR. No network needed."""
import os, re, sys
docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
ok = True
for fname in sorted(os.listdir(docs)):
    if not fname.endswith(".html"):
        continue
    html = open(os.path.join(docs, fname)).read()
    for href in re.findall(r'href="([^"]+)"', html):
        if href.startswith(("http", "#", "mailto:", "${")):
            continue
        target = href.split("#")[0]
        if target and not os.path.exists(os.path.join(docs, target)):
            print(f"BROKEN {fname} -> {href}")
            ok = False
print("Links OK" if ok else "Links BROKEN")
sys.exit(0 if ok else 1)
