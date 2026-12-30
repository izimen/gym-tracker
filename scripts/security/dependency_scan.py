"""Run both CI checks. A missing or unreadable report must never count as clean."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


COMMANDS = (
    ['safety', 'check', '-r', 'requirements.txt', '--json'],
    ['pip-audit', '--strict', '-r', 'requirements.txt', '--format', 'json'],
)


def classify(scanner, code, output):
    try:
        report = json.loads(output)
        if scanner == 'safety':
            issues = report['vulnerabilities']
        else:
            packages = report['dependencies']
            if not packages or any('skip_reason' in package for package in packages):
                return 'error'
            issues = [issue for package in packages for issue in package['vulns']]
    except (ValueError, KeyError, TypeError):
        return 'error'
    if not isinstance(issues, list):
        return 'error'
    if issues:
        return 'findings'
    return 'clean' if code == 0 else 'error'


def run_scan(command):
    with TemporaryDirectory() as work:
        report = Path(work) / 'safety-report.json'
        if command[0] == 'safety':
            # Safety 3.8 wraps stdout in deprecation banners, even with --json.
            command = [*command, '--save-json', str(report)]
        result = subprocess.run(command, stdout=subprocess.PIPE, text=True, timeout=300)
        output = report.read_text(encoding='utf-8') if command[0] == 'safety' else result.stdout
        return result.returncode, output


def main():
    failed = False
    for command in COMMANDS:
        scanner = command[0]
        try:
            code, output = run_scan(command)
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f'::error::{scanner}: error ({exc})')
            failed = True
            continue
        status = classify(scanner, code, output)
        if status != 'clean':
            failed = True
            print(f'::error::{scanner}: {status} (exit {code})')
            if status == 'findings':
                print(output)
        else:
            print(f'{scanner}: clean')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
