"""MeLE ASTAP data only. No package scripts, arbitrary URLs or client-supplied paths."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

DATA = Path("/usr/share/astap/data")
BASE = "https://downloads.sourceforge.net/project/astap-program/star_databases/"
# Official Linux archives linked at https://www.hnsky.org/astap.htm.
# Download bytes, unpacked tile bytes, SHA-256. Update together on package changes.
CATALOGS = {
    "D05": (101228792, 108830225, "e00b276e86c5673aef862d4fa093e739bd58cad267af916756409770fd0bd8eb"),
    "D20": (392915880, 422762340, "9ae31902423ed51bbab431db78f703b77a44169b76a66789f5dbf65e83f3baa7"),
    "D50": (866752764, 951326950, "f3afbd345c05685c2ea3988f584f08f8ded8a9760f73c111f988d1fa2a2cc39e"),
    "D80": (1213392756, 1332217055, "fda9ecd2f43969b3b2a767e36be472c3661e521e4d3fb8549216f8ff521b616e"),
    "G05": (101323692, 105388420, "f4a93403a0c23ac3ca0e05d0fe91080b0f0a21739aa9fabd20bc0dd5e4f77099"),
    "W08": (276144, 495184, "523131fbf448c547d42051df5d23aea7e92b0ca75484043abb35cd128da7beed"),
}


def url(code):
    name = "w08_star_database_mag08_astap" if code == "W08" else code.lower() + "_star_database"
    return BASE + name + ".deb"


def names(code):
    # Tile counts by declination band from the packaged file lists.
    if code == "W08":
        return ["w08_0101.001"]
    if code == "G05":
        bands = [1, 4, 8, 12, 16, 20, 24, 28, 32]
    else:
        bands = [1, 3, 9, 15, 21, 27, 33, 38, 43, 48, 52, 56, 60, 63, 65, 67, 68, 69]
    return [f"{code.lower()}_{row:02}{column:02}.{2 * sum(bands)}"
            for row, count in enumerate(bands + bands[::-1], 1)
            for column in range(1, count + 1)]


def inspect(code, directory):
    expected = names(code)
    count = size = 0
    for name in expected:
        path = directory / name
        try:
            info = path.stat()
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and info.st_size and os.access(path, os.R_OK):
            count += 1
            size += info.st_size
    archive, unpacked, _ = CATALOGS[code]
    installed = count == len(expected) and size == unpacked
    return dict(databaseId=code, label=code, description=f"{archive / 1048576:.1f} MiB",
                downloadUrl=url(code), installed=installed, fileCount=count,
                expectedFiles=len(expected), downloadBytes=archive,
                requiredBytes=archive + unpacked + 32 * 1048576)


def preflight(code):
    if not isinstance(code, str) or code not in CATALOGS:
        raise ValueError("Unknown ASTAP database")
    item = inspect(code, DATA)
    if item["installed"]:
        raise FileExistsError("ASTAP database already installed")
    if shutil.disk_usage(DATA).free < item["requiredBytes"]:
        raise ValueError(f"Insufficient space / Speicherplatz fehlt ({item['requiredBytes'] // 1048576} MiB)")
    return item


@contextmanager
def download(code):
    # Keep network access unprivileged. Never pass the admin code to a mirror.
    args = ["/usr/bin/curl", "-q", "-fsSL", "--proto", "=https", "--max-time", "1800",
            "--connect-timeout", "20", "--max-filesize", str(CATALOGS[code][0]), url(code)]
    identity = dict(user="nobody", group="nogroup", extra_groups=[]) if os.geteuid() == 0 else {}
    with subprocess.Popen(args, stdout=subprocess.PIPE, env={}, cwd="/", **identity) as proc:
        try:
            yield proc.stdout
            if proc.wait():
                raise ValueError("ASTAP download failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def receive(code, stream, archive, report):
    total, _, digest = CATALOGS[code]
    sha = hashlib.sha256()
    received = 0
    with archive.open("xb") as out:
        while chunk := stream.read(1024 * 1024):
            received += len(chunk)
            if received > total:
                raise ValueError("Unexpected ASTAP archive size")
            out.write(chunk)
            sha.update(chunk)
            report(dict(progressPhase="downloading", progressBytes=received, progressTotalBytes=total,
                        progressPercent=received * 100 // total))
    if received != total or sha.hexdigest() != digest:
        raise ValueError("ASTAP SHA-256 mismatch")


def publish(code, source, backup):
    # Rename on the same filesystem. Back up directory entries, never write through symlinks.
    replaced = []
    try:
        for name in names(code):
            tile = source / name
            if tile.is_symlink() or not tile.is_file():
                raise ValueError("Invalid ASTAP tile")
            tile.chmod(0o644)
            target = DATA / name
            if target.is_symlink() or target.is_file():
                target.replace(backup / name)
            replaced.append(target)
            tile.replace(target)
        if not inspect(code, DATA)["installed"]:
            raise ValueError("Incomplete ASTAP installation")
    except Exception:
        for target in reversed(replaced):
            old = backup / target.name
            if old.is_symlink() or old.exists():
                old.replace(target)
            elif target.is_file():
                target.unlink()
        raise


def install(code, report, stream=None):
    preflight(code)
    with tempfile.TemporaryDirectory(dir=DATA) as work:
        root = Path(work)
        archive = root / "catalog.deb"
        if stream is None:
            with download(code) as response:
                receive(code, response, archive, report)
        else:
            receive(code, stream, archive, report)
        report(dict(progressPhase="installing"))
        subprocess.run(["/usr/bin/dpkg-deb", "-x", str(archive), str(root)], check=True,
                       stdout=subprocess.DEVNULL, timeout=300)
        source = root / "opt/astap"
        if not inspect(code, source)["installed"]:
            raise ValueError("Incomplete ASTAP archive")
        report(dict(progressPhase="finalizing"))
        publish(code, source, root)
    return dict(progressPhase="complete", progressPercent=100)


if __name__ == "__main__":
    if sys.argv[1:] == ["check-d20"]:
        sys.exit(0 if inspect("D20", DATA)["installed"] else 1)
    elif sys.argv[1:] == ["fetch-d20"]:
        install("D20", lambda update: None)
    elif sys.argv[1:] == ["install-d20"]:
        install("D20", lambda update: None, sys.stdin.buffer)
    else:
        sys.exit(2)
