"""Regression tests for the workspace toolchain command wrapper."""

import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from toyfix.workspace import Workspace


class WorkspaceTest(unittest.TestCase):
    def test_sut_preserves_cli_arguments_and_timeout(self):
        ws = Workspace(Path("episode"))
        cli_args = ("reference", "tests/with spaces.ml")
        with patch("toyfix.workspace.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("cli.py", 3)) as run:
            result = ws.sut(cli_args, timeout=3)

        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], [sys.executable, "-B", "cli.py", *cli_args])
        self.assertEqual(run.call_args.kwargs["cwd"], ws.dir)
        self.assertEqual(run.call_args.kwargs["timeout"], 3)
        self.assertEqual(result, {"error": "the toolchain did not finish within 3 s"})
