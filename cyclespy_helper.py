from pathlib import Path
import shutil
import os


def create_default_dirs(root=Path.cwd()):
    default_dir_location = Path(__file__).parent / "default_dirs" / "cyclespy_files"
    destination = Path(root / "cyclespy_files").resolve()
    print(f"Trying to copy files from {default_dir_location} to {destination}")
    shutil.copytree(default_dir_location.resolve(), destination)


def clean_builds_folder(cyclespy_files_root=Path("./cyclespy_files")):
    build_path = Path(cyclespy_files_root / "builds").resolve()
    os.rmdir(build_path)
    print(f"Removed builds directory at {build_path}")
