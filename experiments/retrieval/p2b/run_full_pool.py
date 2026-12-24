"""Unattended full-pool embedding: FULL_POOL_EMBEDDING_PLAN.md 3.1-3.2 for one slice. Owner: 03.

Usage (repo root): python experiments/retrieval/p2b/run_full_pool.py <slice> [--wait-hours 10]
1. Waits for mains power. 2. Pilot of 2,048 films; goes on only if films/s >= 40, reuse drift >= 0.9999 and nothing had
to be repaired. 3. Full run. On battery it stops s3_embed.py (Ctrl-C signal; at most one 1,024-film chunk is lost), waits
for power and resumes. s3_embed.py does all the work and holds the locks. Logs: data/runs/embed-<slice>[-pilot].log.
"""
import argparse, json, os, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
P1S = ROOT / "experiments/retrieval/p1s"
ap = argparse.ArgumentParser()
ap.add_argument("slice")
ap.add_argument("--wait-hours", type=float, default=10)
a = ap.parse_args()
ENV = dict(os.environ, SF_SLICE=a.slice, HF_HUB_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
deadline = time.time() + a.wait_hours * 3600


def say(x):
    print(time.strftime("%H:%M:%S"), x, flush=True)


def on_mains():
    return "AC Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout.splitlines()[0]


def wait_for_power():
    if not on_mains():
        say("on battery: waiting for mains power")
    while not on_mains():
        if time.time() > deadline:
            raise SystemExit("gave up waiting for mains power")
        time.sleep(20)


def run(extra, log):
    """One s3_embed.py run, restarted after a power loss. Returns its JSON record."""
    while True:
        wait_for_power()
        say(f"start s3_embed.py {' '.join(extra)}")
        with open(log, "a") as f:
            p = subprocess.Popen(["caffeinate", "-i", sys.executable, "s3_embed.py", "--side", "doc", *extra], cwd=P1S, env=ENV,
                                 stdout=subprocess.PIPE, stderr=f, text=True, start_new_session=True)
            stopped = False
            while p.poll() is None:
                time.sleep(5)
                if not stopped and not on_mains():
                    say("power lost: stopping")
                    os.killpg(p.pid, signal.SIGINT)
                    stopped = True
            out = p.stdout.read()
            f.write(out)
        if p.returncode == 0:
            return json.loads(out.strip().splitlines()[-1])
        if not stopped:
            raise SystemExit(f"s3_embed.py failed ({p.returncode}); see {log}")


logs = ROOT / "data/runs"
pilot = run(["--limit", "2048"], logs / f"embed-{a.slice}-pilot.log")
say(json.dumps(pilot))
drift = pilot.get("reuse_drift_check", {}).get("cos_min", 1.0)
if pilot["new"] and (pilot["docs_per_s"] < 40 or drift < 0.9999 or pilot["repair"]):
    raise SystemExit(f"NO-GO: films/s {pilot['docs_per_s']} (>= 40), drift {drift} (>= 0.9999), repair {pilot['repair']}")
say("pilot passed: full run")
say(json.dumps(run([], logs / f"embed-{a.slice}.log")))
