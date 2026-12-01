"""Build the portable Windows x64 desktop application.

Use Python 3.11 or 3.12 x64 with Tk and a clean venv. From the repository root:

    python -m pip install -r tools/requirements-desktop-build.txt
    powershell -ExecutionPolicy Bypass -File tools/prepare-cpu.ps1
    python tools/build_desktop.py

Copy the complete dist/Fornax folder to the destination computer.
"""
import argparse
import importlib.metadata
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_NAMES = ("yolo11n.onnx", "clip_vitb32_visual_int8.onnx")


def copy_notices(output):
    for filename in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / filename, output)
    notices = output / "licenses"
    notices.mkdir()
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", notices / "Python.txt")
    for package in ("numpy", "onnxruntime", "pillow", "pyinstaller", "packaging",
                    "flatbuffers", "protobuf"):
        distribution = importlib.metadata.distribution(package)
        for file in distribution.files or []:
            if "licenses" in file.parts or file.name.lower().startswith(
                    ("license", "copying", "thirdpartynotices", "notice.")):
                src = distribution.locate_file(file)
                if src.is_file():
                    dest = notices / package / file
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)


def build(dist_dir, model_dir, vc_dir):
    dest = dist_dir / "Fornax"
    if dest.exists():
        raise FileExistsError(f"Choose an empty --dist-dir. {dest} already exists.")
    model_paths = [model_dir / name for name in MODEL_NAMES]
    for path in [*model_paths, vc_dir / "msvcp140.dll", ROOT / "app" / "desktop.py"]:
        if not path.is_file():
            raise FileNotFoundError(f"Missing build input: {path}. See the build script instructions.")
    icon = ROOT / "tools" / "Fornax.ico"
    dist_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fornax-build-", dir=dist_dir) as temporary:
        temp = Path(temporary)
        bundle = temp / "dist" / "Fornax"
        # Standard PyInstaller hooks collect Tcl/Tk, Pillow's image plugins,
        # NumPy's optimized kernels, and ONNX Runtime's native CPU libraries.
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--onedir", "--windowed",
            "--name", "Fornax", "--icon", str(icon), "--noupx",
            "--distpath", str(temp / "dist"), "--workpath", str(temp / "build"),
            "--specpath", str(temp), str(ROOT / "app" / "desktop.py"),
        ], check=True)
        for glob in ("msvcp140*.dll", "vcruntime140*.dll", "concrt140.dll"):
            for dll in vc_dir.glob(glob):
                shutil.copy2(dll, bundle / "_internal" / dll.name)
        (bundle / "models").mkdir()
        for model in model_paths:
            shutil.copy2(model, bundle / "models" / model.name)
        shutil.copytree(ROOT / "app" / "data", bundle / "app" / "data")
        shutil.copy2(icon, bundle / "app" / icon.name)
        copy_notices(bundle)
        bundle.rename(dest)
    return dest / "Fornax.exe"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--vc-dir", type=Path, default=ROOT / "runtime" / "python")
    args = parser.parse_args()
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        parser.error("Build this Windows x64 application with a 64-bit Windows Python.")
    exe = build(args.dist_dir.resolve(), args.model_dir.resolve(), args.vc_dir.resolve())
    print(exe)


if __name__ == "__main__":
    main()
