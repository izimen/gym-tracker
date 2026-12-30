from pathlib import Path


def test_dependency_gate_is_required():
    workflow = Path(__file__).parents[1] / '.github/workflows/security-scan.yml'
    config = workflow.read_text(encoding='utf-8')
    assert 'continue-on-error: true' not in config
    assert 'run: python scripts/security/dependency_scan.py' in config
