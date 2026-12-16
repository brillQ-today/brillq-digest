"""`python -m brillq_digest` runs the same command line tool as `brillq-digest`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
