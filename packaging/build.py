"""Builds the installers. Works on Linux, macOS and Windows; needs uv, and see README.md in this folder.

    python packaging/build.py windows     dist/Cky-<version>-Windows-Setup.exe
    python packaging/build.py mac         dist/Cky-<version>-Mac.dmg

--folder-only stops before the installer is made. --personal includes personal_account.py, for the author's own computer.
"""
import argparse
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
from fnmatch import fnmatch
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = Path(os.environ.get("CKY_BUILD_CACHE", ROOT.parent / "cky-build-cache"))
PYTHON = "https://releases.astral.sh/github/python-build-standalone/releases/download/20260718/cpython-3.12.13%2B20260718-{}-install_only_stripped.tar.gz"
SYSTEMS = {"mac": "aarch64-apple-darwin", "windows": "x86_64-pc-windows-msvc"}
PYTHON_SHA = {"mac": "9a1e9e06175c10efd8378b904b07fa21bd791ab3345d7cdffeb4a76c9ff55903", "windows": "0d422a1439ec308e03f47df551bc30f5994727c456e414b026d202bcda9b7c1c"}
ZIG = "ziglang==0.17.1"
SPEECH = "base.en"
SPEECH_FILES = {"model.bin", "config.json", "tokenizer.json", "vocabulary.txt"}
PACKAGE = "cky"  # the folder that holds the Python code
BUNDLE_ID = "io.github.jasonzhang443.cky"
APP = ROOT / PACKAGE
NAME, VERSION = (re.search(rf'^{word} = "(.*)"', (APP / "__init__.py").read_text(), re.M)[1] for word in ("NAME", "__version__"))

# Parts of the libraries that the app never loads. Matched against paths inside site-packages.
QT_KEEP = {"QtCore", "QtGui", "QtWidgets", "QtDBus", "QtNetwork", "QtSvg"}  # the last three are used by Qt's own plugins
DROP = ["*.pyi", "*/tests/*", "*/test/*", "*.lib", "*.h", "*.hpp", "bin/*", "Scripts/*", "pythonwin/*", "PyWin32.chm",
        "cv2/opencv_videoio_ffmpeg*", "cv2/data/*.xml", "*/__pycache__/*",
        "PySide6/include/*", "PySide6/typesystems/*", "PySide6/glue/*", "PySide6/doc/*", "PySide6/scripts/*",
        "PySide6/support/*", "PySide6/metatypes/*", "PySide6/resources/*", "PySide6/translations/*", "PySide6/qml/*",
        "PySide6/*.exe", "PySide6/*.app/*", "PySide6/opengl32sw.dll", "PySide6/lib/*", "PySide6/Qt/qml/*",
        "PySide6/Qt/libexec/*", "PySide6/Qt/metatypes/*", "PySide6/Qt/translations/*", "PySide6/Qt/resources/*",
        "PySide6/lrelease", "PySide6/lupdate", "PySide6/qml*", "PySide6/svgtoqml", "PySide6/*qml*",
        "*.framework/*Headers/*", "*.framework/Headers", "PySide6/QtNetwork.*", "PySide6/QtDBus.*", "PySide6/QtSvg.*",
        "av/*", "av.libs/*", "av-*.dist-info/*",  # see av.py in this folder
        "onnxruntime/capi/libonnxruntime.*", "onnxruntime/capi/onnxruntime.dll",  # a second copy, for programs in C
        "onnxruntime/transformers/*", "onnxruntime/quantization/*", "onnxruntime/tools/*", "onnxruntime/datasets/*",
        "rapidocr/models/*_det_*", "rapidocr/models/*_cls_*"]  # Cky finds the lines itself
PLUGINS = {"platforms", "styles", "imageformats", "iconengines"}
STDLIB_DROP = ["test", "idlelib", "tkinter", "turtledemo", "lib2to3", "ensurepip", "site-packages", "turtle.py"]


def run(*command, **more):
    print("+", *(str(c) for c in command[:6]), flush=True)
    return subprocess.run([str(c) for c in command], check=True, **more)


def download(url: str, out: Path) -> None:
    run("curl", "-sfL", "--retry", "3", "-o", out, url)


