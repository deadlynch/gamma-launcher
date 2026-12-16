"""
Interactive menu: what runs when the launcher is started without arguments
(e.g. a double click on gamma-launcher.exe). Install, update, play and the
usual chores, with sensible defaults and no command line to type.
"""

import json
import locale
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from platform import system
from typing import Callable, Optional

from platformdirs import user_config_path

from launcher import __title__, __version__, mo2, ui

WINDOWS = system() == 'Windows'
NEEDED_GB = 150
MARKER = '.gamma-launcher-installed'

TEXT = {
    'pt': {
        'title': 'Instalador do S.T.A.L.K.E.R. G.A.M.M.A.',
        'folder': 'Pasta',
        'free': 'livres',
        'st_none': 'Status: ainda não instalado',
        'st_partial': 'Status: instalação incompleta (escolha Instalar para continuar de onde parou)',
        'st_ok': 'Status: instalado',
        'revision': 'versão do G.A.M.M.A.',
        'm_install': 'Instalar o G.A.M.M.A.',
        'm_resume': 'Continuar a instalação',
        'm_play': 'Jogar',
        'm_update': 'Atualizar o G.A.M.M.A.',
        'm_shaders': 'Limpar o cache de shaders (depois de atualizar, ou se o jogo travar ao carregar)',
        'm_open': 'Abrir a pasta do jogo',
        'm_folder': 'Trocar a pasta de instalação',
        'm_exit': 'Sair',
        'choose': 'Escolha uma opção e tecle Enter: ',
        'invalid': 'Opção inválida.',
        'enter': 'Tecle Enter para voltar ao menu...',
        'enter_exit': 'Tecle Enter para fechar...',
        'yes': 's',
        'yn': '[S/n]',
        'need_7z': 'Falta o 7-Zip, que o instalador usa para abrir os arquivos baixados.',
        'need_7z_how': 'Vou abrir a página do 7-Zip: baixe a versão "64-bit x64", instale (Avançar, Avançar)\n'
                       'e volte aqui.',
        'need_7z_wait': 'Depois de instalar o 7-Zip, tecle Enter (ou escreva "sair"): ',
        'space_low': 'Atenção: o disco de {folder} tem {free} livres; a instalação precisa de uns {need} GB.',
        'space_go': 'Continuar mesmo assim?',
        'long_path': 'Atenção: pastas com caminho longo dão problema no G.A.M.M.A. (limite de 260 caracteres\n'
                     'do Windows). Prefira algo curto, como C:\\GAMMA.',
        'protected': 'Essa pasta é protegida pelo Windows e dá problema com mods. Escolha outra, como C:\\GAMMA.',
        'install_intro': 'O G.A.M.M.A. vai ser instalado em {folder}.\n'
                         'São ~{need} GB e algumas horas, dependendo da internet. Pode deixar rodando.\n\n'
                         'O ModDB às vezes bloqueia downloads automáticos (acontece muito no Brasil). Quando isso\n'
                         'acontecer, uma janela do navegador abre sozinha, com um perfil separado do seu:\n'
                         '  - se pedir a verificação "sou humano", resolva;\n'
                         '  - não feche essa janela até o fim: os downloads seguem sozinhos.\n\n'
                         'Se a instalação parar ou der erro, é só escolher a mesma opção de novo:\n'
                         'ela continua de onde parou, sem baixar de novo o que já baixou.',
        'start': 'Começar?',
        'update_intro': 'Vai baixar e aplicar as novidades do G.A.M.M.A. Suas configurações (user.ltx) são mantidas.',
        'done_install': 'Pronto! O G.A.M.M.A. está instalado. Volte ao menu e escolha "Jogar".',
        'done_update': 'G.A.M.M.A. atualizado. Recomendo limpar o cache de shaders antes de jogar.',
        'failed': 'Algo deu errado:',
        'failed_hint': 'Escolha a mesma opção de novo para continuar de onde parou.\n'
                       'Se o erro se repetir, mande o arquivo de log para quem te passou o instalador:',
        'interrupted': 'Interrompido. Escolha a mesma opção de novo para continuar de onde parou.',
        'not_installed': 'O G.A.M.M.A. ainda não está instalado nessa pasta.',
        'play_linux': 'No Linux, o jogo roda pelo Wine/Proton: use o gamma-linux\n'
                      '(https://github.com/deadlynch/gamma-linux) ou abra o ModOrganizer.exe pelo Proton.',
        'launching': 'Abrindo o Mod Organizer com o {exe}... (a primeira vez demora, compilando shaders)',
        'shaders_done': 'Cache de shaders apagado. O primeiro carregamento vai demorar um pouco mais.',
        'ask_folder': 'Nova pasta de instalação (Enter para manter {folder}): ',
        'folder_saved': 'Pasta definida: {folder}',
        'log': 'Log',
    },
    'en': {
        'title': 'S.T.A.L.K.E.R. G.A.M.M.A. installer',
        'folder': 'Folder',
        'free': 'free',
        'st_none': 'Status: not installed yet',
        'st_partial': 'Status: unfinished install (choose Install to resume where it stopped)',
        'st_ok': 'Status: installed',
        'revision': 'G.A.M.M.A. version',
        'm_install': 'Install G.A.M.M.A.',
        'm_resume': 'Resume the install',
        'm_play': 'Play',
        'm_update': 'Update G.A.M.M.A.',
        'm_shaders': 'Clear the shader cache (after an update, or if the game hangs while loading)',
        'm_open': 'Open the game folder',
        'm_folder': 'Change the install folder',
        'm_exit': 'Exit',
        'choose': 'Pick an option and press Enter: ',
        'invalid': 'Invalid option.',
        'enter': 'Press Enter to go back to the menu...',
        'enter_exit': 'Press Enter to close...',
        'yes': 'y',
        'yn': '[Y/n]',
        'need_7z': '7-Zip is missing; the installer uses it to open the downloaded archives.',
        'need_7z_how': 'I will open the 7-Zip page: get the "64-bit x64" version, install it (Next, Next)\n'
                       'and come back here.',
        'need_7z_wait': 'Once 7-Zip is installed, press Enter (or type "exit"): ',
        'space_low': 'Warning: the drive of {folder} has {free} free; the install needs about {need} GB.',
        'space_go': 'Go on anyway?',
        'long_path': 'Warning: long paths break G.A.M.M.A. (Windows 260 character limit).\n'
                     'Prefer something short, like C:\\GAMMA.',
        'protected': 'Windows protects this folder and mods break there. Pick another one, like C:\\GAMMA.',
        'install_intro': 'G.A.M.M.A. will be installed in {folder}.\n'
                         'That is ~{need} GB and a few hours, depending on your connection. Let it run.\n\n'
                         'ModDB sometimes blocks automated downloads. When it does, a browser window opens\n'
                         'on its own, with a profile separate from yours:\n'
                         '  - if it asks for the "are you human" check, solve it;\n'
                         '  - keep that window open until the end: downloads go on by themselves.\n\n'
                         'If the install stops or fails, just choose the same option again:\n'
                         'it resumes where it stopped and does not download again what it already has.',
        'start': 'Start?',
        'update_intro': 'Downloads and applies what is new in G.A.M.M.A. Your settings (user.ltx) are kept.',
        'done_install': 'Done! G.A.M.M.A. is installed. Go back to the menu and choose "Play".',
        'done_update': 'G.A.M.M.A. updated. Clearing the shader cache before playing is a good idea.',
        'failed': 'Something went wrong:',
        'failed_hint': 'Choose the same option again to resume where it stopped.\n'
                       'If the error comes back, send the log file to whoever gave you this installer:',
        'interrupted': 'Interrupted. Choose the same option again to resume where it stopped.',
        'not_installed': 'G.A.M.M.A. is not installed in this folder yet.',
        'play_linux': 'On Linux the game runs through Wine/Proton: use gamma-linux\n'
                      '(https://github.com/deadlynch/gamma-linux) or start ModOrganizer.exe with Proton.',
        'launching': 'Starting Mod Organizer with {exe}... (the first time is slow, shaders compile)',
        'shaders_done': 'Shader cache cleared. The first load will take a bit longer.',
        'ask_folder': 'New install folder (Enter to keep {folder}): ',
        'folder_saved': 'Folder set: {folder}',
        'log': 'Log',
    },
}


