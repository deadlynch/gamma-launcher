from typing import Optional

from launcher.mods.info import ModInfo

from .base import DefaultDownloader, g_session
from .moddb import ModDBDownloader

try:
    from .github.git import GithubDownloader
    USING_GIT = True
except Exception:
    # Git is optional: GitHub repositories are then fetched as zip files
    # (the CLI tells about it; the interactive menu does not bother the user)
    from .github.legacy import GithubDownloader
    USING_GIT = False


__all__ = [
    'DefaultDownloader', 'GithubDownloader', 'g_session', 'ModDBDownloader'
]


def DownloaderFactory(info: ModInfo) -> Optional[DefaultDownloader | GithubDownloader | ModDBDownloader]:
    "Return the correct downloader instance based of `launcher.mods.info` content"
    if not info.url:
        return None

    if 'moddb.com' in info.url:
        return ModDBDownloader(info.url, info.iurl)

    if 'github.com' in info.url and not info.url.endswith(('.zip', '.7z', '.rar')):
        return GithubDownloader(info.url)

    return DefaultDownloader(info.url, *(info.args or ()))