def get_python(system: str) -> Path:
    folder = CACHE / f"python-{system}"
    if not (folder / "ready").exists():
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        archive = CACHE / f"python-{system}.tar.gz"
        download(PYTHON.format(SYSTEMS[system]), archive)
        if sha256(archive.read_bytes()).hexdigest() != PYTHON_SHA[system]:
            raise SystemExit("The Python download is not the expected file.")
        with tarfile.open(archive) as t:
            t.extractall(folder, filter="tar")
        (folder / "ready").touch()
    return folder / "python"


def get_packages(system: str, extra: list[str]) -> Path:
    wanted = ROOT / f"requirements-{system}.txt"
    stamp = sha256(wanted.read_bytes() + repr(extra).encode()).hexdigest()[:12]
    folder = CACHE / f"site-{system}-{stamp}"
    if not (folder / "ready").exists():
        shutil.rmtree(folder, ignore_errors=True)
        base = ["uv", "pip", "install", "--quiet", "--target", folder, "--python-platform", SYSTEMS[system],
                "--python-version", "3.12", "--only-binary", ":all:"]
        env = {**os.environ, "MACOSX_DEPLOYMENT_TARGET": "14.0"}
        run(*base, "-r", wanted, env=env)
        if extra:
            for old in folder.glob("*yside6*"):
                shutil.rmtree(old)
            shutil.rmtree(folder / "shiboken6")
            run(*base, "--no-deps", *extra, env=env)
        (folder / "ready").touch()
    return folder


def get_speech() -> Path:
    folder = CACHE / "speech" / SPEECH
    if not (folder / "complete").exists():
        folder.mkdir(parents=True, exist_ok=True)
        for name in SPEECH_FILES:
            download(f"https://huggingface.co/Systran/faster-whisper-{SPEECH}/resolve/main/{name}", folder / name)
        (folder / "complete").touch()
    return folder


def wanted_package_file(path: str) -> bool:
    if path == "ready" or any(fnmatch(path, d) for d in DROP):
        return False
    if m := re.match(r"PySide6/(?:Qt/)?plugins/([^/]+)/", path):
        return m[1] in PLUGINS and "qpdf" not in path.lower() and "/libqpdf" not in path
    if m := re.match(r"PySide6/(?:Qt/lib/)?(?:Qt6?)([A-Za-z0-9]+)(?:\.abi3\.so|\.pyd|\.dll|\.framework/)", path):
        return "Qt" + m[1] in QT_KEEP
    return True


def copy_packages(source: Path, target: Path) -> None:
    for folder, folders, files in os.walk(source):
        for name in files + [f for f in folders if (Path(folder) / f).is_symlink()]:
            path = Path(folder) / name
            inside = path.relative_to(source).as_posix()
            if wanted_package_file(inside):
                (target / inside).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target / inside, follow_symlinks=False)


def copy_app(target: Path, personal: bool) -> None:
    skip = ["__pycache__", "speech"] + ([] if personal else ["personal_account.py"])
    shutil.copytree(APP, target / PACKAGE, ignore=shutil.ignore_patterns(*skip))
    speech = target / PACKAGE / "speech" / SPEECH
    speech.mkdir(parents=True)
    for name in SPEECH_FILES | {"complete"}:
        shutil.copy2(get_speech() / name, speech / name)
    for name in ("sitecustomize.py", "av.py"):
        shutil.copy2(HERE / name, target)
    shutil.copytree(HERE / "licenses", target / PACKAGE / "licenses")
    if (ROOT / "LICENSE").exists():
        shutil.copy2(ROOT / "LICENSE", target / PACKAGE / "LICENSE")


def compile_all(folder: Path) -> None:
    """Compiled ahead of time, so the first start is quick and nothing is written into the app later."""
    subprocess.run(["uv", "run", "--no-project", "--python", "3.12", "python", "-m", "compileall", "-q", "-j", "0",
                    "--invalidation-mode", "unchecked-hash", "-s", str(folder), str(folder)], check=False)


def zig(target: str, out: Path, *more) -> None:
    run("uvx", "--from", ZIG, "python-zig", "cc", "-target", target, "-O2", "-s", "-o", out, f'-DPACKAGE={"L" if "windows" in target else ""}"{PACKAGE}"', HERE / "launcher.c", *more)


