"""Run from telegram-macos in a fresh X11 session. Requires a Linux TelegramHost with the sample account."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path.cwd() / "tools/stress-chat"))
import fixtures
import launcher


def history(kind):
    rows = fixtures.history(300, ["text"])
    prefix = "A repeated sample line for the chat list preview. " * 23 if kind == "clipped" else ""
    for n in range(41):
        rows[n - 1] = dict(kind="edits", text=f"R{n} {prefix}", author=n % 12, reactions=1)
    return rows


def sample(pid, seconds):
    def ticks(path):
        fields = path.read_text().rsplit(")", 1)[1].split()
        return int(fields[11]) + int(fields[12])

    folder = Path("/proc") / str(pid)
    paths = (folder / "stat", folder / "task" / str(pid) / "stat")
    before = [ticks(path) for path in paths]
    start = time.monotonic()
    time.sleep(seconds)
    elapsed = time.monotonic() - start
    cpu = [(ticks(path) - old) * 100 / (elapsed * os.sysconf("SC_CLK_TCK")) for path, old in zip(paths, before)]
    return dict(process=round(cpu[0], 2), main=round(cpu[1], 2))


def observe(proc, gate, log, seconds):
    deadline = time.monotonic() + 90
    with log.open("rb") as stream:
        while b"OfflineAccountSeed: switched to the offline account" not in stream.readline():
            if proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("The sample account did not open")
            time.sleep(.01)
    time.sleep(3)
    print("quiet", sample(proc.pid, seconds))
    gate.touch(exist_ok=False)
    for i in range(2):
        print(f"arrivals {i+1}", sample(proc.pid, seconds))
        time.sleep(.5)


def run(args, folder):
    launcher.CACHE = folder
    launcher.SEED = folder / "seed"
    if args.media:
        manifest = (args.media / "stress-v2").read_bytes()
        launcher.SEED.mkdir()
        for name, size in json.loads(manifest).items():
            path = args.media / name
            if Path(name).name != name or path.stat().st_size != size:
                raise ValueError(f"Bad sample file {name}")
            shutil.copyfile(path, launcher.SEED / name)
        (launcher.SEED / "stress-v2").write_bytes(manifest)
    fixtures.prepare(launcher.SEED, history(args.kind))
    options = argparse.Namespace(count=300, night=args.night, channel=False, action="check")
    profile, home, _, env = launcher.isolated(options, args.rate)
    env.pop("TG_OFFLINE_SEED_STRESS_PEER")
    for key in ("WAYLAND_DISPLAY", "GPUI_HEADLESS", "DBUS_SESSION_BUS_ADDRESS"):
        env.pop(key, None)
    env.update(HOME=str(home), TMPDIR=str(home), XDG_RUNTIME_DIR=str(folder),
               XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"),
               XDG_CACHE_HOME=str(home / "cache"), XDG_STATE_HOME=str(home / "state"),
               LC_ALL="C.UTF-8", GSETTINGS_BACKEND="memory")
    command = [str(args.app.resolve()), "--root", str(home / profile), "--sample", str(launcher.SEED),
               "--night" if args.night else "--day", "--size", "1040x760", "--scale", "1"]
    log = folder / "sample.log"
    with log.open("wb") as stream, subprocess.Popen(
        command, cwd=home, env=env, stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL
    ) as proc:
        try:
            observe(proc, Path(env["TG_OFFLINE_SEED_STRESS_GATE"]), log, args.seconds)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
    if args.check_passes:
        check(log, args.kind)


def check(log, kind):
    records = [line for line in log.read_text(errors="replace").splitlines() if line.startswith("LISTPROBE ")]
    if not records:
        raise SystemExit("No counters found. Apply the matching diagnostic patch and rebuild Debug.")
    print(records[-1])
    counts = {key: int(n) for key, n in re.findall(r"(\w+)=(\d+)", records[-1])}
    if counts["deltas"] < 10:
        raise SystemExit("Not enough updates reached the visible list.")
    if kind == "clipped" and counts["visible"] < 10:
        raise SystemExit("The fixture did not generate enough unchanged previews.")
    if counts["candidatePasses"]:
        raise SystemExit("An idle row delta rendered the list.")
    if counts["passes"] != counts["deltas"] - counts["candidate"]:
        raise SystemExit("Check the passes on active row updates.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("kind", choices=("short", "clipped"))
    parser.add_argument("--rate", type=int, choices=(10, 100), default=10)
    parser.add_argument("--seconds", type=int, choices=range(5, 21), default=6)
    parser.add_argument("--night", action="store_true")
    parser.add_argument("--media", type=Path, help="Reuse a stress-chat seed directory with stress-v2")
    parser.add_argument("--check-passes", action="store_true")
    with tempfile.TemporaryDirectory(prefix="list-check-") as root:
        run(parser.parse_args(), Path(root))
