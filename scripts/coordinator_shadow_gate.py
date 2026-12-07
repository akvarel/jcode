#!/usr/bin/env python3
"""Run a local validation gate once and emit advisory coordinator events."""

import argparse
import json
from pathlib import Path
import subprocess
import time

from coordinator_dispatch import dispatch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log', required=True, type=Path)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('a validation command is required after --')
    with args.log.open('xb') as log:
        started = time.monotonic()
        print(json.dumps({'phase': 'started', **dispatch({'state': 'running'})}), flush=True)
        try:
            code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        except OSError:
            code = 127
        state = 'passed' if code == 0 else 'failed'
        result = dispatch({'state': state, 'gate': state, 'operation': 'summary'})
        print(json.dumps({'phase': 'finished', 'exit_code': code,
                          'elapsed_seconds': round(time.monotonic() - started, 2),
                          **result}), flush=True)
    return code if code >= 0 else 128 - code


if __name__ == '__main__':
    raise SystemExit(main())
