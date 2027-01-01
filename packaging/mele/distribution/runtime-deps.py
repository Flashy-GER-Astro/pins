"""Identify Ubuntu runtime packages using the libraries selected by the loader."""
import os
from pathlib import Path
import re
import subprocess

indi = Path("artifacts/indi-debroot")
drivers = Path("artifacts/mele-drivers/package/usr")
native = Path("/opt/pins-native/lib")
paths = [native, drivers / "lib/pins-indi", indi / "lib/usr/lib",
         indi / "lib/usr/lib/x86_64-linux-gnu"]
env = dict(os.environ, LC_ALL="C", LD_LIBRARY_PATH=":".join(str(p.resolve()) for p in paths))
files = [*native.glob("*.so*"), *(indi / "runtime/usr/bin").glob("*"),
         *(drivers / "bin").glob("indi_*"),
         *(drivers / "lib/pins-indi/optional").glob("*/indi_*"),
         Path("artifacts/publish/linux-x64/libOpenCvSharpExtern.so")]

system = set()
for file in sorted({p.resolve() for p in files}):
    if file.is_dir():
        continue
    with file.open("rb") as stream:
        if stream.read(4) != b"\x7fELF":
            continue
    output = subprocess.check_output(["ldd", file], env=env, text=True)
    if "=> not found" in output:
        raise SystemExit(f"Unresolved dependency for {file}\n{output}")
    for path in re.findall(r"=> (/\S+) \(", output):
        resolved = Path(path).resolve()
        if resolved.is_relative_to("/usr/lib"):
            system.add(str(resolved))

if not system:
    raise SystemExit("No runtime dependencies detected")
# Noble can register pre-usrmerge paths under /lib even when realpath uses /usr/lib.
packages = set()
pending = set(system)
for prefix in ("/usr", ""):
    if not pending:
        break
    query = [prefix + path[4:] for path in sorted(pending)]
    result = subprocess.run(["dpkg-query", "-S", *query], capture_output=True, text=True)
    for line in result.stdout.splitlines():
        owner, _, path = line.partition(": ")
        canonical = path if prefix else "/usr" + path
        if canonical in pending:
            packages.add(owner.split(":", 1)[0])
            pending.remove(canonical)
if pending:
    raise SystemExit(f"No Ubuntu package found for {sorted(pending)}")
if not all(re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", name) for name in packages):
    raise SystemExit("Unexpected dpkg-query output")
print(", ".join(sorted(packages)))
