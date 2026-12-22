"""Values a step reads from a parameter module, as the step cache compares them (stepcache.py, sitecustomize.py).

A value is named by its path, a JSON list such as ["LOADS", "touchdown_m_s"], and kept as the hash of its repr: plain data (numbers,
strings, tuples, dicts) gives the same repr in every process. A value whose repr holds an address (a function, an object) has no
stable repr: it is kept as "None", and the step is then held to the whole file. "-": no such name or key. "present": a key whose
value is a dict was tested with `in`, and must still be there.

In a step the module's dicts are replaced, in place, by Recording dicts. Reading one key records that key; anything that sees the
dict as a whole (iterating, len, items, comparing, copying) records the whole dict.
Run as `python3 paramvalues.py FILE` with a JSON list of paths on stdin, it prints {path: hash} for them in the module at FILE.
"""
import hashlib
import json
import sys

ABSENT = "-"


def plain(v):
    """v with every Recording dict in it as a plain one, read without recording."""
    return {k: plain(x) for k, x in dict.items(v)} if isinstance(v, dict) else v


def vhash(v):
    r = repr(plain(v))
    return "None" if " at 0x" in r or " object at " in r else hashlib.sha256(r.encode()).hexdigest()[:20]


def name(path):
    return json.dumps(path, separators=(",", ":"))


class Recording(dict):
    """A dict that tells `say(path, hash)` what of it is read."""
    __slots__ = ("_path", "_say")

    def _whole(self):
        self._say(self._path, vhash(self))

    def _key(self, k):
        if not isinstance(k, (str, int)) or isinstance(k, bool):
            self._whole()
        elif not isinstance(dict.get(self, k), Recording):   # a nested dict says what of it is read
            self._say(self._path + [k], vhash(dict.__getitem__(self, k)) if dict.__contains__(self, k) else ABSENT)

    def __getitem__(self, k):
        self._key(k)
        return dict.__getitem__(self, k)

    def get(self, k, default=None):
        self._key(k)
        return dict.get(self, k, default)

    def __contains__(self, k):
        if isinstance(dict.get(self, k), Recording):
            self._say(self._path + [k], "present")
        else:
            self._key(k)
        return dict.__contains__(self, k)


def _whole_method(m):
    def f(self, *a, **kw):
        self._whole()
        return getattr(dict, m)(self, *a, **kw)
    f.__name__ = m
    return f


for _m in ("__iter__", "__len__", "keys", "values", "items", "copy", "__eq__", "__ne__", "__or__", "__ror__", "__reversed__",
           "__reduce__", "__reduce_ex__", "pop", "popitem", "setdefault", "__repr__", "__str__"):
    setattr(Recording, _m, _whole_method(_m))
Recording.__hash__ = None


def record(d, path, say):
    """Replace the dicts in d (a module's namespace, or a dict) by Recording dicts, in place; returns d."""
    for k in list(dict.keys(d)):
        v = dict.__getitem__(d, k)
        if type(v) is dict and isinstance(k, (str, int)):
            r = Recording(record(v, path + [k], say))
            r._path, r._say = path + [k], say
            dict.__setitem__(d, k, r)
    return d


def of_module(ns, paths):
    out = {}
    for p in paths:
        v, ok = ns, True
        for k in p:
            if isinstance(v, dict) and k in v:
                v = v[k]
            else:
                ok = False
                break
        out[name(p)] = vhash(v) if ok else ABSENT
    return out


def load(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("_params_values", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return {k: v for k, v in vars(m).items() if not k.startswith("__")}


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    ns = load(sys.argv[1])
    print(json.dumps(of_module(ns, json.load(sys.stdin))))
