"""Exercise the CI gate with synthetic scanner responses, without network access."""
import json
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
        report = {'vulnerabilities': []} if command[0] == 'safety' else {'dependencies': [{'vulns': []}]}
        return subprocess.CompletedProcess(command, 0, json.dumps(report))

    monkeypatch.setattr(subprocess, 'run', run)
    assert dependency_scan.main() == 0
