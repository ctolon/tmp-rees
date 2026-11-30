import json, sys
for l in open(sys.argv[1] if len(sys.argv) > 1 else "upstream.jsonl", encoding="utf-8"):
    r = json.loads(l)
    if "marker" in r: print("\n" + r["marker"]); n = 0; continue
    s = r["sim"]; n += 1
    pct = 100 * s["read"] // max(s["total"], 1)
    ttl = sorted({c.get("ttl", "5m") for _w, c in r["marks"]})
    print(f"  istek {n}: sys={r['n_system']} tools={r['n_tools']:>2} msgs={r['n_messages']:>2} isaret={len(r['marks'])} ttl={','.join(ttl) or '-':5} | toplam~{s['total']:>6} okuma={s['read']:>6} ({pct:>3}%) yazma={s['write']:>6} cachesiz={s['uncached']:>6}")
