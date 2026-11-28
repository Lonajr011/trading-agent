"""Synthetic event tape for PLUMBING tests only. Random walk with regime bursts.
Results on this data say nothing about edge."""
import json, math, random, sys
def main(path="data/synthetic.jsonl", symbol="BTC", minutes=600, seed=7, crash_at=None):
    rng = random.Random(seed); px = 60000.0; ts = 1_764_201_600_000  # fixed epoch for determinism
    drift = 0.0
    with open(path, "w") as f:
        for m in range(minutes):
            if m % 90 == 0: drift = rng.choice([-1, 0, 0, 1]) * 2e-4
            for s in range(0, 60, 5):
                t = ts + (m * 60 + s) * 1000
                shock = -0.004 if (crash_at is not None and crash_at <= m < crash_at + 20) else 0.0
                px *= math.exp(drift / 12 + shock / 12 + rng.gauss(0, 4e-4))
                side = "buy" if rng.random() < 0.5 + drift * 1500 + shock * 50 else "sell"
                f.write(json.dumps({"type": "trade", "symbol": symbol, "ts": t, "px": round(px, 2), "sz": max(0.0001, round(rng.expovariate(2), 4)), "side": side}) + "\n")
                half = px * 1e-4
                bids = [[round(px - half - i * px * 5e-5, 2), round(rng.uniform(0.5, 3), 3)] for i in range(5)]
                asks = [[round(px + half + i * px * 5e-5, 2), round(rng.uniform(0.5, 3), 3)] for i in range(5)]
                f.write(json.dumps({"type": "book", "symbol": symbol, "ts": t, "bids": bids, "asks": asks}) + "\n")
if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
