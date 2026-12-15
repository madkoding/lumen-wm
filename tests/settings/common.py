"""Loads the .py.in modules of desktop/ as they are."""
import builtins, importlib.machinery, importlib.util, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def load(name):
    if name not in sys.modules:
        loader = importlib.machinery.SourceFileLoader(name, ROOT + "/desktop/%s.py.in" % name)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
        sys.modules[name] = mod
        loader.exec_module(mod)
    return sys.modules[name]
