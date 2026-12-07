"""Check the generated schematic: KiCad ERC, then every net against design.py.

ERC alone passes a label with the wrong name, so the netlist KiCad exports is compared with
design.expected_connections(), in both directions. Run: uv run --python 3.12 check_netlist.py
"""

import logging
import subprocess
import sys
from pathlib import Path

from design import expected_connections
from sexpr import Node, child, children, parse

LOGGER = logging.getLogger("check_netlist")

HERE = Path(__file__).resolve().parent
SCHEMATIC = HERE / "table-remote.kicad_sch"
EXPORTS = HERE / "exports"
KICAD_CLI = str(Path.home() / "Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
SHEET_PREFIX = "/"
UNCONNECTED_PREFIX = "unconnected-"
# ERC checks about the machine's library tables, not about the circuit.
LIBRARY_SETUP_CHECKS = ("[lib_symbol_issues]", "[footprint_link_issues]")


def run_kicad(*args: str) -> str:
    # Launched through /bin/sh on purpose: on this Mac a direct posix_spawn of kicad-cli from
    # Python is killed with SIGKILL, while the same binary started by a shell runs fine.
    command = ["/bin/sh", "-c", 'exec "$0" "$@"', KICAD_CLI, *args]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"kicad-cli {' '.join(args)} failed:\n{result.stdout}{result.stderr}")
    return result.stdout


def _net_name(net: Node) -> str:
    name = str(child(net, "name")[1])
    return name.removeprefix(SHEET_PREFIX)


def actual_connections(netlist: Node) -> dict[str, set[str]]:
    """Net name -> 'REF:pin' set from a KiCad S-expression netlist, minus unconnected pins."""
    nets: dict[str, set[str]] = {}
    for net in children(child(netlist, "nets"), "net"):
        name = _net_name(net)
        if name.startswith(UNCONNECTED_PREFIX):
            continue
        nodes = {
            f"{child(node, 'ref')[1]}:{child(node, 'pin')[1]}"
            for node in children(net, "node")
            if not str(child(node, "ref")[1]).startswith("#")
        }
        if nodes:
            nets[name] = nodes
    return nets


def compare(expected: dict[str, set[str]], actual: dict[str, set[str]]) -> list[str]:
    problems = [
        f"net {name}: expected {sorted(pins)}, got {sorted(actual.get(name, set()))}"
        for name, pins in expected.items()
        if actual.get(name) != pins
    ]
    problems += [f"unexpected net {name}: {sorted(pins)}" for name, pins in actual.items()
                 if name not in expected]
    return problems


def check_erc() -> list[str]:
    report = EXPORTS / "erc.rpt"
    run_kicad("sch", "erc", "--severity-all", "-o", str(report), str(SCHEMATIC))
    text = report.read_text(encoding="utf-8")
    summary = [line for line in text.splitlines() if "ERC messages" in line or "Errors" in line]
    LOGGER.info("ERC: %s", " | ".join(summary) or "no summary line")
    findings = [line for line in text.splitlines() if line.startswith("[")]
    setup = [line for line in findings if line.startswith(LIBRARY_SETUP_CHECKS)]
    if setup:
        LOGGER.info(
            "ERC: %d library-table warnings skipped (the table_remote footprint library "
            "comes with the board layout)",
            len(setup),
        )
    return [f"ERC {line}" for line in findings if line not in setup]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    EXPORTS.mkdir(exist_ok=True)
    netlist_path = EXPORTS / "table-remote.net"
    run_kicad("sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(netlist_path),
              str(SCHEMATIC))
    actual = actual_connections(parse(netlist_path.read_text(encoding="utf-8")))
    problems = compare(expected_connections(), actual) + check_erc()
    run_kicad("sch", "export", "pdf", "-o", str(EXPORTS / "table-remote-schematic.pdf"),
              str(SCHEMATIC))
    run_kicad("sch", "export", "svg", "-o", str(EXPORTS), str(SCHEMATIC))
    for problem in problems:
        LOGGER.error(problem)
    LOGGER.info("%d nets checked, %d problems", len(actual), len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
