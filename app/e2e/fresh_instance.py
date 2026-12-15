"""Start a FRESH isolated instance (empty data dir) on a port, stopping any previous one this script started on that port. usage: python fresh_instance.py <port> <data-dir>"""
import os, subprocess, sys, time, shutil, pathlib, urllib.request
port, data = sys.argv[1], pathlib.Path(sys.argv[2]).resolve()
app = pathlib.Path(__file__).resolve().parents[1]
pidf = data.parent / f".{data.name}.pids"
if pidf.exists():
    for pid in pidf.read_text().split():
        subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
    time.sleep(2)
if data.exists():
    shutil.rmtree(data, ignore_errors=True)
data.mkdir(parents=True)
env = {**os.environ, "CLIPOPS_DATA_DIR": str(data), "CLIPOPS_PORT": port}
p = subprocess.Popen([str(app / ".venv" / "Scripts" / "python.exe"), "-m", "backend.run", "--no-browser"], cwd=app, env=env, stdout=open(data.parent / f"{data.name}.log", "w"), stderr=subprocess.STDOUT)
pidf.write_text(str(p.pid))
for _ in range(60):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2); print("up", p.pid); break
    except Exception:
        time.sleep(1)
else:
    sys.exit("did not start")
