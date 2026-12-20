#!/usr/bin/env python3
# Regenerates .claude-plugin/marketplace.json by scanning plugin folders.
# Each plugin's name + description are read from its own plugin.json,
# so the manifest can never drift from what's actually in the repo.
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent          # repo root
MANIFEST = ROOT / ".claude-plugin" / "marketplace.json"

# Preserve marketplace identity (name/owner); only plugins[] is rebuilt.
existing = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
market = {
    "name": existing.get("name", "prasyn-harnesses"),
    "owner": existing.get("owner", {"name": "Dinesh"}),
    **({"description": existing["description"]} if existing.get("description") else {}),
    "plugins": [],
}

# A plugin = any top-level dir with .claude-plugin/plugin.json (skip dotdirs).
for pj in sorted(ROOT.glob("*/.claude-plugin/plugin.json")):
    meta = json.loads(pj.read_text())
    folder = pj.parent.parent                                  # the plugin dir
    market["plugins"].append({
        "name": meta["name"],
        "source": f"./{folder.name}",                          # relative source
        "description": meta.get("description", ""),
    })

new = json.dumps(market, indent=2) + "\n"
old = MANIFEST.read_text() if MANIFEST.exists() else ""
if new != old:
    MANIFEST.write_text(new)
    print(f"marketplace.json updated ({len(market['plugins'])} plugins)")
    sys.exit(0 if "--check" not in sys.argv else 1)            # --check: fail if drifted
print("marketplace.json already in sync")
