"""Jeder Import im Paket muss auflösbar sein, auch die erst in Methoden ausgeführten."""
import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_all_imports_resolve():
    missing = []
    for package in ('wanmonitor', 'unifi_core'):
        for file in (ROOT / package).rglob('*.py'):
            parts = file.relative_to(ROOT).with_suffix('').parts
            parent = '.'.join(parts[:-1])  # Paket, in dem die Datei liegt (bei __init__.py das Paket selbst)
            for node in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                base = importlib.util.resolve_name('.' * node.level + (node.module or ''), parent)
                if importlib.util.find_spec(base) is None:
                    missing.append(f'{file.name}:{node.lineno} {base}')
                    continue
                if node.module is None:
                    for alias in node.names:
                        if importlib.util.find_spec(f'{base}.{alias.name}') is None and not hasattr(importlib.import_module(base), alias.name):
                            missing.append(f'{file.name}:{node.lineno} {base}.{alias.name}')
    assert not missing, missing
