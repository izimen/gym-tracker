"""Exercise the CI gate with synthetic scanner responses, without network access."""
import json
from pathlib import Path
import subprocess

import pytest

from scripts.security import dependency_scan


@pytest.mark.parametrize('scanner,code,report,expected', [
    ('safety', 0, {'vulnerabilities': []}, 'clean'),
    ('safety', 64, {'vulnerabilities': [{'id': 'example'}]}, 'findings'),
    ('safety', 64, None, 'error'),
    ('pip-audit', 0, {'dependencies': [{'vulns': []}]}, 'clean'),
    ('pip-audit', 1, {'dependencies': [{'vulns': [{}]}]}, 'findings'),
    ('pip-audit', 1, {'dependencies': []}, 'error'),
    ('pip-audit', 0, {'dependencies': [{'skip_reason': 'unavailable'}]}, 'error'),
    ('pip-audit', 0, {}, 'error'),
])
def test_classification(scanner, code, report, expected):
    assert dependency_scan.classify(scanner, code, json.dumps(report)) == expected


def test_both_checks_run_even_after_failure(monkeypatch, capsys):
    calls = []

    def run(command, **kwargs):
        calls.append(command[0])
        if command[0] == 'safety':
            return subprocess.CompletedProcess(command, 64, 'invalid report')
        return subprocess.CompletedProcess(command, 1, '{"dependencies":[{"vulns":[{}]}]}')

    monkeypatch.setattr(subprocess, 'run', run)
    assert dependency_scan.main() == 1
    assert calls == ['safety', 'pip-audit']
    output = capsys.readouterr().out
    assert 'safety: error' in output
    assert 'pip-audit: findings' in output


def test_clean_scans_pass(monkeypatch):
    def run(command, **kwargs):
        if command[0] == 'safety':
            report = '{"vulnerabilities":[]}'
            if '--save-json' in command:
                Path(command[command.index('--save-json') + 1]).write_text(report, encoding='utf-8')
            # Safety 3.8 prints a deprecation banner before AND after the report.
            return subprocess.CompletedProcess(command, 0, f'DEPRECATED: check\n{report}\nDEPRECATED: check')
        return subprocess.CompletedProcess(command, 0, '{"dependencies":[{"vulns":[]}]}')

    monkeypatch.setattr(subprocess, 'run', run)
    assert dependency_scan.main() == 0
