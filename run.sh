#!/usr/bin/env bash
# Launch the chat translator with the project venv.
cd "$(dirname "$0")" || exit 1
exec ./venv/bin/python regnum_translator.py "$@"
