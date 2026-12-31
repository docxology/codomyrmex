"""Keep documented CLI examples aligned with the Fire dispatch surface."""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class TestCliReference(unittest.TestCase):
    def test_documented_module_analysis_and_build_commands(self):
        source = (ROOT / "src/codomyrmex/cli/core.py").read_text(encoding="utf-8")
        cli = next(
            node
            for node in ast.parse(source).body
            if isinstance(node, ast.ClassDef) and node.name == "Cli"
        )
        commands = {
            node.name: node
            for node in cli.body
            if isinstance(node, (ast.ClassDef, ast.FunctionDef))
        }
        for filename in ("docs/reference/cli.md", "CLAUDE.md"):
            with self.subTest(filename=filename):
                document = (ROOT / filename).read_text(encoding="utf-8")
                examples = re.findall(
                    r"^codomyrmex (module|test|demo|analyze|build)\b([^\n]*)",
                    document,
                    flags=re.MULTILINE,
                )
                documented_commands = {command for command, _ in examples}
                self.assertLessEqual(
                    {"test", "demo", "analyze", "build"}, documented_commands
                )
                for command, arguments in examples:
                    with self.subTest(command=command, arguments=arguments.strip()):
                        self.assertIn(command, commands)
                        group = commands[command]
                        if isinstance(group, ast.ClassDef):
                            subcommands = {
                                node.name
                                for node in group.body
                                if isinstance(node, ast.FunctionDef)
                            }
                            self.assertIn(arguments.strip().partition(" ")[0], subcommands)


if __name__ == "__main__":
    unittest.main()
