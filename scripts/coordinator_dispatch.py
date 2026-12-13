#!/usr/bin/env python3
"""Route one structured workflow event without giving a model execution authority."""

import argparse
import json
from pathlib import Path
import subprocess


def route(event):
    state = event.get('state')
    if state not in ('running', 'passed', 'failed'):
        raise ValueError('state must be running, passed or failed')
    if state == 'running':
        return 'wait', 'process_running'
    expected = event.get('expected_revision')
    observed = event.get('observed_revision')
    if expected is not None or observed is not None:
        if not expected or not observed or expected != observed:
            return 'review', 'revision_unverified_or_changed'
    if state == 'failed' or event.get('gate') == 'failed':
        return 'review', 'failed_gate_or_process'
    if event.get('operation') != 'summary':
        return 'review', 'operation_requires_review'
    if event.get('gate') not in ('passed', 'not_applicable'):
        return 'review', 'gate_unverified'
    return 'summary', 'verified_routine_result'


def dispatch(event, summarize=False):
    action, reason = route(event)
    result = {'action': action, 'reason': reason, 'model': None,
              'model_called': False, 'release_authorized': False}
    if action != 'summary' or not summarize:
        return result
    facts = {'state': event['state'], 'gate': event['gate']}
    prompt = ('Summarize these verified facts in one short sentence. '
              'Do not claim rollout or authorization: ' + json.dumps(facts))
    result.update(model='openrouter:openrouter/free', model_called=True)
    try:
        reply = subprocess.run(
            ['jcode', 'run', '--ndjson', '--provider', 'openrouter', '--model',
             'openrouter/free', '--tool-profile', 'none', '--mcp-tools', 'deferred', prompt],
            capture_output=True, text=True, timeout=60, check=True,
        )
        payload = json.loads(reply.stdout.splitlines()[-1] if reply.stdout.strip() else '{}')
        if not isinstance(payload, dict) or payload.get('type') != 'done' or not isinstance(payload.get('text'), str) or not payload['text'].strip():
            raise ValueError('invalid model result')
        result['summary'] = payload['text'][:600]
        if isinstance(payload.get('usage'), dict):
            result['usage'] = {k: v for k, v in payload['usage'].items()
                               if type(v) is int and k.endswith('_tokens')}
    except (OSError, subprocess.SubprocessError, ValueError):
        result['summary'] = f"Process passed. Gate: {facts['gate']}."
        result['fallback'] = 'deterministic_summary'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('event', type=Path, help='JSON event file')
    parser.add_argument('--summarize', action='store_true', help='Opt in to one free-route model call')
    args = parser.parse_args()
    try:
        event = json.loads(args.event.read_text())
        if not isinstance(event, dict):
            raise ValueError('event must be a JSON object')
        print(json.dumps(dispatch(event, args.summarize)))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
