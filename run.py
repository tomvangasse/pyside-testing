"""
Launcher: open this file and press Run, or `.venv/bin/python run.py`.

It lives OUTSIDE the makeitall package on purpose: when a script runs, its own
folder goes on sys.path, so from here `import makeitall` just works.
"""
import sys

from makeitall.app import main

if __name__ == "__main__":
    sys.exit(main())
