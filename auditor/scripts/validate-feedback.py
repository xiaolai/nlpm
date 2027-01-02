#!/usr/bin/env python3
import json
import re
import runpy
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result

def reject_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")

def validate():
    log = ROOT / 'auditor/feedback/log.json'
    data = json.loads(log.read_text(), object_pairs_hook=unique_object, parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError('invalid root')
    if not isinstance(data['events'], list):
        raise ValueError('invalid events')
    stats = data['rule_stats']
    meta = data['metadata']
    if not isinstance(stats, dict):
        raise ValueError('invalid rule_stats')
    if not isinstance(meta, dict):
        raise ValueError('invalid metadata')
    native = runpy.run_path(str(Path(__file__).with_name('validate-rule-ids.py')))
    rubric = native['parse_rubric'](ROOT / 'skills/nlpm/scoring/SKILL.md', ROOT / 'skills/nlpm/rules/SKILL.md')
    catalog = rubric.all_rnumbers | set(rubric.keywords_by_rule) | native['UNIVERSAL_RULES']
    if not rubric.all_rnumbers or not rubric.keywords_by_rule:
        raise ValueError('empty rule catalog')
    historical = set()
    with (ROOT / 'auditor/findings.jsonl').open() as source:
        for line in source:
            if line.strip():
                historical.add(json.loads(line).get('rule_id'))

    def count(value):
        if not (type(value) is int and value >= 0):
            raise ValueError('invalid count')
        return value
    for rid, row in stats.items():
        if not isinstance(row, dict):
            raise ValueError(f'invalid rule record: {rid}')
        accepted = rid in catalog or rid == 'UNCLASSIFIED' or (rid in historical and not re.fullmatch(r'R[0-9]+', rid)) or re.fullmatch('(BUG|CC|SEC|AGENT)-[A-Za-z0-9-]+', rid)
        if not accepted:
            raise ValueError(f'invalid rule: {rid}')
        count(row['total_hits'])
        for key in ('led_to_merged_pr', 'led_to_rejected_pr', 'self_false_positive', 'maintainer_rejected', 'downstream_suppressions', 'verified_fixed', 'verified_persists', 'introduced_since_audit'):
            if key in row:
                count(row[key])
    submitted = count(meta['total_prs_submitted'])
    merged = count(meta['total_prs_merged'])
    rejected = count(meta['total_prs_rejected'])
    applied = count(meta.get('total_prs_applied_separately', 0))
    if not merged + rejected + applied <= submitted:
        raise ValueError('inconsistent PR counts')
    print(f'Feedback log valid: {len(stats)} rule IDs')
if __name__ == '__main__':
    try:
        validate()
    except (AssertionError, ValueError, KeyError, TypeError, OSError) as exc:
        raise SystemExit(f'ERROR: {exc}')
