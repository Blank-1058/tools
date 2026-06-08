"""Runtime call tracer for Python projects.

Insert into the target project's entry point to record which functions/methods
are actually invoked during execution. Produces a JSON log that can be used
by the code-refactor skill to distinguish dead code from live code.

Usage (inside the target project):
    from trace_decorator import start_trace, stop_trace_and_save

    start_trace()
    # ... run your business scenarios ...
    stop_trace_and_save(".refactor_analysis/call_log.json")
"""

import sys
import json
import atexit
from collections import defaultdict
from pathlib import Path

_call_log = defaultdict(int)
_project_root = ""


def _trace_calls(frame, event, arg):
    if event == "call":
        code = frame.f_code
        func_name = code.co_name
        # Skip dunder/internal calls to reduce noise
        if func_name.startswith("<") or func_name.startswith("_trace_"):
            return _trace_calls
        # Get class name if this is a method
        try:
            if "self" in frame.f_locals:
                cls = frame.f_locals["self"].__class__.__name__
                func_name = f"{cls}.{func_name}"
        except (KeyError, AttributeError):
            pass
        file_path = code.co_filename
        # Only record calls within the project
        if _project_root and file_path.startswith(_project_root):
            _call_log[f"{file_path}::{func_name}"] += 1
    return _trace_calls


def start_trace(project_root=None):
    """Start profiling. project_root filters to only record calls within this directory."""
    global _project_root
    if project_root:
        _project_root = str(Path(project_root).resolve())
    sys.setprofile(_trace_calls)


def stop_trace_and_save(output_path):
    """Stop profiling and save the call log as JSON."""
    sys.setprofile(None)
    # Convert to a serializable format with counts
    result = {}
    for key, count in sorted(_call_log.items()):
        parts = key.split("::", 1)
        if len(parts) == 2:
            filepath, func = parts
            if filepath not in result:
                result[filepath] = []
            result[filepath].append({"function": func, "calls": count})

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    total = sum(_call_log.values())
    print(f"Trace saved: {len(_call_log)} unique calls, {total} total calls -> {output}")


def auto_trace(project_root, output_path=".refactor_analysis/call_log.json"):
    """Convenience: register atexit handler so trace is saved automatically on exit."""
    start_trace(project_root)
    atexit.register(stop_trace_and_save, output_path)
