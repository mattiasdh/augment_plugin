#!/usr/bin/env python3
"""Deprecated name for `sweep_close.py`: prints one line to stderr, then runs it unchanged.

Listed for removal in the next release. Use `sweep_close.py`; every flag is the same.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    print("verify_close.py is renamed sweep_close.py; this old name goes in the next release.", file=sys.stderr)
    import sweep_close
    sys.exit(sweep_close.main())
