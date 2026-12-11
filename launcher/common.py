from typing import Tuple

folder_to_install: Tuple[str] = ('appdata', 'db', 'gamedata')
"Folder to lookout for GAMMA mods installation"

anomaly_arg = {
    "--anomaly": {
        "help": "Path to ANOMALY directory",
        "required": True,
        "type": str
    }
}
"Common arg(s) for Anomaly commands"

gamma_arg = {
    "--gamma": {
        "help": "Path to GAMMA directory",
        "required": True,
        "type": str
    }
}
"Common arg(s) for GAMMA commands"

cache_dir_arg = {
    "--cache-directory": {
        "help": "Path to cache directory",
        "type": str,
        "dest": "cache_path"
    }
}
"Common arg(s) for cache directory function"

moddb_args = {
    "--moddb-mode": {
        "help": "How to download from ModDB: 'direct', 'browser' (through your browser, for networks "
                "where ModDB's Cloudflare check always blocks scripts), or 'auto' (direct, switching to "
                "the browser when ModDB refuses). Default: auto, or GAMMA_MODDB_MODE",
        "choices": ("auto", "direct", "browser"),
        "default": None,
        "dest": "moddb_mode",
    },
    "--browser": {
        "help": "Browser command for ModDB downloads (default: a Chromium-family browser on a profile "
                "of its own, else the system browser), or GAMMA_BROWSER",
        "type": str,
        "default": None,
        "dest": "browser_browser",
    },
    "--browser-parallel": {
        "help": "Browser downloads to run at once (default 3, or GAMMA_PARALLEL)",
        "type": int,
        "default": None,
        "dest": "browser_parallel",
    },
    "--browser-download-dir": {
        "help": "Folder the browser saves to (default: inside the cache with the dedicated profile, "
                "else your Downloads folder), or GAMMA_DOWNLOAD_DIR",
        "type": str,
        "default": None,
        "dest": "browser_download_dir",
    },
    "--browser-no-warnings": {
        "help": "Turn off download warnings in the dedicated browser profile, so downloads never "
                "wait for 'Keep' (or GAMMA_BROWSER_NO_WARNINGS=1)",
        "action": "store_true",
        "dest": "browser_no_warnings",
    },
}
"Common arg(s) for commands downloading from ModDB"
