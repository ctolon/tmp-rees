import json
for l in open("upstream.jsonl", encoding="utf-8"):
    r = json.loads(l)
    if "marker" in r: print("\n" + r["marker"]); continue
    print(f"  {r['url'].split(':')[-1]:16} system={r['n_system']} tools={r['n_tools']} msgs={r['n_messages']}")
    for w, c in r["marks"]: print(f"      {w}: {json.dumps(c)}")
    if not r["marks"]: print("      (no cache_control)")
