"""MeLE INDI inventory. Only drivers built alongside our version of INDI are installable."""
import json
import os
from pathlib import Path
import sys

OPTIONAL = Path("/usr/lib/pins-indi/optional")
ENABLED = Path("/var/lib/pins-mele/indi")
SYSTEM = (Path("/usr/local/bin"), Path("/usr/bin"))
VERSION = "2.1.9"
# Package names match the Touch-N-Stars brand and mount finders. Never infer
# executable names from the package name or accept a path from the browser.
EXTRAS = {
    "indi-atik": [
        ("camera", "indi_atik_ccd", "Atik CCD"),
        ("filterwheel", "indi_atik_wheel", "Atik EFW"),
    ],
    "indi-sx": [
        ("camera", "indi_sx_ccd", "Starlight Xpress SX"),
        ("filterwheel", "indi_sx_wheel", "Starlight Xpress Filter Wheel"),
    ],
    "indi-beefocus": [("focuser", "indi_beefocus", "Bee Focuser")],
    "indi-bresserexos2": [("telescope", "indi_bresserexos2", "Bresser EXOS-2 GoTo")],
    "indi-celestronaux": [("telescope", "indi_celestron_aux", "Celestron AUX")],
}
BUNDLED = {
    "indi-asi": [
        ("camera", "indi_asi_ccd", "ZWO ASI"),
        ("camera", "indi_asi_single_ccd", "ZWO ASI Single"),
        ("filterwheel", "indi_asi_wheel", "ZWO EFW"),
        ("focuser", "indi_asi_focuser", "ZWO EAF"),
        ("rotator", "indi_asi_rotator", "ZWO CAA"),
    ],
    "indi-playerone": [
        ("camera", "indi_playerone_ccd", "Player One"),
        ("camera", "indi_playerone_single_ccd", "Player One Single"),
        ("filterwheel", "indi_playerone_wheel", "Player One EFW"),
    ],
    "indi-qhy": [
        ("camera", "indi_qhy_ccd", "QHYCCD"),
        ("focuser", "indi_qhy_focuser", "QHY Q-Focuser"),
    ],
    "indi-astroasis": [
        ("focuser", "indi_oasis_focuser", "Astroasis Oasis"),
        ("filterwheel", "indi_oasis_filter_wheel", "Astroasis Oasis Filter Wheel"),
    ],
    "indi-svbony": [("camera", "indi_svbony_ccd", "SVBONY")],
    "indi-toupbase": [
        ("camera", "indi_toupcam_ccd", "ToupTek"),
        ("filterwheel", "indi_toupcam_wheel", "ToupTek Filter Wheel"),
        ("focuser", "indi_toupcam_focuser", "ToupTek AAF"),
    ],
    "indi-gphoto": [("camera", "indi_gphoto_ccd", "gPhoto2 DSLR")],
    "indi-eqmod": [
        ("telescope", "indi_eqmod_telescope", "EQMod Mount"),
        ("telescope", "indi_azgti_telescope", "Sky-Watcher AZ-GTi"),
        ("telescope", "indi_staradventurergti_telescope", "Star Adventurer GTi"),
        ("telescope", "indi_staradventurer2i_telescope", "Star Adventurer 2i"),
    ],
}


def executable(path):
    return path.is_file() and os.access(path, os.X_OK)


def available(package, driver):
    return any(executable(folder / driver) for folder in (*SYSTEM, ENABLED / package))


def entries(installed_only=True):
    return [dict(Name=driver, Label=label, Type=kind)
            for package, group in (BUNDLED | EXTRAS).items()
            for kind, driver, label in group
            if not installed_only or available(package, driver)]


def inventory(missing_only, query):
    result = []
    for package, group in (BUNDLED | EXTRAS).items():
        matches = [row for row in group if query.strip().casefold() in
                   " ".join((package, *row, "mount" if row[0] == "telescope" else "")).casefold()]
        if not matches:
            continue
        installed = all(available(package, driver) for _, driver, _ in group)
        if installed and missing_only:
            continue
        if not installed and not staged(package):
            continue
        result.append(dict(name=package, assetName=package, architecture="amd64", version=VERSION,
                           installed=installed, installedVersion=VERSION if installed else None,
                           type=matches[0][0], label=", ".join(row[2] for row in group)))
    return result


def staged(package):
    return package in EXTRAS and all(executable(OPTIONAL / package / driver)
                                     for _, driver, _ in EXTRAS[package])


def install(package):
    if not isinstance(package, str) or not staged(package):
        raise ValueError("Unavailable MeLE driver package")
    # Publish every role of a package together. The link survives upgrades.
    ENABLED.mkdir(mode=0o755, parents=True, exist_ok=True)
    link = ENABLED / package
    target = OPTIONAL / package
    try:
        link.symlink_to(target, target_is_directory=True)
    except FileExistsError:
        if not link.is_symlink() or link.readlink() != target:
            raise ValueError("Conflicting INDI installation")
    return dict(assetName=package)


def stage(root):
    # This runs only in the build tree. Fail the build on a renamed or absent driver.
    for package, group in EXTRAS.items():
        dest = root / OPTIONAL.relative_to("/") / package
        dest.mkdir(parents=True, exist_ok=True)
        for _, driver, _ in group:
            (root / "usr/bin" / driver).rename(dest / driver)
    for group in BUNDLED.values():
        for _, driver, _ in group:
            if not executable(root / "usr/bin" / driver):
                raise ValueError(f"Missing bundled driver: {driver}")
    (root / "usr/lib/pins-indi/drivers.json").write_text(json.dumps(entries(False), indent=2))
    drop_in = root / "usr/lib/systemd/system/pins.service.d/indi-path.conf"
    paths = ":".join(str(ENABLED / package) for package in EXTRAS)
    drop_in.write_text(f"[Service]\nEnvironment=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:{paths}\n")


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
