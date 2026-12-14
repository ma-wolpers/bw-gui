"""Name resolution shared by ``filesystem_guard`` and its error checks (no rules here).

Maps the names a module binds through its imports to qualified names, so a call such as
``sp.run`` reads as ``subprocess.run`` and ``Image.open`` as ``PIL.Image.open``.
"""

from __future__ import annotations

import ast

__all__ = ["dotted_parts", "import_aliases", "qualified_name"]


def import_aliases(tree: ast.Module) -> tuple[dict[str, str], set[str]]:
    """Map local names to the qualified names they import; also the top-level modules."""
    aliases: dict[str, str] = {}
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                modules.add(top)
                aliases[alias.asname or top] = alias.name if alias.asname else top
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module.split(".")[0])
            for alias in node.names:
                aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return aliases, modules


def dotted_parts(node: ast.AST) -> list[str] | None:
    """``a.b.c`` -> ``["a", "b", "c"]``; ``None`` if the chain does not end in a name."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return parts[::-1]


def qualified_name(func: ast.AST, aliases: dict[str, str]) -> str | None:
    """Qualified name of a callable through the module's imports (builtin ``open`` too)."""
    parts = dotted_parts(func)
    if not parts:
        return None
    if parts[0] in aliases:
        return ".".join([aliases[parts[0]], *parts[1:]])
    return "open" if parts == ["open"] else None
