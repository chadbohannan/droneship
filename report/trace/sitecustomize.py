"""Record what a Python step reads and writes, for the step cache (report/stepcache.py).

On PYTHONPATH with DRONESHIP_TRACE naming a file, every Python process of the step, its children too, appends a line per event:
"r PATH" a file opened to read, "w PATH" one opened to write, "d PATH" a folder listed, "a ARG" an argument given to a subprocess
(a path in it is read by that program). Paths are absolute.
A module whose file DRONESHIP_PARAMS names (os.pathsep between) is a parameter module: importing it writes "m PATH", and each of its
values the step reads writes "v<TAB>PATH<TAB>NAME<TAB>HASH" (paramvalues.py: NAME a JSON path such as ["LOADS","touchdown_m_s"],
"*" if the step listed the module's names). The cache then holds the step to those values, not to the whole file. Then the system's own sitecustomize, if there is one, runs as usual.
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

    _params = {os.path.abspath(p) for p in os.environ.get("DRONESHIP_PARAMS", "").split(os.pathsep) if p}
    if _params:
        import importlib.abc
        import importlib.machinery
        import types
        sys.path.append(os.path.dirname(os.path.abspath(__file__)))
        from paramvalues import Recording as _Recording, name as _name, record as _record, vhash as _vhash

        class _Watched(types.ModuleType):
            def __getattribute__(self, name):
                d = types.ModuleType.__getattribute__(self, "__dict__")
                if not name.startswith("__"):
                    seen = d.setdefault("__seen__", set())
                    if name not in seen:
                        seen.add(name)
                        v = d.get(name)
                        if not isinstance(v, _Recording):    # a dict says what of it is read
                            _out.write(f"v\t{d['__file__']}\t{_name([name])}\t{_vhash(v) if name in d else '-'}\n")
                return types.ModuleType.__getattribute__(self, name)

            def __dir__(self):
                _out.write(f"v\t{self.__file__}\t*\t*\n")
                return types.ModuleType.__dir__(self)

        class _Loader(importlib.abc.Loader):
            def __init__(self, inner):
                self.inner = inner

            def create_module(self, spec):
                return self.inner.create_module(spec)

            def exec_module(self, module):
                self.inner.exec_module(module)
                f = os.path.abspath(module.__file__)
                _out.write(f"m {f}\n")
                _record(module.__dict__, [], lambda path, h: _out.write(f"v\t{f}\t{_name(path)}\t{h}\n"))
                module.__class__ = _Watched

        class _Finder(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path, target=None):
                spec = importlib.machinery.PathFinder.find_spec(name, path, target)
                if spec and spec.origin and os.path.abspath(spec.origin) in _params:
                    spec.loader = _Loader(spec.loader)
                    return spec
                return None

        sys.meta_path.insert(0, _Finder())

# the system's sitecustomize, which this one shadows
_here = os.path.dirname(os.path.abspath(__file__))
_rest = [p for p in sys.path if os.path.abspath(p or ".") != _here]
import importlib.machinery  # noqa: E402
_spec = importlib.machinery.PathFinder.find_spec("sitecustomize", _rest)
if _spec and _spec.origin and os.path.dirname(os.path.abspath(_spec.origin)) != _here:
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