def _lang() -> str:
    forced = os.getenv('GAMMA_LANG')
    if forced:
        return 'pt' if forced.lower().startswith('pt') else 'en'
    if WINDOWS:
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            # Primary language id 0x16: Portuguese, in the display language or in the region
            # (a Brazilian on an English Windows usually still has the pt-BR region)
            ids = (k32.GetUserDefaultUILanguage(), k32.GetUserDefaultLCID())
            return 'pt' if any(i & 0x3ff == 0x16 for i in ids) else 'en'
        except Exception:
            pass
    loc = os.getenv('LC_ALL') or os.getenv('LC_MESSAGES') or os.getenv('LANG') or (locale.getlocale()[0] or '')
    return 'pt' if loc.lower().startswith('pt') else 'en'


T = TEXT[_lang()]


class _Tee:
    "Copy what goes to the console into the log file too"

    def __init__(self, stream, log):
        self._stream, self._log = stream, log

    def write(self, s):
        self._stream.write(ui.colorize(s))
        if s.startswith('\r') and '\n' not in s:
            return len(s)  # a progress line redrawn in place: console only, keeps the log readable
        try:
            self._log.write(ui.strip(s))
        except (ValueError, OSError):
            pass
        return len(s)

    def flush(self):
        self._stream.flush()
        try:
            self._log.flush()
        except (ValueError, OSError):
            pass

    def __getattr__(self, name):
        return getattr(self._stream, name)


