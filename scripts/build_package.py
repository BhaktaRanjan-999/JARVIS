"""Automated production packaging script for JARVIS Windows desktop release."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.__version__ import __version__


def compute_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def main() -> int:
    print("=" * 68)
    print(f" BUILDING JARVIS PRODUCTION RELEASE v{__version__}")
    print("=" * 68)

    root = Path.cwd()
    dist_dir = root / "dist"
    build_dir = root / "build"
    app_dist_dir = dist_dir / "JARVIS"

    # 1. Clean previous build artifacts
    if app_dist_dir.exists():
        print(f"[1/5] Cleaning existing build directory: {app_dist_dir}")
        shutil.rmtree(app_dist_dir, ignore_errors=True)

    # 2. Invoke PyInstaller
    print("[2/5] Compiling application using PyInstaller...")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "jarvis.spec",
    ]
    res = subprocess.run(cmd, cwd=str(root))
    if res.returncode != 0:
        print("[ERROR] PyInstaller build failed!")
        return 1

    # 3. Verify output
    target_exe = app_dist_dir / "JARVIS.exe"
    if not target_exe.exists():
        print(f"[ERROR] Target executable not found at {target_exe}")
        return 1
    print(f"[3/5] Verified executable created at {target_exe}")

    # 4. Copy auxiliary production assets
    print("[4/5] Preparing distribution assets...")
    shutil.copy(root / ".env.example", app_dist_dir / ".env.example")
    shutil.copy(root / "README.md", app_dist_dir / "README.md")
    if (root / "assets").exists():
        shutil.copytree(root / "assets", app_dist_dir / "assets", dirs_exist_ok=True)
    if (root / "plugins").exists():
        shutil.copytree(root / "plugins", app_dist_dir / "plugins", dirs_exist_ok=True)

    # 5. Create compressed release bundle
    zip_name = f"JARVIS-v{__version__}-windows-x64.zip"
    zip_path = dist_dir / zip_name
    print(f"[5/5] Creating release archive: {zip_path.name}...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in app_dist_dir.rglob("*"):
            if file.is_file():
                arcname = file.relative_to(dist_dir)
                zf.write(file, arcname=arcname)

    checksum = compute_sha256(zip_path)
    print("=" * 68)
    print(f" BUILD SUCCESSFUL!")
    print(f" Release Bundle: {zip_path}")
    print(f" Size:           {zip_path.stat().st_size / (1024 * 1024):.2f} MB")
    print(f" SHA-256:        {checksum}")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
