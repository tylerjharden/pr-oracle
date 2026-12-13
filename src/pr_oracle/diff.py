from __future__ import annotations

import re

_DIFF_GIT = re.compile(r"^diff --git a/(.+?) b/(.+)$", re.MULTILINE)
_IMPORT = re.compile(
    r"^\s*(?:from\s+([A-Za-z_][\w\.]*)\s+import|import\s+([A-Za-z_][\w\.]*))",
    re.MULTILINE,
)


def touched_paths(diff: str) -> tuple[str, ...]:
    seen: list[str] = []
    for match in _DIFF_GIT.finditer(diff):
        path = match.group(2)
        if path.startswith("/dev/"):
            path = match.group(1)
        if path.startswith("/dev/") or path in seen:
            continue
        seen.append(path)
    return tuple(seen)


def imported_modules(text: str) -> set[str]:
    found: set[str] = set()
    for match in _IMPORT.finditer(text):
        name = match.group(1) or match.group(2)
        found.add(name)
    return found


def module_path(name: str) -> str:
    return name.replace(".", "/") + ".py"


def neighbor_paths(files: dict[str, str], touched: set[str]) -> set[str]:
    neighbors: set[str] = set()
    for path in touched:
        for module in imported_modules(files.get(path, "")):
            candidate = module_path(module)
            if candidate in files and candidate not in touched:
                neighbors.add(candidate)
    for path, text in files.items():
        if path in touched or path in neighbors:
            continue
        for module in imported_modules(text):
            if module_path(module) in touched:
                neighbors.add(path)
                break
    return neighbors
