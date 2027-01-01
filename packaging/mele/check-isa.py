"""Reject packages that require more than x86-64-v2, including vendor binaries."""
import os
from pathlib import Path
import re
import subprocess
import sys


def audit(root):
    count = 0
    incompatible = []
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            header = stream.read(20)
        # ELF64, little endian, EM_X86_64. Other architectures can be SDK data.
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
            continue
        notes = subprocess.check_output(
            ["readelf", "-nW", path], env=dict(os.environ, LC_ALL="C"), text=True
        )
        count += 1
        if re.search(r"x86 ISA needed:[^\n]*x86-64-v[34]", notes):
            incompatible.append(str(path.relative_to(root)))
    if not count:
        raise SystemExit(f"No amd64 ELF files found under {root}")
    if incompatible:
        raise SystemExit(f"{len(incompatible)} files require more than x86-64-v2:\n"
                         + "\n".join(incompatible))
    print(f"Checked ISA requirements of {count} amd64 ELF files")


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
