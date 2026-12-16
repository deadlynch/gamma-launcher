"""Browser fallback for ModDB downloads

ModDB sits behind Cloudflare, and some networks (Brazil, for one; see
Mord3rca/gamma-launcher#282) always get a challenge that no script may pass.
When ModDB refuses a direct download, the same link is opened in the user's own
browser: the user solves the challenge once, the browser downloads, and the
finished file is picked up and moved to the launcher's cache.

With a Chromium-family browser (Chrome, Edge, Brave, Chromium, Vivaldi) the
browser runs on a profile of its own: no "Save as" dialogs, no keyring prompts,
no restored tabs, and its download history tells which ModDB page each file came
from, so several mods download at once, ahead of the installer. Any other
browser works too, one download at a time, through the system's default browser.

Settings come from the command line (`--moddb-mode`, `--browser`, ...) or from
the environment (`GAMMA_MODDB_MODE`, `GAMMA_BROWSER`, `GAMMA_PARALLEL`,
`GAMMA_DOWNLOAD_DIR`, `GAMMA_BROWSER_NO_WARNINGS`).
"""

import atexit
import json
import shlex
import shutil
import sqlite3
import subprocess
import time
import webbrowser

from os import getenv
from os.path import expanduser, expandvars
from pathlib import Path
from platform import system
from typing import Dict, List, Optional

from launcher import ui

PARTIAL_SUFFIXES = ('.part', '.crdownload', '.download', '.tmp')
"Names browsers give to files still downloading"

PARTIAL_PREFIXES = ('.org.chromium', '.com.google', '.com.brave', '.com.microsoft', 'Unconfirmed ')
"Hidden or temporary names Chromium-family browsers download to before renaming"

RESTART_AT = 60
"Tabs opened before the dedicated browser is restarted clean"

STALL_WARNING = 300
"Seconds without progress before telling the user to look at the browser"

_CHROMIUM_NAMES = (
    'brave', 'brave-browser', 'chromium', 'chromium-browser', 'google-chrome-stable',
    'google-chrome', 'vivaldi-stable', 'vivaldi', 'microsoft-edge-stable', 'microsoft-edge',
)

_CHROMIUM_WINDOWS = (
    r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe',
    r'%PROGRAMFILES%\Google\Chrome\Application\chrome.exe',
    r'%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe',
    r'%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe',
    r'%PROGRAMFILES%\BraveSoftware\Brave-Browser\Application\brave.exe',
    r'%LOCALAPPDATA%\Chromium\Application\chrome.exe',
    r'%LOCALAPPDATA%\Vivaldi\Application\vivaldi.exe',
    r'%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe',
    r'%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe',
)

_CHROMIUM_MACOS = (
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Vivaldi.app/Contents/MacOS/Vivaldi',
)


class Settings:
    "How ModDB downloads are done; filled from the environment, then the command line"

    def __init__(self) -> None:
        self.mode = (getenv('GAMMA_MODDB_MODE') or 'auto').lower()
        self.browser = getenv('GAMMA_BROWSER') or None
        self.download_dir = getenv('GAMMA_DOWNLOAD_DIR') or None
        self.no_warnings = getenv('GAMMA_BROWSER_NO_WARNINGS') == '1'
        try:
            self.parallel = max(1, int(getenv('GAMMA_PARALLEL') or 3))
        except ValueError:
            self.parallel = 3

    def update(self, args) -> None:
        "Take the values given on the command line (`argparse.Namespace`)"
        for attr, dest in (('mode', 'moddb_mode'), ('browser', 'browser_browser'),
                           ('download_dir', 'browser_download_dir'), ('parallel', 'browser_parallel')):
            value = getattr(args, dest, None)
            if value is not None:
                setattr(self, attr, value)
        if getattr(args, 'browser_no_warnings', False):
            self.no_warnings = True
        self.parallel = max(1, int(self.parallel))


settings = Settings()
"Module-wide settings, see `Settings`"


def configure(args) -> None:
    "Apply command line arguments to `settings`"
    settings.update(args)


