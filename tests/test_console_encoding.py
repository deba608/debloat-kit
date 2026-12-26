import io
import unittest
from unittest.mock import patch

from debloat.cli import main


class ConsoleEncodingTests(unittest.TestCase):
    def test_legacy_console_does_not_abort_review_output(self):
        output = io.BytesIO()
        stream = io.TextIOWrapper(output, encoding="cp1252")
        with patch("sys.stdout", stream), patch("debloat.cli.build_parser") as parser:
            args = parser.return_value.parse_args.return_value
            args.command = "plan"
            args.func.side_effect = lambda _: print("Review app \u2192 package") or 0
            self.assertEqual(main([]), 0)
            stream.flush()
        self.assertIn(b"package", output.getvalue())
