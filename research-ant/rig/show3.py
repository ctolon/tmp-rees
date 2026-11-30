import json, sys
for l in open(sys.argv[1] if len(sys.argv) > 1 else "upstream.jsonl", encoding="utf-8"):
    r = json.loads(l)
    if "marker" in r: print("\n" + r["marker"]); continue
    if not r.get("zz"): continue
    print(f"  istek: sys={r['n_system']} tools={r['n_tools']} msgs={r['n_messages']} isaret={len(r['marks'])}")
    for name, loc, cached in r["zz"]:
        print(f"      {name:28} -> {loc:26} cache onekinde: {'EVET' if cached else 'HAYIR'}")
