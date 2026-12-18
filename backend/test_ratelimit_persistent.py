"""Rate limits kept in SQLite survive a restart and are shared between processes; the default stays in memory."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, importlib, subprocess
sys.path.insert(0, sys.argv[1])
import ratelimit as rl
# default: in memory
assert not os.environ.get("RATELIMIT_DB")
for _ in range(5): rl.fail("alice", "1.1.1.1")
assert rl.check("alice", "1.1.1.1") > 0
rl.reset(); assert rl.check("alice", "1.1.1.1") == 0
# persistent
os.environ["RATELIMIT_DB"] = "rl.db"; rl.reset()
for i in range(4): rl.fail("bob", "2.2.2.2"); assert rl.check("bob", "2.2.2.2") == 0
rl.fail("bob", "2.2.2.2"); left = rl.check("bob", "2.2.2.2"); assert 290 < left <= 301, left
assert rl.check("bob", "9.9.9.9") == 0 and rl.check("carol", "2.2.2.2") == 0          # per user + address
importlib.reload(rl); assert rl.check("bob", "2.2.2.2") > 0                           # "restart": still locked
r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import ratelimit as r; print(r.check('bob','2.2.2.2'))", sys.argv[1]], capture_output=True, text=True, env=os.environ)
assert int(r.stdout.strip()) > 0, r.stdout + r.stderr                                 # another process sees it
rl.success("bob", "2.2.2.2"); assert rl.check("bob", "2.2.2.2") == 0
for _ in range(20): rl.fail("register", "3.3.3.3", max_fails=20)
assert rl.check("register", "3.3.3.3") > 0
rl.reset(); assert rl.check("register", "3.3.3.3") == 0
print("OK")
'''
def test_ratelimit_persistent():
    with tempfile.TemporaryDirectory() as tmp:
        env = {k: v for k, v in os.environ.items() if k != "RATELIMIT_DB"}
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=100, env=env)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
