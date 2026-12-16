from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from launcher import interactive


class InteractiveTestCase(TestCase):

    def _menu(self, d: Path, run_command):
        with patch.object(interactive, 'user_config_path', return_value=d / 'cfg'):
            m = interactive.Interactive(run_command)
        m.home = d / 'g'
        return m

    def test_state(self):
        with TemporaryDirectory() as d:
            m = self._menu(Path(d), lambda a: None)
            self.assertEqual(m.state(), 'none')
            m.anomaly.mkdir(parents=True)
            self.assertEqual(m.state(), 'partial')
            (m.home / interactive.MARKER).touch()
            self.assertEqual(m.state(), 'ok')

    @patch.object(interactive, 'WINDOWS', False)
    def test_install_success_marks_installed(self):
        calls = []
        with TemporaryDirectory() as d:
            m = self._menu(Path(d), calls.append)
            with patch('builtins.input', return_value=''), patch('sys.stdout', new=StringIO()):
                self.assertTrue(m._full_install(update=True))
            self.assertEqual(m.state(), 'ok')
            self.assertEqual(calls[0][0], 'full-install')
            self.assertIn('--keep-going', calls[0])
            self.assertIn('--preserve-user-config', calls[0])

    def test_error_is_reported_and_logged(self):
        def boom(_):
            raise RuntimeError('3 mod(s) failed')

        with TemporaryDirectory() as d:
            m = self._menu(Path(d), boom)
            out = StringIO()
            with patch('sys.stdout', new=out):
                self.assertFalse(m._full_install(update=False))
            self.assertIn('3 mod(s) failed', out.getvalue())
            self.assertIn('Traceback', m.log_file.read_text())
            self.assertNotEqual(m.state(), 'ok')

    def test_eof_leaves_menu(self):
        with TemporaryDirectory() as d:
            m = self._menu(Path(d), lambda a: None)
            with patch('builtins.input', side_effect=EOFError), patch('sys.stdout', new=StringIO()), \
                    patch.object(interactive.os, 'system'):
                with self.assertRaises(KeyboardInterrupt):
                    m.run()
