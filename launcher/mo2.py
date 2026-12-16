"""
Mod Organizer 2: a portable instance pointing at Anomaly, so that it opens
straight on the G.A.M.M.A profile instead of its first-run wizard.
"""

from configparser import RawConfigParser
from pathlib import Path
from platform import system
from typing import Optional

RENDERERS = ('AnomalyDX11AVX.exe', 'AnomalyDX11.exe', 'AnomalyDX10AVX.exe', 'AnomalyDX9AVX.exe', 'AnomalyDX8AVX.exe')


def _has_avx() -> bool:
    if system() == 'Windows':
        try:
            import ctypes
            # PF_AVX_INSTRUCTIONS_AVAILABLE
            return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(39))
        except Exception:
            return True
    try:
        return ' avx ' in Path('/proc/cpuinfo').read_text().replace('\n', ' ') + ' '
    except OSError:
        return True


def _title(exe: str) -> str:
    "AnomalyDX11AVX.exe -> Anomaly (DX11-AVX)"
    return 'Anomaly (' + exe[len('Anomaly'):-4].replace('AVX', '-AVX') + ')'


def configure(gamma: Path, anomaly: Path, game_path: Optional[str] = None) -> str:
    """Write (or fix) ModOrganizer.ini in `gamma`

    Argument(s):
    * gamma -- G.A.M.M.A. folder (where ModOrganizer.exe is)
    * anomaly -- Anomaly folder
    * game_path -- Anomaly folder as Mod Organizer sees it (default: `anomaly` itself;
      under Wine, its Z:/ form)

    Keeps the user's own executables. Return the title of the main Anomaly executable.
    """
    bindir = anomaly / 'bin'
    main = 'AnomalyDX11AVX.exe' if _has_avx() else 'AnomalyDX11.exe'
    found = [x for x in dict.fromkeys((main,) + RENDERERS) if (bindir / x).exists()]
    if not found:
        raise FileNotFoundError(f'No Anomaly executable in {bindir}')

    game_fs = (game_path or str(anomaly.absolute())).replace('\\', '/')
    ini = gamma / 'ModOrganizer.ini'
    (gamma / 'portable.txt').touch()

    cp = RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    if ini.exists():
        cp.read(ini, encoding='utf-8')
    for s in ('General', 'Settings', 'customExecutables'):
        if not cp.has_section(s):
            cp.add_section(s)

    g = cp['General']
    g['gameName'] = 'STALKER Anomaly'
    # QSettings unescapes backslashes inside @ByteArray(...), so they must be doubled
    g['gamePath'] = '@ByteArray(%s)' % game_fs.replace('/', '\\\\')
    g['selected_profile'] = '@ByteArray(G.A.M.M.A)'
    g['first_start'] = 'false'
    cp['Settings']['check_for_updates'] = 'false'

    # Executables: keep the user's own entries, rewrite the Anomaly ones
    ce = cp['customExecutables']
    old = []
    for i in range(1, int(ce.get('size', '0') or 0) + 1):
        e = {k.split('\\', 1)[1]: v for k, v in ce.items() if k.startswith(f'{i}\\')}
        if e and 'anomaly' not in e.get('binary', '').lower():
            old.append(e)

    new = [{
        'title': _title(exe), 'binary': f'{game_fs}/bin/{exe}', 'arguments': '',
        'workingDirectory': game_fs, 'steamAppID': '', 'ownicon': 'true',
        'toolbar': 'false', 'hide': 'false',
    } for exe in found]

    cp.remove_section('customExecutables')
    cp.add_section('customExecutables')
    ce = cp['customExecutables']
    for i, e in enumerate(new + old, 1):
        for k, v in e.items():
            ce[f'{i}\\{k}'] = v
    ce['size'] = str(len(new + old))

    with open(ini, 'w', encoding='utf-8') as f:
        cp.write(f, space_around_delimiters=False)

    return new[0]['title']
