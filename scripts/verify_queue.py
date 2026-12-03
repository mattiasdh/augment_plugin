#!/usr/bin/env python3
"""Deprecated name for `sweep_queue.py`: prints one line to stderr, then runs it unchanged.

Listed for removal in the next release. Use `sweep_queue.py`; every subcommand is the same.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    print("verify_queue.py is renamed sweep_queue.py; this old name goes in the next release.", file=sys.stderr)
    import sweep_queue
    sweep_queue.main()