def human(n: float) -> str:
    "Human readable size"
    for unit in ('B', 'KiB', 'MiB', 'GiB'):
        if n < 1024:
            return f'{n:.0f} {unit}'
        n /= 1024
    return f'{n:.1f} TiB'


class Progress:
    "One console line for a browser download: size, speed and elapsed time, or what it waits for"

    def __init__(self) -> None:
        self.t0 = time.time()
        self.samples: List[tuple] = []

    def show(self, size: int) -> None:
        now = time.time()
        self.samples = [x for x in self.samples if now - x[0] <= 15] + [(now, size)]
        t, s = self.samples[0]
        elapsed = int(now - self.t0)
        clock = f'{elapsed // 60}:{elapsed % 60:02d}'
        spin = '|/-\\'[int(now) % 4]
        if size <= 0:
            line = f'{spin} waiting for the browser to start the download... {clock}'
            print('\r    ' + ui.c(f'{line:<70}', ui.YELLOW), end='', flush=True)
            return
        speed = (size - s) / (now - t) if now - t >= 2 and size >= s else 0
        line = f'{spin} downloading in the browser: {human(size)}' + \
            (f' at {human(speed)}/s' if speed > 0 else '') + f'  [{clock}]'
        print('\r    ' + ui.c(f'{line:<70}', ui.CYAN), end='', flush=True)


def mod_id(url: str) -> str:
    "ModDB numeric id at the end of a /downloads/start/ or /addons/start/ URL"
    return url.rstrip('/').rsplit('/', 1)[-1]


def _find_7z() -> Optional[str]:
    for name in ('7z', '7zz', '7za'):
        exe = shutil.which(name)
        if exe:
            return exe
    return None


def _zip_ok(path: Path) -> bool:
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            return z.testzip() is None
    except (zipfile.BadZipFile, OSError):
        return False


# Above this size an archive is only checked for being complete (index readable), not fully
# tested: a full test reads it all and takes minutes, and the MD5 check that follows catches
# damage anyway.
QUICK_TEST_SIZE = 256 * 1024 ** 2


