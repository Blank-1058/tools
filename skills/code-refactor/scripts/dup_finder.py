"""Duplicate class detector for Python projects.

Scans all .py files, extracts class definitions with their methods and attributes,
then computes Jaccard similarity between each pair. Outputs pairs above the threshold
as a JSON report.

Usage:
    python dup_finder.py <project_root> <output_json> [--threshold 0.7] [--include-paths path1,path2,...]
"""

import ast
import json
import sys
from pathlib import Path


class ClassInfo:
    def __init__(self, name, methods, attrs, filepath, lineno):
        self.name = name
        self.methods = set(methods)
        self.attrs = set(attrs)
        self.filepath = filepath
        self.lineno = lineno
        self.line_count = 0  # will be set later


def extract_classes(filepath):
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        source = f.read()
    try:
        tree = ast.parse(source, filename=str(filepath))
    except SyntaxError:
        return []

    classes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            methods = []
            for n in node.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.append(n.name)

            attrs = []
            # Class-level assignments
            for n in node.body:
                if isinstance(n, ast.Assign):
                    for target in n.targets:
                        if isinstance(target, ast.Name):
                            attrs.append(target.id)

            # Instance attributes from __init__
            for n in node.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "__init__":
                    for stmt in ast.walk(n):
                        if isinstance(stmt, ast.Assign):
                            for target in stmt.targets:
                                if (
                                    isinstance(target, ast.Attribute)
                                    and isinstance(target.value, ast.Name)
                                    and target.value.id == "self"
                                ):
                                    attrs.append(target.attr)

            # Estimate line count
            end_lineno = node.end_lineno if hasattr(node, "end_lineno") and node.end_lineno else node.lineno + 1
            line_count = end_lineno - node.lineno

            classes.append(
                ClassInfo(node.name, methods, attrs, str(filepath), node.lineno)
            )
            classes[-1].line_count = line_count

    return classes


def compute_similarity(c1, c2):
    set1 = c1.methods.union(c1.attrs)
    set2 = c2.methods.union(c2.attrs)
    if not set1 and not set2:
        return 1.0 if c1.name == c2.name else 0.0
    return len(set1 & set2) / len(set1 | set2)


def main():
    if len(sys.argv) < 3:
        print("Usage: dup_finder.py <project_root> <output_json> [--threshold 0.7]")
        sys.exit(1)

    project_root = sys.argv[1]
    output_json = sys.argv[2]
    threshold = 0.7
    include_paths = None
    if len(sys.argv) >= 5 and sys.argv[3] == "--threshold":
        threshold = float(sys.argv[4])
    if "--include-paths" in sys.argv:
        idx = sys.argv.index("--include-paths")
        include_paths = [p.strip() for p in sys.argv[idx + 1].split(",") if p.strip()]

    all_classes = []
    for pyfile in Path(project_root).rglob("*.py"):
        # Skip virtual environments and cache dirs
        parts = str(pyfile).replace("\\", "/")
        if any(
            skip in parts
            for skip in ("site-packages", ".venv", "venv", "__pycache__", ".refactor_analysis", "node_modules")
        ):
            continue
        # Filter by include-paths if specified
        if include_paths:
            rel = str(pyfile.relative_to(project_root)).replace("\\", "/")
            if not any(rel.startswith(p) for p in include_paths):
                continue
        all_classes.extend(extract_classes(pyfile))

    duplicates = []
    for i, c1 in enumerate(all_classes):
        for c2 in all_classes[i + 1 :]:
            sim = compute_similarity(c1, c2)
            if sim >= threshold:
                duplicates.append(
                    {
                        "class1": c1.name,
                        "file1": c1.filepath,
                        "lineno1": c1.lineno,
                        "line_count1": c1.line_count,
                        "class2": c2.name,
                        "file2": c2.filepath,
                        "lineno2": c2.lineno,
                        "line_count2": c2.line_count,
                        "similarity": round(sim, 2),
                    }
                )

    # Also output full class inventory
    inventory = [
        {
            "name": c.name,
            "filepath": c.filepath,
            "lineno": c.lineno,
            "line_count": c.line_count,
            "methods": sorted(c.methods),
            "attrs": sorted(c.attrs),
        }
        for c in all_classes
    ]

    result = {"duplicate_pairs": duplicates, "class_inventory": inventory}

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    scope_info = f" (paths: {', '.join(include_paths)})" if include_paths else ""
    print(f"Found {len(all_classes)} classes, {len(duplicates)} duplicate pairs (threshold={threshold}){scope_info}")
    print(f"Report saved to {output_json}")


if __name__ == "__main__":
    main()
