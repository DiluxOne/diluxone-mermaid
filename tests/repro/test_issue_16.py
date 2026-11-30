import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

SCRIPT = """
import { lint } from './src/lint.mjs';
const code = JSON.parse(process.argv[1]);
process.stdout.write(JSON.stringify(lint(code, { fix: true })));
"""

CASES = {
    "end_and_End": "flowchart TD\n  A --> end\n  End --> C\n",
    "No_accent_and_plain": "flowchart TD\n  Nó --> X\n  No --> Y\n",
    "Acao_accent_and_plain": "flowchart TD\n  Ação --> X\n  Acao --> Y\n",
    "two_accents_same_translit": "flowchart TD\n  ação --> X\n  acão --> Y\n",
}


def endpoints(code):
    ids = []
    for line in code.splitlines()[1:]:
        ids.extend(part.strip() for part in line.split("-->"))
    return ids


@pytest.mark.parametrize("name", CASES)
def test_fix_keeps_distinct_nodes_distinct(name):
    code = CASES[name]
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT, json.dumps(code)],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    fixed = json.loads(proc.stdout)["fixed"]
    # the reporter expects the diagram's structure to survive --fix:
    # four different nodes before, four different nodes after
    assert len(set(endpoints(code))) == 4
    assert len(set(endpoints(fixed))) == 4, f"nodes merged:\n{fixed}"