def _7z_ok(path: Path) -> bool:
    exe = _find_7z()
    if not exe:
        return True  # nothing to test with
    # 'l' reads the index (at the end of a 7z, so it fails on a truncated file) in seconds
    mode = 'l' if path.stat().st_size > QUICK_TEST_SIZE else 't'
    r = subprocess.run([exe, mode, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


def _rar_ok(path: Path) -> bool:
    try:
        from unrar.rarfile import RarFile
    except (ImportError, LookupError):
        return _7z_ok(path)  # no unrar library (usual on Windows): 7-Zip reads RAR too
    try:
        if path.stat().st_size > QUICK_TEST_SIZE:
            return bool(RarFile(str(path)).namelist())
        return RarFile(str(path)).testrar() is None
    except Exception:
        return False


_ARCHIVE_TESTS = (
    (b'PK\x03\x04', _zip_ok),
    (b'7z\xbc\xaf\x27\x1c', _7z_ok),
    (b'Rar!', _rar_ok),
)


def archive_ok(path: Path) -> bool:
    """Tell if a downloaded file is a sound archive

    Return False for an HTML error page, an unknown file or a damaged archive;
    True when the archive tests fine, or when no tool to test it is available.
    """
    try:
        with open(path, 'rb') as f:
            head = f.read(8)
    except OSError:
        return False

    for magic, test in _ARCHIVE_TESTS:
        if head.startswith(magic):
            # Say it: on a big file the console would otherwise look frozen
            msg = ui.c(f'checking {path.name} ({human(path.stat().st_size)})...', ui.CYAN)
            print('\r    ' + msg + ' ' * 10, end='', flush=True)
            ok = test(path)
            print('\r' + ' ' * 79 + '\r', end='', flush=True)
            return ok
    return False


def _chromium_candidates() -> List[str]:
    os_name = system()
    if os_name == 'Windows':
        return [expandvars(p) for p in _CHROMIUM_WINDOWS]
    if os_name == 'Darwin':
        return list(_CHROMIUM_MACOS)
    return [p for p in (shutil.which(n) for n in _CHROMIUM_NAMES) if p]


def find_chromium() -> Optional[str]:
    "Path to an installed Chromium-family browser, or None"
    for exe in _chromium_candidates():
        if Path(exe).is_file():
            return exe
    return None


def prepare_profile(profile: Path, download_dir: Path, no_warnings: bool = False) -> None:
    """Settings for the dedicated profile, re-applied on every start: save to
    `download_dir` without asking, don't restore tabs, and (only if asked for)
    don't warn about downloads."""
    prefs = profile / 'Default' / 'Preferences'
    prefs.parent.mkdir(parents=True, exist_ok=True)
    try:
        d = json.loads(prefs.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    d.setdefault('download', {}).update({
        'prompt_for_download': False,
        'default_directory': str(download_dir),
        'directory_upgrade': True,
    })
    d.setdefault('savefile', {})['default_directory'] = str(download_dir)
    d.setdefault('profile', {}).update({'exit_type': 'Normal', 'exited_cleanly': True})
    if no_warnings:
        d.setdefault('safebrowsing', {}).update({'enabled': False, 'enhanced': False})
    prefs.write_text(json.dumps(d), encoding='utf-8')
    shutil.rmtree(profile / 'Default' / 'Sessions', ignore_errors=True)


def read_download_history(profile: Path, scratch: Path) -> Dict[str, Path]:
    """Finished downloads of a Chromium profile: {page URL: file}

    The live History database is locked by the browser, so a copy is read.
    """
    src = profile / 'Default' / 'History'
    if not src.exists():
        return {}

    tmp = scratch / '.history'
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, tmp)
        journal = Path(f'{src}-journal')
        if journal.exists():
            shutil.copyfile(journal, Path(f'{tmp}-journal'))
        con = sqlite3.connect(str(tmp))
        try:
            rows = con.execute(
                'SELECT tab_url, referrer, target_path FROM downloads WHERE state = 1 ORDER BY end_time'
            ).fetchall()
        finally:
            con.close()
    except (OSError, sqlite3.Error):
        return {}

    out = {}
    for tab, ref, path in rows:
        p = Path(path) if path else None
        if not p or not p.is_file():
            continue
        for u in (tab, ref):
            if u and '/start/' in u:
                out[u] = p
    return out


def _detach_kwargs() -> dict:
    if system() == 'Windows':
        return {'creationflags': subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session': True}


def _kill_by_profile(profile: Path) -> None:
    "Stop every browser process running on `profile`"
    flag = f'--user-data-dir={profile}'
    if system() == 'Windows':
        needle = flag.replace("'", "''")
        script = (
            "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains('"
            + needle +
            "') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        cmd = ['powershell', '-NoProfile', '-NonInteractive', '-Command', script]
    else:
        cmd = ['pkill', '-f', '--', flag]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _load_map(path: Path) -> Dict[str, str]:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def cached(url: str, to: Path) -> Optional[Path]:
    "Archive fetched through the browser on an earlier run, if still in `to`"
    name = _load_map(Path(to) / 'moddb-browser.json').get(url)
    if name and (Path(to) / name).is_file():
        return Path(to) / name
    return None


class BrowserFetcher:
    """Downloads ModDB pages through the user's browser

    Argument(s):
    * cache -- Folder where finished archives are stored (the launcher's download folder)

    State kept in `cache`: *moddb-browser.json* (ModDB page -> archive name),
    *prefetch/* (files downloaded ahead), *browser-profile/* (dedicated profile)
    and *browser-downloads/* (the dedicated profile's download folder).
    """

    def __init__(self, cache: Path) -> None:
        self.cache = Path(cache)
        self.map_file = self.cache / 'moddb-browser.json'
        self.stage_dir = self.cache / 'prefetch'
        self.profile: Optional[Path] = None
        self.command = self._pick_browser()

        if settings.download_dir:
            self.download_dir = Path(expanduser(settings.download_dir))
        elif self.profile is not None:
            self.download_dir = self.cache / 'browser-downloads'
        else:
            self.download_dir = self._system_downloads()
        self.download_dir.mkdir(parents=True, exist_ok=True)
        if self.profile is not None:
            prepare_profile(self.profile, self.download_dir, settings.no_warnings)

        self.queue: List[str] = []
        self.inflight: Dict[str, list] = {}  # url -> [time opened, retries]
        self.tabs = 0
        self.last_idx: Optional[int] = None
        self.direction = 1
        self.first_proc: Optional[subprocess.Popen] = None
        self.announced = False
        atexit.register(self.finish)

    # ---- setup ----
    @staticmethod
    def _system_downloads() -> Path:
        try:
            from platformdirs import user_downloads_path
            return Path(user_downloads_path())
        except Exception:
            return Path.home() / 'Downloads'

    def _pick_browser(self) -> Optional[List[str]]:
        """A Chromium-family browser on a profile of its own; None means the
        system's default browser (one download at a time)."""
        if settings.browser:
            cmd = shlex.split(settings.browser, posix=system() != 'Windows')
            for a in cmd:  # a Chromium command on its own profile still allows parallel downloads
                if a.startswith('--user-data-dir='):
                    self.profile = Path(expanduser(a.split('=', 1)[1].strip('"')))
            return cmd

        exe = find_chromium()
        if not exe:
            return None

        self.profile = self.cache / 'browser-profile'
        cmd = [exe, f'--user-data-dir={self.profile}', '--password-store=basic',
               '--no-first-run', '--no-default-browser-check']
        if settings.no_warnings:
            cmd.append('--disable-features=InsecureDownloadWarnings')
        return cmd

    @property
    def parallel(self) -> bool:
        return self.profile is not None and settings.parallel > 1

    # ---- cache map ----
    def load_map(self) -> Dict[str, str]:
        return _load_map(self.map_file)

    def remember(self, url: str, name: str) -> None:
        m = self.load_map()
        m[url] = name
        self.map_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.map_file.with_suffix('.tmp')
        tmp.write_text(json.dumps(m, indent=1, sort_keys=True), encoding='utf-8')
        tmp.replace(self.map_file)

    def _load_staged(self) -> Dict[str, str]:
        try:
            return json.loads((self.stage_dir / 'index.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def _save_staged(self, staged: Dict[str, str]) -> None:
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        (self.stage_dir / 'index.json').write_text(json.dumps(staged, indent=1), encoding='utf-8')

    # ---- browser ----
    def _banner(self) -> None:
        if self.announced:
            return
        self.announced = True
        print(ui.c(
            '\n' + '=' * 72 +
            '\n  ModDB is asking for a browser check (Cloudflare).'
            '\n  A browser window is opening: solve the check if one appears and the'
            '\n  downloads start by themselves. Leave the browser open until the'
            f'\n  install ends. Files land in {self.download_dir}' +
            ('' if self.profile else ";\n  don't download anything else there meanwhile") +
            '.\n' + '=' * 72, ui.YELLOW, ui.BOLD), flush=True)

    def open_tab(self, url: str) -> None:
        if self.command is None:
            webbrowser.open(url, new=2)
        else:
            p = subprocess.Popen(self.command + [url], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, **_detach_kwargs())
            if self.first_proc is None:
                self.first_proc = p
        self.tabs += 1

    def restart_browser(self) -> None:
        "Close the dedicated browser and its many finished tabs"
        if self.first_proc is not None and self.first_proc.poll() is None:
            self.first_proc.terminate()
            try:
                self.first_proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
        _kill_by_profile(self.profile)
        self.first_proc = None
        time.sleep(3)
        prepare_profile(self.profile, self.download_dir, settings.no_warnings)
        self.tabs = 0

    def _snapshot(self) -> set:
        try:
            return {p.name for p in self.download_dir.iterdir()}
        except FileNotFoundError:
            self.download_dir.mkdir(parents=True, exist_ok=True)
            return set()

    @staticmethod
    def _is_partial(name: str) -> bool:
        return name.endswith(PARTIAL_SUFFIXES) or name.startswith(PARTIAL_PREFIXES) or name.startswith('.')

    def _partial_size(self) -> int:
        total = 0
        for n in self._snapshot():
            if self._is_partial(n):
                try:
                    total += (self.download_dir / n).stat().st_size
                except OSError:
                    pass
        return total

    # ---- public entry point ----
    def set_queue(self, urls: List[str]) -> None:
        "ModDB pages the installer will ask for, in its order: lets downloads run ahead"
        self.queue = list(dict.fromkeys(u for u in urls if u))

    def fetch(self, url: str) -> Path:
        "Download `url` through the browser and return the finished file"
        self._banner()
        if self.parallel:
            return self._fetch_parallel(url)
        return self._fetch_sequential(url)

    # ---- sequential: any browser, the next finished file is the one asked for ----
    def _fetch_sequential(self, url: str) -> Path:
        while True:
            got = self._wait_new_file(url)
            if archive_ok(got):
                return got
            print(f'  ! {got.name} is not a valid archive; downloading it again', flush=True)
            got.unlink(missing_ok=True)

    def _wait_new_file(self, url: str) -> Path:  # noqa: C901
        before = self._snapshot()
        self.open_tab(url)
        print(f'  - Waiting for the browser download of {url}', flush=True)
        t0, last, stable, cand = time.time(), -1, 0, None
        psize, pchange, warned = -1, time.time(), False
        progress = Progress()
        while True:
            time.sleep(2)
            new = [self.download_dir / n for n in self._snapshot() - before]
            partial = [p for p in new if self._is_partial(p.name)]
            done = [p for p in new if p not in partial and p.is_file() and p.stat().st_size > 0]
            if partial:
                size = sum(p.stat().st_size for p in partial if p.exists())
                if size != psize:
                    psize, pchange, warned = size, time.time(), False
                elif not warned and time.time() - pchange > STALL_WARNING:
                    self._stall_warning()
                    warned = True
                progress.show(size)
                stable = 0
                continue
            if done:
                c = max(done, key=lambda p: p.stat().st_mtime)
                size = c.stat().st_size
                if c == cand and size == last:
                    stable += 1
                else:
                    cand, last, stable = c, size, 0
                if stable >= 2:
                    print('\r    ' + ui.c(f'got {c.name} ({human(size)})', ui.GREEN) + ' ' * 40, flush=True)
                    return c
            else:
                progress.show(0)
            if not partial and not done and time.time() - t0 > 600 and int(time.time() - t0) % 300 < 2:
                print(f'\n  ! still waiting for {url} (is the browser showing a check or an error?)', flush=True)

    @staticmethod
    def _stall_warning() -> None:
        print(
            '\n  ! no browser download has grown for 5 minutes. Look at the browser: a'
            "\n    download waiting for 'Keep' (or use --browser-no-warnings), a"
            "\n    'Save as' dialog, a failed download to retry, or a check to solve. Waiting...",
            flush=True
        )

    # ---- parallel: the dedicated profile's history says which page each file came from ----
    def _history(self) -> Dict[str, Path]:
        return read_download_history(self.profile, self.stage_dir)

    def _stage(self, url: str, path: Path, staged: Dict[str, str]) -> None:
        dst = self.stage_dir / mod_id(url) / path.name  # original name, one folder per mod
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(dst))
        staged[url] = str(dst)
        self._save_staged(staged)

    def _collect(self, staged: Dict[str, str]) -> None:
        "Move finished in-flight downloads to the staging folder"
        done = self._history()
        for u in list(self.inflight):
            p = done.get(u)
            if not p:
                continue
            if archive_ok(p):
                self._stage(u, p, staged)
                del self.inflight[u]
                continue
            print(f'\n  ! {p.name} is not a valid archive; downloading it again', flush=True)
            p.unlink(missing_ok=True)
            self.inflight[u][1] += 1
            if self.inflight[u][1] <= 3:
                self.open_tab(u)

    def _top_up(self, url: str, staged: Dict[str, str]) -> None:
        "Keep `settings.parallel` downloads going: the requested page and the next ones in line"
        if url not in self.queue:
            return
        i = self.queue.index(url)
        if self.last_idx is not None and i != self.last_idx:
            self.direction = 1 if i > self.last_idx else -1
        self.last_idx = i
        known = self.load_map()
        j = i
        while len(self.inflight) < settings.parallel and self.tabs < RESTART_AT:
            j += self.direction
            if not 0 <= j < len(self.queue):
                break
            u = self.queue[j]
            if u in self.inflight or u in staged:
                continue
            if known.get(u) and (self.cache / known[u]).is_file():
                continue
            self.inflight[u] = [time.time(), 0]
            self.open_tab(u)

    def _take_staged(self, url: str, staged: Dict[str, str]) -> Optional[Path]:
        if url not in staged:  # finished on an earlier run, still in the download folder?
            p = self._history().get(url)
            if p and archive_ok(p):
                self._stage(url, p, staged)
        if url in staged and Path(staged[url]).is_file():
            p = Path(staged.pop(url))
            self._save_staged(staged)
            return p
        return None

    def _fetch_parallel(self, url: str) -> Path:
        staged = self._load_staged()
        p = self._take_staged(url, staged)
        if p:
            print('  - ' + ui.c(f'{p.name} already downloaded in the background', ui.GREEN), flush=True)
            self._collect(staged)
            self._top_up(url, staged)  # keep the next ones coming
            return p

        if url not in self.inflight:
            if not self.inflight and self.tabs >= RESTART_AT:
                self.restart_browser()
            self.inflight[url] = [time.time(), 0]
            self.open_tab(url)
        print(f'  - Waiting for the browser download of {url}' +
              (f' ({len(self.inflight)} downloading)' if len(self.inflight) > 1 else ''), flush=True)

        psize, pchange, warned = -1, time.time(), False
        progress = Progress()
        while True:
            self._collect(staged)
            self._top_up(url, staged)
            if url in staged:
                p = Path(staged.pop(url))
                self._save_staged(staged)
                print('\r    ' + ui.c(f'got {p.name} ({human(p.stat().st_size)})', ui.GREEN) + ' ' * 40, flush=True)
                return p
            size = self._partial_size()
            if size != psize:
                psize, pchange, warned = size, time.time(), False
            elif not warned and time.time() - pchange > STALL_WARNING:
                self._stall_warning()
                warned = True
            progress.show(size)
            time.sleep(3)

    def finish(self) -> None:
        """At exit: keep in the cache what was downloaded ahead but not used yet,
        so a later run finds it instead of downloading it again."""
        if self.profile is None:
            return
        try:
            staged = self._load_staged()
            if not staged and not self.inflight:
                return
            self._collect(staged)
            for u, f in list(staged.items()):
                f = Path(f)
                if f.is_file():
                    name = f'moddb-{f.parent.name}-{f.name}'
                    shutil.move(str(f), str(self.cache / name))
                    self.remember(u, name)
                del staged[u]
            self._save_staged(staged)
        except Exception:
            pass


_fetchers: Dict[str, BrowserFetcher] = {}
_queue: List[str] = []
_state = {'fails': 0}


def get_fetcher(cache: Path) -> BrowserFetcher:
    "One `BrowserFetcher` per cache folder"
    key = str(Path(cache).resolve())
    if key not in _fetchers:
        _fetchers[key] = BrowserFetcher(Path(cache))
        if _queue:
            _fetchers[key].set_queue(_queue)
    return _fetchers[key]


def set_queue(urls: List[str]) -> None:
    "ModDB pages the installer is about to ask for, in order"
    _queue[:] = list(dict.fromkeys(u for u in urls if u))
    for f in _fetchers.values():
        f.set_queue(_queue)


def use_browser() -> bool:
    "True when ModDB downloads should go straight to the browser"
    return settings.mode == 'browser' or (settings.mode == 'auto' and _state['fails'] >= 2)


def direct_failed() -> None:
    "Count a direct ModDB download that was refused; two of them switch to the browser"
    _state['fails'] += 1


__all__ = [
    'BrowserFetcher', 'archive_ok', 'cached', 'configure', 'direct_failed', 'get_fetcher',
    'set_queue', 'settings', 'use_browser',
]
