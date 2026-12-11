"""Build coordinator for compiling Inno Setup installer or generating installer packages."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.__version__ import __version__


def find_iscc() -> Path | None:
    """Locate Inno Setup Compiler executable if installed on host."""
    candidates = [
        shutil.which("iscc"),
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    ]
    for c in candidates:
        if c:
            p = Path(c)
            if p.exists():
                return p
    return None


def main() -> int:
    print("=" * 68)
    print(f" BUILDING JARVIS INSTALLER v{__version__}")
    print("=" * 68)

    root = Path.cwd()
    installer_dir = root / "installer"
    dist_dir = root / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    iss_file = installer_dir / "jarvis_setup.iss"

    # 1. Attempt Inno Setup Compilation
    iscc = find_iscc()
    if iscc:
        print(f"[1/2] Found Inno Setup Compiler at: {iscc}")
        print("[1/2] Compiling Windows installer exe...")
        res = subprocess.run([str(iscc), str(iss_file)], cwd=str(installer_dir))
        if res.returncode == 0:
            print("[SUCCESS] Inno Setup installer generated successfully!")
        else:
            print("[WARNING] Inno Setup compilation returned non-zero code.")
    else:
        print("[INFO] Inno Setup compiler (ISCC) not found in PATH or standard Program Files locations.")
        print("[INFO] Generating native Windows installer package with install.ps1 and uninstall.ps1...")

    # 2. Assemble Installer Distribution Bundle
    pkg_name = f"JARVIS-Setup-Package-v{__version__}.zip"
    pkg_path = dist_dir / pkg_name
    print(f"[2/2] Generating standalone installer package: {pkg_path.name}...")

    with zipfile.ZipFile(pkg_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(installer_dir / "install.ps1", arcname="install.ps1")
        zf.write(installer_dir / "uninstall.ps1", arcname="uninstall.ps1")
        zf.write(installer_dir / "jarvis_setup.iss", arcname="jarvis_setup.iss")
        zf.write(root / "assets" / "icon.ico", arcname="assets/icon.ico")
        zf.write(root / "assets" / "icon.png", arcname="assets/icon.png")
        zf.write(root / ".env.example", arcname=".env.example")
        zf.write(root / "README.md", arcname="README.md")

    print("=" * 68)
    print(" INSTALLER BUILD COMPLETED")
    print(f" Output: {pkg_path}")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
