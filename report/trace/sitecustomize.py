"""Record what a Python step reads and writes, for the step cache (report/stepcache.py).

On PYTHONPATH with DRONESHIP_TRACE naming a file, every Python process of the step, its children too, appends a line per event:
"r PATH" a file opened to read, "w PATH" one opened to write, "d PATH" a folder listed, "a ARG" an argument given to a subprocess
(a path in it is read by that program). Paths are absolute. Then the system's own sitecustomize, if there is one, runs as usual.
"""
import os
import sys

_trace = os.environ.get("DRONESHIP_TRACE")
if _trace:
    _out = open(_trace, "a", buffering=1)
    _WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC

    def _path(p):
        try:
            return os.path.abspath(os.fsdecode(p))
        except (TypeError, ValueError):
            return None

    def _hook(event, args):
        if event == "open":
            path, mode, flags = args
            if isinstance(path, int) or (p := _path(path)) is None:
                return
            write = any(c in mode for c in "wax+") if isinstance(mode, str) else bool(flags & _WRITE) if isinstance(flags, int) else False
            _out.write(("w " if write else "r ") + p + "\n")
        elif event in ("os.listdir", "os.scandir"):
            p = _path(args[0] if args and args[0] is not None else ".")
            if p:
                _out.write("d " + p + "\n")
        elif event == "subprocess.Popen":
            cwd = os.fsdecode(args[2]) if args[2] is not None else os.getcwd()
            for a in (args[1] if isinstance(args[1], (list, tuple)) else [args[1]]) or []:
                try:
                    p = os.path.join(cwd, os.fsdecode(a))
                except (TypeError, ValueError):
                    continue
                if os.path.exists(p):
                    _out.write("a " + os.path.abspath(p) + "\n")

    sys.addaudithook(_hook)

# the system's sitecustomize, which this one shadows
_here = os.path.dirname(os.path.abspath(__file__))
_rest = [p for p in sys.path if os.path.abspath(p or ".") != _here]
import importlib.machinery  # noqa: E402
_spec = importlib.machinery.PathFinder.find_spec("sitecustomize", _rest)
if _spec and _spec.origin and os.path.dirname(os.path.abspath(_spec.origin)) != _here:
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