def make_ico(png: Path, ico: Path) -> None:
    """An .ico may hold PNG pictures as they are."""
    run("uv", "run", "--no-project", "--with", "pillow", "python", "-c",
        "import sys; from PIL import Image; Image.open(sys.argv[1]).save(sys.argv[2], sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])",
        png, ico)


def make_icns(png: Path, icns: Path) -> None:
    run("uv", "run", "--no-project", "--with", "pillow", "python", "-c",
        "import sys; from PIL import Image; Image.open(sys.argv[1]).save(sys.argv[2])", png, icns)


def build_windows(work: Path, args) -> Path:
    base, out = get_python("windows"), work / NAME
    out.mkdir()
    for name in ("DLLs", "Lib"):
        shutil.copytree(base / name, out / name, ignore=lambda d, names: [
            n for n in names if n == "__pycache__" or (Path(d) == base / "Lib" and n in STDLIB_DROP)
            or n.lower().startswith(("tcl", "tk", "_tkinter", "_test"))])
    for name in ("python312.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(base / name, out)
    copy_packages(get_packages("windows", args.replace), out / "site")
    for dll in (out / "site" / "PySide6").glob("msvcp140*.dll"):  # needed by other libraries as well
        shutil.copy2(dll, out)
    copy_app(out / "site", args.personal)
    # With this file, Python ignores every Python setting and folder that the computer has of its own.
    (out / "python312._pth").write_text("Lib\nDLLs\nsite\nimport site\n")
    compile_all(out)
    ico = work / "cky.ico"
    make_ico(HERE / "icon.png", ico)
    numbers = VERSION.replace(".", ",") + ",0"
    (work / "cky.rc").write_text(f'''1 ICON "cky.ico"
1 24 "cky.manifest"
1 VERSIONINFO FILEVERSION {numbers} PRODUCTVERSION {numbers} FILEOS 0x40004 FILETYPE 1
BEGIN BLOCK "StringFileInfo" BEGIN BLOCK "040904b0" BEGIN
VALUE "FileDescription", "{NAME}"
VALUE "ProductName", "{NAME}"
VALUE "FileVersion", "{VERSION}"
VALUE "ProductVersion", "{VERSION}"
VALUE "OriginalFilename", "{NAME}.exe"
END END BLOCK "VarFileInfo" BEGIN VALUE "Translation", 0x409, 1200 END END
''')
    # The same declarations python.exe makes: which Windows it knows, and paths longer than 260 letters.
    (work / "cky.manifest").write_text('''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
<compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware></windowsSettings></application>
</assembly>
''')
    zig("x86_64-windows-gnu", out / f"{NAME}.exe", "-municode", "-Wl,--subsystem,windows",
        work / "cky.rc", base / "libs" / "python312.lib")
    for extra in out.glob("*.pdb"):
        extra.unlink()
    if args.folder_only:
        return out
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) // 1024
    setup = args.dist / f"{NAME}-{VERSION}-Windows-Setup.exe"
    slash = "/" if os.name == "nt" else "-"
    run("makensis", f"{slash}V2", *(f"{slash}D{k}={v}" for k, v in {
        "NAME": NAME, "VERSION": VERSION, "SOURCE": out, "OUTPUT": setup, "ICON": ico, "SIZE_KB": size, **({"FAST": 1} if args.fast else {})}.items()), HERE / "windows.nsi")
    return setup


