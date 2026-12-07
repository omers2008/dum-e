"""Manufacturing files for ordering the bare board: Gerbers plus drill files in one ZIP.

Only what a 2-layer board house needs to make the board; parts are soldered by hand, so there is
no BOM, placement file or paste stencil. Run after check_pcb.py reports 0 problems:
uv run --python 3.12 export_fab.py
"""

import logging
import shutil
import zipfile
from pathlib import Path

import gen_pcb
from check_netlist import run_kicad

LOGGER = logging.getLogger("export_fab")

FAB_DIR = gen_pcb.HERE / "exports" / "fab"
FAB_ZIP = gen_pcb.HERE / "exports" / f"{gen_pcb.PROJECT}-fab.zip"
FAB_LAYERS = ("F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.SilkS", "B.SilkS", "Edge.Cuts")


def export_files(board: Path, folder: Path) -> list[Path]:
    """Fresh Gerbers (zones refilled if stale, silkscreen kept off bare pads) and drill files,
    plated and unplated holes apart so the screw holes cannot come back plated."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    run_kicad("pcb", "export", "gerbers", "--check-zones", "--subtract-soldermask", "--layers",
              ",".join(FAB_LAYERS), "-o", f"{folder}/", str(board))
    run_kicad("pcb", "export", "drill", "--excellon-units", "mm", "--excellon-separate-th", "-o",
              f"{folder}/", str(board))
    return sorted(path for path in folder.iterdir() if path.is_file())


def write_zip(files: list[Path], target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.name)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    files = export_files(gen_pcb.BOARD, FAB_DIR)
    write_zip(files, FAB_ZIP)
    for path in files:
        LOGGER.info("  %s (%d bytes)", path.name, path.stat().st_size)
    LOGGER.info("wrote %s: %d files", FAB_ZIP.relative_to(gen_pcb.HERE), len(files))


if __name__ == "__main__":
    main()
