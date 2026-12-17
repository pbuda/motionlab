"""Install the self-contained Motion Lab skill locally without altering Codex settings."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile


def install(home):
    source = Path(__file__).resolve().parent / "skills" / "motionlab"
    parent = home / "skills"
    parent.mkdir(parents=True,exist_ok=True)
    target = parent / "motionlab"
    files = ["SKILL.md", "assets/viewer.html", "assets/page.html", "assets/controller.js",
             "scripts/ml_contract.py", "scripts/ml_core.py",
             "scripts/motionlab.py", "scripts/example.py", "scripts/audit_motion.py",
             "scripts/pack.py", "scripts/glb.py", "scripts/review.py"]
    if target.exists() or target.is_symlink():
        if target.is_dir() and all((target/f).is_file() and
                                   (target/f).read_bytes()==(source/f).read_bytes() for f in files):
            print("Already installed", target)
            return
        raise SystemExit(f"Existing skill differs. Preserve or move it before installing: {target}")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        staged = Path(tmp)/"motionlab"
        for f in files:
            (staged/f).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source/f,staged/f)
        staged.rename(target)
    print("Installed", target)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home",type=Path,default=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex"))
    install(parser.parse_args().home)
