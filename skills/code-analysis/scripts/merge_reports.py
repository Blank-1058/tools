"""Merge static analysis results with dynamic trace data to produce final reports.

Reads:
  - vulture_report.txt
  - duplicate_classes.json
  - call_log.json (if available)

Writes:
  - dead_code_report.csv
  - duplicate_classes_report.csv
  - summary.json (machine-readable summary for SKILL.md to consume)

Usage:
    python merge_reports.py <analysis_dir> [--call-log <call_log_path>]
"""

import csv
import json
import re
import sys
from pathlib import Path


def parse_vulture_report(report_path):
    """Parse vulture's text output into structured records."""
    entries = []
    if not Path(report_path).exists():
        return entries

    with open(report_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            # Format: "filepath:lineno: description 'name' (N% confidence)"
            # or: "filepath:lineno: description name (N% confidence)"
            m = re.match(r"(.+?):(\d+):\s+(.+?)\((\d+)%\s+confidence\)", line)
            if m:
                filepath = m.group(1)
                lineno = int(m.group(2))
                description = m.group(3).strip()
                confidence = int(m.group(4))
                # Extract the symbol name from description
                # e.g. "unused variable 'reward_input' " -> reward_input
                # e.g. "unused import 'AgentIr' " -> AgentIr
                # e.g. "unreachable code after 'return' " -> return
                name_match = re.search(r"'(\w+)'", description)
                name = name_match.group(1) if name_match else description.strip().rstrip()
                # Classify type
                if "unused import" in description:
                    entry_type = "unused import"
                elif "unreachable code" in description:
                    entry_type = "unreachable code"
                elif "unused class" in description:
                    entry_type = "unused class"
                elif "unused function" in description or "unused method" in description:
                    entry_type = "unused function"
                elif "unused attribute" in description or "unused property" in description:
                    entry_type = "unused attribute"
                elif "unused variable" in description:
                    entry_type = "unused variable"
                elif "unsatisfiable" in description:
                    entry_type = "unsatisfiable condition"
                else:
                    entry_type = "unknown"
                entries.append(
                    {
                        "type": entry_type,
                        "file": filepath,
                        "lineno": lineno,
                        "name": name,
                        "description": description,
                        "confidence": confidence,
                    }
                )
            else:
                # Fallback: just record the raw line
                entries.append({"raw": line, "type": "unknown", "file": "", "lineno": 0, "name": "", "confidence": 0})
    return entries


def load_call_log(call_log_path):
    """Load dynamic trace data. Returns set of (filepath, function_name) tuples."""
    called = set()
    if not call_log_path or not Path(call_log_path).exists():
        return called

    with open(call_log_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Format from trace_decorator.py: { filepath: [ {function, calls}, ... ] }
    for filepath, funcs in data.items():
        for entry in funcs:
            called.add((filepath, entry["function"]))

    return called


def load_duplicate_report(dup_path):
    if not Path(dup_path).exists():
        return {"duplicate_pairs": [], "class_inventory": []}
    with open(dup_path, "r", encoding="utf-8") as f:
        return json.load(f)


def determine_dead_code(vulture_entries, called_set):
    """Classify each vulture entry as dead or potentially-used based on dynamic trace."""
    results = []
    for entry in vulture_entries:
        if "raw" in entry:
            results.append(
                {
                    "type": entry.get("type", "unknown"),
                    "name": entry["raw"],
                    "file": "",
                    "confidence": entry.get("confidence", 0),
                    "suggestion": "review manually",
                }
            )
            continue

        # Check if this name appears in the dynamic call log
        is_called = any(
            entry["name"] in func_name and entry["file"] in filepath
            for filepath, func_name in called_set
        )

        if is_called:
            suggestion = "keep (called at runtime)"
            confidence = entry["confidence"]
        elif entry["confidence"] >= 90:
            suggestion = "safe to delete"
            confidence = min(entry["confidence"] + 10, 100)
        elif entry["confidence"] >= 70:
            suggestion = "likely safe to delete (verify manually)"
            confidence = entry["confidence"]
        else:
            suggestion = "review manually"
            confidence = entry["confidence"]

        results.append(
            {
                "type": entry.get("type", "symbol"),
                "name": entry["name"],
                "file": entry["file"],
                "confidence": confidence,
                "suggestion": suggestion,
            }
        )
    return results


def determine_duplicate_actions(dup_pairs, called_set):
    """For each duplicate pair, recommend which class to keep."""
    results = []
    for pair in dup_pairs:
        c1 = pair["class1"]
        c2 = pair["class2"]
        f1 = pair["file1"]
        f2 = pair["file2"]

        c1_called = any(c1 in func for _, func in called_set)
        c2_called = any(c2 in func for _, func in called_set)

        if c1_called and not c2_called:
            keep = c1
        elif c2_called and not c1_called:
            keep = c2
        elif c1_called and c2_called:
            keep = f"{c1} (both used - merge needed)"
        else:
            # Neither called: keep the one with more lines (presumably more complete)
            if pair.get("line_count1", 0) >= pair.get("line_count2", 0):
                keep = c1
            else:
                keep = c2

        results.append(
            {
                "classA_file": f1,
                "classA_name": c1,
                "classB_file": f2,
                "classB_name": c2,
                "similarity": pair["similarity"],
                "keep_which": keep,
            }
        )
    return results


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    if len(sys.argv) < 2:
        print("Usage: merge_reports.py <analysis_dir> [--call-log <path>]")
        sys.exit(1)

    analysis_dir = Path(sys.argv[1])
    call_log_path = None

    if "--call-log" in sys.argv:
        idx = sys.argv.index("--call-log")
        call_log_path = sys.argv[idx + 1]

    # Load all data
    vulture_entries = parse_vulture_report(analysis_dir / "vulture_report.txt")
    called_set = load_call_log(call_log_path or (analysis_dir / "call_log.json"))
    dup_data = load_duplicate_report(analysis_dir / "duplicate_classes.json")

    # Analyze
    dead_code = determine_dead_code(vulture_entries, called_set)
    dup_actions = determine_duplicate_actions(dup_data.get("duplicate_pairs", []), called_set)

    # Write CSV reports
    write_csv(
        analysis_dir / "dead_code_report.csv",
        dead_code,
        ["type", "name", "file", "confidence", "suggestion"],
    )
    write_csv(
        analysis_dir / "duplicate_classes_report.csv",
        dup_actions,
        ["classA_file", "classA_name", "classB_file", "classB_name", "similarity", "keep_which"],
    )

    # Write machine-readable summary
    summary = {
        "vulture_entries": len(vulture_entries),
        "dead_code_count": len([d for d in dead_code if "delete" in d["suggestion"]]),
        "duplicate_pairs": len(dup_actions),
        "dynamic_traced": len(called_set) > 0,
        "dynamic_calls": len(called_set),
    }
    with open(analysis_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"Dead code candidates: {summary['dead_code_count']}/{len(vulture_entries)}")
    print(f"Duplicate class pairs: {len(dup_actions)}")
    print(f"Dynamic trace: {'yes' if summary['dynamic_traced'] else 'no'} ({len(called_set)} calls)")
    print(f"Reports written to {analysis_dir}")


if __name__ == "__main__":
    main()
