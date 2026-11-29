"""Run bundled CLI entry points against temporary projects during discovery."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import runpy
from subprocess import CompletedProcess
import sys
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "project-memory/scripts"
sys.path.insert(0, str(SCRIPTS))


def invoke(script, *args, cwd=None):
    argv = [str(SCRIPTS / script), *map(str, args)]
    stdout, stderr = StringIO(), StringIO()
    previous = Path.cwd()
    try:
        if cwd is not None:
            os.chdir(cwd)
        with patch.object(sys, "argv", argv), patch.object(sys, "dont_write_bytecode", True), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                runpy.run_path(argv[0], run_name="__main__")
            except SystemExit as exc:
                if isinstance(exc.code, str):
                    print(exc.code, file=sys.stderr)
                    status = 1
                else:
                    status = exc.code or 0
            else:
                status = 0
    finally:
        os.chdir(previous)
    return CompletedProcess(argv, status, stdout.getvalue(), stderr.getvalue())


TYPES = {"PROJECT_CONTEXT.md": "context", "DECISIONS.md": "decision_log",
         "TASKS.md": "task_state", "CHANGELOG_WORK.md": "work_log"}
BODY = "# My notes\n\n- Special item\n- Another item\n"


def document(name):
    return (f"---\ntitle: T\ndescription: D\ndoc_type: {TYPES[name]}\nstatus: active\n"
            "created: 2020-01-01\nupdated: 2020-01-01\ntags:\n  - t\naudience:\n  - agent\n"
            f"related:\n  - X\ncustom_field: my_value\n---\n\n{BODY}")


def run_cli(module, root, *args):
    result = invoke(module.__file__, "--root", root, *args)
    return result.returncode, result.stdout
