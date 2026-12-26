"""Build, launch-test and archive CopyCheck on the current operating system."""

import argparse
import platform
import plistlib
import shutil
import subprocess
import sys
import sysconfig
import tarfile
from importlib.metadata import distribution
from pathlib import Path

from PIL import Image

from copycheck import __version__


def copy_notices():
    folder = Path("build/notices")
    shutil.copytree("licenses", folder, dirs_exist_ok=True)
    shutil.copy("LICENSE", folder)
    python = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not python.exists():
        python = Path(sys.base_prefix) / "LICENSE.txt"
    shutil.copy(python, folder / "Python.txt")
    package = distribution("pyinstaller")
    license_file = next(file for file in package.files if file.name == "COPYING.txt")
    shutil.copy(package.locate_file(license_file), folder / "PyInstaller.txt")


def build(universal2=False):
    mac = sys.platform == "darwin"
    windows = sys.platform == "win32"
    if universal2 and not mac:
        raise SystemExit("--universal2 requires macOS and a universal2 Python installation")
    copy_notices()
    options = [
        "--noconfirm",
        "--windowed",
        "--onedir",
        "--name",
        "CopyCheck",
        "--add-data",
        "copycheck/logo.png:copycheck",
        "--add-data",
        "build/notices:licenses",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "tkinter",
    ]
    if mac or windows:
        image = "build/logo.icns" if mac else "build/logo.ico"
        with Image.open("copycheck/logo.png") as source:
            source.save(image)
        options += ["--icon", image]
    if mac:
        options += ["--osx-bundle-identifier", "io.github.jianjiang998-lab.CopyCheck"]

    if universal2:
        options += ["--target-arch", "universal2"]
        # The python.org framework also ships the library used by _hashlib.
        crypto = Path(sys.base_prefix) / "lib/libcrypto.3.dylib"
        if crypto.is_file():
            options += ["--add-binary", f"{crypto}:."]

    subprocess.run([sys.executable, "-m", "PyInstaller", *options, "desktop.py"], check=True)
    dist = Path("dist")
    bundle = dist / ("CopyCheck.app" if mac else "CopyCheck")
    binary = bundle / ("CopyCheck.exe" if windows else "CopyCheck")
    if mac:
        binary = bundle / "Contents/MacOS/CopyCheck"
        plist = bundle / "Contents/Info.plist"
        info = plistlib.loads(plist.read_bytes())
        info.update(
            CFBundleShortVersionString=__version__,
            CFBundleVersion=__version__,
            CFBundleLocalizations=["en", "zh-Hans"],
        )
        plist.write_bytes(plistlib.dumps(info))
        subprocess.run(["codesign", "--force", "--sign", "-", bundle], check=True)
        subprocess.run(["codesign", "--verify", "--deep", "--strict", bundle], check=True)
    subprocess.run([binary.resolve(), "--self-test"], timeout=60, check=True)

    system = "macOS" if mac else platform.system()
    arch = platform.machine().lower().replace("amd64", "x86_64")
    if universal2:
        subprocess.run(["lipo", binary, "-verify_arch", "arm64", "x86_64"], check=True)
        arch = "universal2"
    name = str(dist / f"CopyCheck-{__version__}-{system}-{arch}")
    if mac:
        subprocess.run(["ditto", "-c", "-k", "--keepParent", bundle, name + ".zip"], check=True)
    elif windows:
        shutil.make_archive(name, "zip", dist, bundle.name)
    else:
        with tarfile.open(name + ".tar.gz", "w:gz") as archive:
            archive.add(bundle, arcname=bundle.name)
    print(f"Built and tested {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--universal2", action="store_true", help="Build for Intel and Apple silicon"
    )
    build(parser.parse_args().universal2)
