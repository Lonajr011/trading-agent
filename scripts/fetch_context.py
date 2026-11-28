"""Emit live research context as `context` events (JSONL) for agent.loop.replay.
  python scripts/fetch_context.py >> data/context.jsonl"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent.context_feed import fetch  # noqa: E402

if __name__ == "__main__":
    try:
        now = int(time.time() * 1000)
        for name, sym, val in fetch():
            print(json.dumps({"type": "context", "symbol": sym, "name": name, "value": round(val, 8), "ts": now}))
    except Exception as e:  # never emit partial garbage silently
        print(f"fetch_context failed: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
