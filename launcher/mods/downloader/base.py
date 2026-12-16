""
from cloudscraper import create_scraper
from os.path import basename
from pathlib import Path
from re import compile
from requests.exceptions import ChunkedEncodingError, ConnectionError, HTTPError, Timeout
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential
from tqdm import tqdm
from urllib.parse import urlparse

from launcher import __version__, ui
from launcher.exceptions import HashError
from launcher.hash import check_hash
from launcher.archive import extract_archive

g_session = create_scraper(
    browser={
       "custom": f"pyGammaLauncher/{__version__}"
    }
)
"`cloudscraper` scraper object used for all HTTP requests"

REQUEST_TIMEOUT = (30, 120)
"(connect, read) timeout in seconds for downloads: a stalled connection is retried instead of hanging"


def _is_transient(e: BaseException) -> bool:
    "Errors worth retrying: network trouble and server-side (5xx) or rate-limit (429) answers"
    if isinstance(e, (ConnectionError, ChunkedEncodingError, Timeout)):
        return True
    if isinstance(e, HTTPError) and e.response is not None:
        return e.response.status_code >= 500 or e.response.status_code == 429
    return False


def _announce_retry(state) -> None:
    print(f"  ! {state.outcome.exception().__class__.__name__}, retrying "
          f"in {state.next_action.sleep:.0f}s (attempt {state.attempt_number + 1})...")


class DefaultDownloader:
    """Default downloader used to get an URL and save it to a file

    Argument(s):
    * url -- Remote file URL to download

    Keywords argument(s):
    * filename -- Force a filename instead of using URL basename
    * filehash -- File checksum if known
    """

    regexp_url = compile("https?://github.com/([\\w_.-]+)/([\\w_.-]+)(/archive/([\\w]+).zip)?")

    def __init__(self, url: str, filename: str = None, filehash: str = None) -> None:
        self._url = url
        self._archive = None
        self._archivehash = filehash

        self._user_wanted_name = filename

    def _set_archive_name(self, to: Path) -> None:
        if self._archive:
            return

        if self._user_wanted_name:
            self._archive = to / self._user_wanted_name
            return

        if 'github.com' in self._url:
            _, project, *_ = self.regexp_url.match(self._url).groups()
            self._archive = to / f"{project}-{basename(urlparse(self._url).path)}"
            return

        self._archive = to / basename(urlparse(self._url).path)

    @property
    def archive(self) -> Path:
        "Return a `pathlib.Path` object of the downloaded archive"
        if not self._archive:
            raise RuntimeError("archive not available, run check() or download() first")

        return self._archive

    @property
    def url(self) -> str:
        "Get URL"
        return self._url

    def _check_if_non_exist(self, to: Path, update_cache: bool = False) -> None:
        if not update_cache:
            raise HashError(f'Hash verification failed since {self._archive.name} does not exist')

        self.download(to)

        if self._archivehash:
            if not check_hash(self._archive, self._archivehash):
                raise HashError(f'Hash verification failed after download for {self._archive.name}')

    def _check_if_exist(self, to: Path, update_cache: bool = False) -> None:
        if not self._archivehash:
            return

        if check_hash(self._archive, self._archivehash):
            return

        if update_cache:
            self._archive.unlink()
            self._check_if_non_exist(to, update_cache)
            return

        raise HashError(f'Hash verification failed for {self._archive.name}')

    def check(self, to: Path, update_cache: bool = False) -> None:
        "Method used in `launcher.commands.CheckMD5` to verify file presence & checksum"
        self._set_archive_name(to)

        (self._check_if_exist if self._archive.exists() else self._check_if_non_exist)(to, update_cache)

    @retry(
        before_sleep=_announce_retry,
        reraise=True,
        retry=retry_if_exception(_is_transient),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=10, max=120)
    )
    def download(self, to: Path, use_cached=False, hash: str = None) -> Path:
        """Download the file

        The file is written to *<name>.part* and renamed when complete, so an
        interrupted download is never taken for a finished one; a later attempt
        resumes the partial file when the server allows it.

        Argument(s):
        * to -- Folder to save the file

        Keyword argument(s):
        * use_cached -- If set to True, no requests will be done if the file exists
        * hash -- If set in constructor or here, file checksum will be checked

        Return a `pathlib.Path` object like `self.archive`
        """
        self._set_archive_name(to)

        hash = hash or self._archivehash

        if self._archive.exists() and use_cached:
            if not hash:
                return self._archive

            if check_hash(self._archive, hash):
                return self._archive

        part = self._archive.with_name(self._archive.name + '.part')
        done = part.stat().st_size if part.exists() else 0
        headers = {'Range': f'bytes={done}-'} if done else {}

        r = g_session.get(self._url, stream=True, timeout=REQUEST_TIMEOUT, headers=headers)
        if done and r.status_code == 416:  # partial file already complete
            r.close()
        else:
            r.raise_for_status()
            resumed = done and r.status_code == 206
            total = r.headers.get('content-length')
            with open(part, 'ab' if resumed else 'wb') as f, tqdm(
                desc=f"  - Downloading {self._archive.name} ({self._url})",
                unit="iB", unit_scale=True, unit_divisor=1024,
                initial=done if resumed else 0,
                total=(int(total) + (done if resumed else 0)) if total and total.isdigit() else None,
                **ui.tqdm_colour(),
            ) as progress:
                for chunk in r.iter_content(chunk_size=1 * 1024 * 1024):
                    if chunk:
                        progress.update(f.write(chunk))

        part.replace(self._archive)

        if hash and not check_hash(self._archive, hash):
            self._archive.unlink()
            raise HashError(f'Hash verification failed after download for {self._archive.name}')

        return self._archive

    def extract(self, to: Path) -> None:
        """Extract the dowloaded archive

        Argument(s):
        * to -- Path object pointing to the directory to use for extraction
        """
        extract_archive(self.archive, to)
