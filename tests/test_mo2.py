from configparser import RawConfigParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from launcher import mo2


class MO2ConfigureTestCase(TestCase):

    def _setup(self, d: Path, exes=('AnomalyDX11AVX.exe', 'AnomalyDX11.exe')):
        (d / 'Anomaly' / 'bin').mkdir(parents=True)
        for e in exes:
            (d / 'Anomaly' / 'bin' / e).touch()
        (d / 'GAMMA').mkdir()
        return d / 'GAMMA', d / 'Anomaly'

    def _read(self, ini: Path) -> RawConfigParser:
        cp = RawConfigParser(strict=False, interpolation=None)
        cp.optionxform = str
        cp.read(ini, encoding='utf-8')
        return cp

    @patch('launcher.mo2._has_avx', return_value=True)
    def test_new_ini(self, _):
        with TemporaryDirectory() as d:
            gamma, anomaly = self._setup(Path(d))
            title = mo2.configure(gamma, anomaly, game_path='C:/GAMMA/Anomaly')
            self.assertEqual(title, 'Anomaly (DX11-AVX)')
            self.assertTrue((gamma / 'portable.txt').exists())
            cp = self._read(gamma / 'ModOrganizer.ini')
            self.assertEqual(cp['General']['gamePath'], '@ByteArray(C:\\\\GAMMA\\\\Anomaly)')
            self.assertEqual(cp['General']['selected_profile'], '@ByteArray(G.A.M.M.A)')
            self.assertEqual(cp['customExecutables']['size'], '2')
            self.assertEqual(cp['customExecutables']['1\\binary'], 'C:/GAMMA/Anomaly/bin/AnomalyDX11AVX.exe')
            self.assertEqual(cp['customExecutables']['2\\title'], 'Anomaly (DX11)')

    @patch('launcher.mo2._has_avx', return_value=False)
    def test_no_avx_keeps_user_entries(self, _):
        with TemporaryDirectory() as d:
            gamma, anomaly = self._setup(Path(d))
            (gamma / 'ModOrganizer.ini').write_text(
                '[customExecutables]\n1\\title=LOOT\n1\\binary=C:/loot.exe\n'
                '2\\title=Old\n2\\binary=C:/x/bin/AnomalyDX9.exe\nsize=2\n'
            )
            self.assertEqual(mo2.configure(gamma, anomaly), 'Anomaly (DX11)')
            ce = self._read(gamma / 'ModOrganizer.ini')['customExecutables']
            titles = [ce[f'{i}\\title'] for i in range(1, int(ce['size']) + 1)]
            self.assertEqual(titles, ['Anomaly (DX11)', 'Anomaly (DX11-AVX)', 'LOOT'])

    def test_missing_anomaly(self):
        with TemporaryDirectory() as d:
            gamma, anomaly = self._setup(Path(d), exes=())
            with self.assertRaises(FileNotFoundError):
                mo2.configure(gamma, anomaly)