def is_program(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as f:
        head = f.read(4)
    return len(head) == 4 and struct.unpack(">I", head)[0] in (0xCFFAEDFE, 0xCAFEBABE) and path.suffix != ".class"


def sign_mac(app: Path) -> None:
    """Signs with a Developer ID if one is given, else with the project's own certificate, else with none.

    Claude Code's program is left exactly as Anthropic signed it, which its terms require.
    """
    identity = os.environ.get("CKY_MAC_IDENTITY")  # "Developer ID Application: Name (TEAM)", in the Mac's keychain
    if identity:
        rights = ["--options", "runtime", "--timestamp", "--entitlements", HERE / "mac-entitlements.plist"]
        for f in sorted(app.rglob("*"), key=lambda p: -len(p.parts)):
            if is_program(f) and "_bundled" not in f.parts and f.parent.name != "MacOS":
                run("codesign", "--force", "--options", "runtime", "--timestamp", "--sign", identity, f)
        run("codesign", "--force", *rights, "--sign", identity, app)
        return
    own = os.environ.get("CKY_MAC_CERT")  # a PEM file with a self-made certificate and its key, see README.md
    if own and shutil.which("rcodesign"):
        # The same certificate every time lets macOS see an update as the same app and keep its permissions.
        run("rcodesign", "sign", "--pem-source", own, "--binary-identifier", BUNDLE_ID, "--shallow", app)
    elif shutil.which("codesign"):
        run("codesign", "--force", "--sign", "-", "--identifier", BUNDLE_ID, app)
    else:
        run("rcodesign", "sign", "--binary-identifier", BUNDLE_ID, "--shallow", app)


def build_mac(work: Path, args) -> Path:
    base, disk = get_python("mac"), work / "disk"
    app = disk / f"{NAME}.app"
    inside = app / "Contents"
    (inside / "MacOS").mkdir(parents=True)
    lib = inside / "Resources" / "python" / "lib"
    source = base / "lib"
    shutil.copytree(source / "python3.12", lib / "python3.12", symlinks=True, ignore=lambda d, names: [
        n for n in names if n == "__pycache__" or (Path(d) == source / "python3.12" and (n in STDLIB_DROP or n.startswith("config-")))
        or n.startswith(("_tkinter", "_test"))])
    shutil.copy2(source / "libpython3.12.dylib", lib)
    site = lib / "python3.12" / "site-packages"
    copy_packages(get_packages("mac", []), site)
    copy_app(site, args.personal)
    compile_all(lib)
    make_icns(HERE / "icon.png", inside / "Resources" / f"{NAME}.icns")
    (inside / "PkgInfo").write_text("APPL????")
    (inside / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": NAME, "CFBundleIconFile": NAME, "CFBundlePackageType": "APPL",
        "CFBundleInfoDictionaryVersion": "6.0", "CFBundleVersion": VERSION, "CFBundleShortVersionString": VERSION,
        "LSMinimumSystemVersion": "14.0", "LSApplicationCategoryType": "public.app-category.productivity",
        "LSArchitecturePriority": ["arm64"], "NSHighResolutionCapable": True, "NSPrincipalClass": "NSApplication",
        "NSMicrophoneUsageDescription": f"{NAME} listens for what you ask it to do. Speech is turned into text on this Mac.",
        "NSAppleEventsUsageDescription": f"{NAME} works in other apps when you ask it to."}))
    zig("aarch64-macos.14.0", inside / "MacOS" / NAME)
    sign_mac(app)
    if args.folder_only:
        return app
    os.symlink("/Applications", disk / "Applications")
    out = args.dist / f"{NAME}-{VERSION}-Mac.dmg"
    out.unlink(missing_ok=True)
    if sys.platform == "darwin":
        for wait in (5, 15, 30, None):  # now and then it says "Resource busy" and works a moment later
            try:
                run("hdiutil", "create", "-volname", NAME, "-srcfolder", disk, "-format", "ULMO", "-ov", out)
                break
            except subprocess.CalledProcessError:
                if wait is None:
                    raise
                time.sleep(wait)
    else:
        sys.path.insert(0, str(HERE))
        import dmg
        dmg.make(disk, NAME, out)
    if os.environ.get("CKY_MAC_NOTARY_PROFILE"):  # made once with: xcrun notarytool store-credentials
        run("xcrun", "notarytool", "submit", out, "--wait", "--keychain-profile", os.environ["CKY_MAC_NOTARY_PROFILE"])
        run("xcrun", "stapler", "staple", out)
    return out


if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("system", choices=SYSTEMS)
    ask.add_argument("--folder-only", action="store_true")
    ask.add_argument("--fast", action="store_true", help="a larger Windows installer, made in a tenth of the time")
    ask.add_argument("--personal", action="store_true")
    ask.add_argument("--replace", nargs="*", default=[], help="other Qt versions, only for testing under Wine")
    ask.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = ask.parse_args()
    args.dist = args.dist.resolve()
    args.dist.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    work = CACHE / f"work-{args.system}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    made = (build_windows if args.system == "windows" else build_mac)(work, args)
    print("Made", made)
    if made.is_file():
        print("SHA-256", sha256(made.read_bytes()).hexdigest(), f"{made.stat().st_size / 1e6:.0f} MB")
