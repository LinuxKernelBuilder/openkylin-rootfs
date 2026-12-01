"""Resolve this run's new archives and previously validated artifacts into a candidate index."""
import json
import sys
from pathlib import Path

plan, uploaded = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
live = {row["name"]: row for row in uploaded["artifacts"] if not row["expired"]}
for target in plan:
    if not target["url"]:
        asset = live[target["artifact"]]
        target["url"] = f"{sys.argv[3]}/artifacts/{asset['id']}"
print(json.dumps(plan, indent=2))
