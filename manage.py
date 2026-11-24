#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys
from pathlib import Path


def main():
    """Run administrative tasks."""
    # Transparently auto-switch to local venv if running under system python
    base_dir = Path(__file__).resolve().parent
    venv_python = base_dir / 'venv' / 'Scripts' / 'python.exe'
    if not venv_python.exists():
        venv_python = base_dir / 'venv' / 'bin' / 'python'

    if venv_python.exists() and os.environ.get('ARCO_VENV_DELEGATED') != '1':
        current_exe = Path(sys.executable).resolve()
        target_exe = venv_python.resolve()
        if current_exe != target_exe:
            os.environ['ARCO_VENV_DELEGATED'] = '1'
            import subprocess
            try:
                res = subprocess.run([str(target_exe)] + sys.argv, check=False)
                sys.exit(res.returncode)
            except Exception:
                pass

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'arco_hub.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()

