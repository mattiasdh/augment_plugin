#!/usr/bin/env python3
"""Deprecated: forwards to sync_source_state.py, which writes `augment:` and `wiki:` together.

Kept for one release so a cycle or a habit that still calls this name keeps working. Same
command line, same output as `sync_source_state.py`:

    python3 sync_backlinks.py <vault> [--dry-run]
"""
import _cli
import os, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_source_state


def main():
    print("sync_backlinks.py is deprecated: run sync_source_state.py, which writes the "
          "augment: and wiki: lines together.")
    sync_source_state.main()


if __name__ == "__main__":
    main()
