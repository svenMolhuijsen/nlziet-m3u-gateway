"""The layering as a test: which package may import which.

    domain    <- ports    <- services    <- web     <- app (composition root)
                 ports    <- adapters    <----------- app

The domain knows nothing. Services talk to the outside world only through the
ports (Protocols), so they can be tested with plain fakes. Adapters implement
ports and never reach up into services or the web layer. The web layer drives
services and never constructs adapters; only `app.py` wires real adapters in.
A change that breaks this fails here, before review.
"""

from __future__ import annotations

import ast
import pathlib
import unittest

PACKAGE = pathlib.Path(__file__).resolve().parents[1]

ALLOWED = {
    "domain": {"domain"},
    "ports": {"domain", "ports"},
    "services": {"domain", "ports", "services"},
    "adapters": {"domain", "ports", "adapters"},
    "web": {"domain", "ports", "services", "web"},
    "tools": {"domain", "ports", "services", "adapters", "web", "tools"},
}


def layer_of(path: pathlib.Path) -> str | None:
    rel = path.relative_to(PACKAGE)
    if rel.parts[0] == "tests":
        return None
    if len(rel.parts) == 1:
        return rel.stem if rel.stem in ALLOWED else None  # ports.py; app.py/config.py are roots
    return rel.parts[0]


def internal_imports(path: pathlib.Path) -> set[str]:
    """The top-level tvtolk packages a module imports, resolved from relative imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    rel = path.relative_to(PACKAGE).with_suffix("")
    here = list(rel.parts[:-1])
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = here[: len(here) - (node.level - 1)] if node.level > 1 else here
                parts = base + (node.module.split(".") if node.module else [])
                if not parts:  # `from .. import x` at the package root
                    parts = [alias.name for alias in node.names]
            elif node.module and node.module.startswith("tvtolk"):
                parts = node.module.split(".")[1:]
            else:
                continue
            if parts:
                found.add(parts[0])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("tvtolk."):
                    found.add(alias.name.split(".")[1])
    return found


class ArchitectureTests(unittest.TestCase):
    def test_layers_only_import_downwards(self):
        problems = []
        for path in sorted(PACKAGE.rglob("*.py")):
            layer = layer_of(path)
            if layer is None:
                continue
            for target in internal_imports(path) - ALLOWED[layer]:
                if target in ALLOWED or target in {"app", "config"}:
                    problems.append(f"{path.relative_to(PACKAGE)} ({layer}) imports {target}")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_only_the_composition_root_builds_adapters(self):
        users = [
            str(path.relative_to(PACKAGE))
            for path in PACKAGE.rglob("*.py")
            if layer_of(path) not in (None, "adapters", "tools")
            and "adapters" in internal_imports(path)
        ]
        self.assertEqual(users, [])


if __name__ == "__main__":
    unittest.main()