class Interactive:

    def __init__(self, run_command: Callable[[list], None]) -> None:
        self._run_command = run_command
        self._settings_file = user_config_path(__title__) / 'interactive.json'
        self.home = Path(self._load().get('home') or self._default_home())

    # -- settings -----------------------------------------------------------------
    @staticmethod
    def _default_home() -> str:
        return 'C:\\GAMMA' if WINDOWS else str(Path.home() / 'Games' / 'gamma')

    def _load(self) -> dict:
        try:
            return json.loads(self._settings_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        self._settings_file.parent.mkdir(parents=True, exist_ok=True)
        self._settings_file.write_text(json.dumps({'home': str(self.home)}), encoding='utf-8')

    # -- paths & state ------------------------------------------------------------
    @property
    def anomaly(self) -> Path:
        return self.home / 'Anomaly'

    @property
    def gamma(self) -> Path:
        return self.home / 'GAMMA'

    @property
    def cache(self) -> Path:
        return self.home / 'cache'

    @property
    def log_file(self) -> Path:
        return self.home / 'gamma-launcher.log'

    def state(self) -> str:
        if (self.home / MARKER).exists():
            return 'ok'
        if self.anomaly.exists() or self.gamma.exists():
            return 'partial'
        return 'none'

    def revision(self) -> Optional[str]:
        try:
            return (self.gamma / ".Grok's Modpack Installer" / 'revision.txt').read_text().strip()[:12]
        except OSError:
            return None

    def free_bytes(self) -> Optional[int]:
        p = self.home
        while not p.exists() and p.parent != p:
            p = p.parent
        try:
            return shutil.disk_usage(p).free
        except OSError:
            return None

    # -- small helpers ------------------------------------------------------------
    @staticmethod
    def _gib(n: Optional[int]) -> str:
        return '?' if n is None else f'{n / 1024 ** 3:.0f} GB'

    @staticmethod
    def _ask(prompt: str) -> str:
        try:
            return input(prompt).strip()
        except EOFError:
            # No console input left (closed window, piped stdin): leave instead of looping
            print()
            raise KeyboardInterrupt

    def _confirm(self, prompt: str) -> bool:
        a = self._ask(f'{prompt} {T["yn"]} ').lower()
        return a in ('', T['yes'], 'y', 's', 'sim', 'yes')

    def _pause(self, key: str = 'enter') -> None:
        print()
        self._ask(T[key])

    @staticmethod
    def _clear() -> None:
        os.system('cls' if WINDOWS else 'clear')

    # -- checks ---------------------------------------------------------------------
    @staticmethod
    def _find_7z() -> bool:
        if shutil.which('7z'):
            return True
        for d in ('C:\\Program Files\\7-Zip', 'C:\\Program Files (x86)\\7-Zip'):
            if Path(d, '7z.exe').exists():
                os.environ['PATH'] += os.pathsep + d
                return True
        return False

    def _ensure_7z(self) -> bool:
        if not WINDOWS or self._find_7z():
            return True
        print(ui.c(T['need_7z'], ui.YELLOW, ui.BOLD))
        print(T['need_7z_how'])
        import webbrowser
        webbrowser.open('https://www.7-zip.org/')
        while not self._find_7z():
            if self._ask(T['need_7z_wait']).lower() in ('sair', 'exit', 'q'):
                return False
        return True

    def _check_folder(self) -> bool:
        h = str(self.home).lower()
        if WINDOWS and ('program files' in h or '\\windows' in h):
            print(ui.c(T['protected'], ui.RED, ui.BOLD))
            return False
        if WINDOWS and len(str(self.home)) > 30:
            print(ui.c(T['long_path'], ui.YELLOW, ui.BOLD))
            if not self._confirm(T['space_go']):
                return False
        return True

    def _check_space(self) -> bool:
        free = self.free_bytes()
        if free is not None and free < NEEDED_GB * 1024 ** 3 and self.state() == 'none':
            msg = T['space_low'].format(folder=self.home, free=self._gib(free), need=NEEDED_GB)
            print(ui.c(msg, ui.YELLOW, ui.BOLD))
            return self._confirm(T['space_go'])
        return True

    # -- actions --------------------------------------------------------------------
    def _logged(self, fn: Callable[[], None]) -> bool:
        "Run `fn` with the console copied to the log; report errors in plain words"
        self.home.mkdir(parents=True, exist_ok=True)
        with open(self.log_file, 'a', encoding='utf-8', errors='replace') as log:
            log.write(f'\n===== {datetime.now():%Y-%m-%d %H:%M:%S} gamma-launcher {__version__} =====\n')
            out, err = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = _Tee(out, log), _Tee(err, log)
            try:
                fn()
                return True
            except KeyboardInterrupt:
                print('\n' + ui.c(T['interrupted'], ui.YELLOW, ui.BOLD))
            except BaseException as e:  # SystemExit from argparse included
                import traceback
                log.write(traceback.format_exc())
                msg = f'{T["failed"]} {e.__class__.__name__}: {e}'
                print('\n' + ui.c(msg, ui.RED, ui.BOLD) + '\n')
                print(T['failed_hint'])
                print(f'  {self.log_file}')
            finally:
                sys.stdout, sys.stderr = out, err
        return False

    def _full_install(self, update: bool) -> bool:
        cmd = [
            'full-install',
            '--anomaly', str(self.anomaly),
            '--gamma', str(self.gamma),
            '--cache-directory', str(self.cache),
            '--keep-going', '--browser-no-warnings',
        ]
        if update:
            cmd.append('--preserve-user-config')

        def go():
            self._run_command(cmd)
            if WINDOWS:
                mo2.configure(self.gamma, self.anomaly)
            (self.home / MARKER).write_text(f'{__version__}\n')

        return self._logged(go)

    def install(self) -> None:
        if not (self._check_folder() and self._ensure_7z() and self._check_space()):
            return
        print()
        print(T['install_intro'].format(folder=self.home, need=NEEDED_GB))
        print()
        if not self._confirm(T['start']):
            return
        if self._full_install(update=False):
            print('\n' + ui.c(T['done_install'], ui.GREEN, ui.BOLD))

    def update(self) -> None:
        if not self._ensure_7z():
            return
        print(T['update_intro'])
        if not self._confirm(T['start']):
            return
        if self._full_install(update=True):
            print('\n' + ui.c(T['done_update'], ui.GREEN, ui.BOLD))

    def play(self) -> None:
        if self.state() != 'ok':
            print(T['not_installed'])
            return
        if not WINDOWS:
            print(T['play_linux'])
            return

        def go():
            title = mo2.configure(self.gamma, self.anomaly)
            print(T['launching'].format(exe=title))
            subprocess.Popen([str(self.gamma / 'ModOrganizer.exe'), f'moshortcut://:{title}'], cwd=self.gamma)

        self._logged(go)

    def shaders(self) -> None:
        def go():
            self._run_command(['purge-shader-cache', '--anomaly', str(self.anomaly)])
            print(T['shaders_done'])
        self._logged(go)

    def open_folder(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        if WINDOWS:
            os.startfile(self.home)  # noqa: (Windows only)
        else:
            subprocess.Popen(['xdg-open', str(self.home)])

    def change_folder(self) -> None:
        a = self._ask(T['ask_folder'].format(folder=self.home)).strip('"\'')
        if not a:
            return
        old = self.home
        self.home = Path(a).expanduser()
        if not self._check_folder():
            self.home = old
            return
        self._save()
        print(T['folder_saved'].format(folder=self.home))

    # -- menu -------------------------------------------------------------------------
    def _menu(self):
        st = self.state()
        if st == 'ok':
            return [
                ('1', T['m_play'], self.play),
                ('2', T['m_update'], self.update),
                ('3', T['m_shaders'], self.shaders),
                ('4', T['m_open'], self.open_folder),
                ('5', T['m_folder'], self.change_folder),
            ]
        return [
            ('1', T['m_resume'] if st == 'partial' else T['m_install'], self.install),
            ('2', T['m_folder'], self.change_folder),
        ] + ([('3', T['m_open'], self.open_folder)] if st == 'partial' else [])

    def run(self) -> None:
        while True:
            self._clear()
            print(ui.c('=' * 64, ui.CYAN))
            print('  ' + ui.c(T['title'], ui.BOLD) + ui.c(f'  (gamma-launcher {__version__})', ui.DIM))
            print(ui.c('=' * 64, ui.CYAN))
            print(f'  {T["folder"]}: ' + ui.c(str(self.home), ui.BOLD) +
                  f'  ({self._gib(self.free_bytes())} {T["free"]})')
            st = self.state()
            line = T['st_' + st]
            rev = self.revision() if st == 'ok' else None
            color = {'ok': ui.GREEN, 'partial': ui.YELLOW}.get(st, ui.DIM)
            print('  ' + ui.c(line, color) + (f' - {T["revision"]} {rev}' if rev else ''))
            print()
            items = self._menu()
            for key, label, _ in items:
                print('  ' + ui.c(f'{key})', ui.CYAN, ui.BOLD) + f' {label}')
            print('  ' + ui.c('0)', ui.CYAN, ui.BOLD) + f' {T["m_exit"]}')
            print()
            choice = self._ask(T['choose'])
            if choice in ('0', 'q', 'sair', 'exit'):
                return
            action = next((fn for key, _, fn in items if key == choice), None)
            print()
            if not action:
                print(ui.c(T['invalid'], ui.YELLOW))
            else:
                action()
            self._pause()


def run(run_command: Callable[[list], None]) -> None:
    "Entry point used by `launcher.cli.main` when there are no arguments"
    ui.enabled()  # turns on colors (and ANSI sequences on Windows) once
    try:
        Interactive(run_command).run()
    except KeyboardInterrupt:
        pass
