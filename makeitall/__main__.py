"""
Starts the app. Works both ways:

    .venv/bin/python -m makeitall                 # the usual way (from the repo root)
    .venv/bin/python makeitall/__main__.py        # e.g. the editor's "Run Python File" button

Why the second way needs help: running a file by its path makes it a loose
script, not part of a package. Python sets __package__ to None and puts THIS
folder on sys.path, so relative imports like `from .app import main` have no
parent package to be relative to ("attempted relative import with no known
parent package"). The fix: put the folder ABOVE the package on sys.path and use
an absolute import instead.
"""
import sys

if __package__:  # started with `python -m makeitall`
    from .app import main
else:            # started as a file
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from makeitall.app import main

sys.exit(main())
