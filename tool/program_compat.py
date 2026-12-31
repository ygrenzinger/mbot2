"""Offline compatibility checks for programs uploaded to CyberPi MicroPython."""

import ast

ALLOWED_MODULES = frozenset(
    {
        "cyberpi",
        "mbot2",
        "event",
        "time",
        "math",
        "random",
        "sys",
        "uos",
        "machine",
        "binascii",
        "ujson",
        "threading",
    }
)


def check(source: bytes, filename: str = "<program>") -> None:
    """Reject imports and known CPython-only constructs unsupported on CyberPi."""
    tree = ast.parse(source.decode("utf-8"), filename=filename)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module = alias.name.split(".", 1)[0]
                if module not in ALLOWED_MODULES:
                    raise ValueError(
                        f"{filename}:{node.lineno}: module {alias.name!r} "
                        "is not available on CyberPi MicroPython"
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                raise ValueError(
                    f"{filename}:{node.lineno}: relative imports are not supported"
                )
            module = (node.module or "").split(".", 1)[0]
            if module not in ALLOWED_MODULES:
                raise ValueError(
                    f"{filename}:{node.lineno}: module {node.module!r} "
                    "is not available on CyberPi MicroPython"
                )
        elif isinstance(node, ast.Call):
            if (
                isinstance(node.func, ast.Name)
                and node.func.id == "next"
                and (len(node.args) > 1 or node.keywords)
            ):
                raise ValueError(
                    f"{filename}:{node.lineno}: two-argument next() is "
                    "unsupported on CyberPi MicroPython; use an explicit loop"
                )
