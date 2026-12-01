import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if m.get("type") == "hello":
        print("HELLO=" + json.dumps(m), file=sys.stderr)
    if m.get("type") == "batch":
        sys.stdout.write(json.dumps({"type": "reply", "seq": m["seq"], "orders": []}) + "\n"); sys.stdout.flush()
    if m.get("type") == "done":
        break
