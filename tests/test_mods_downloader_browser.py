import sqlite3

from argparse import Namespace
from pathlib import Path
from requests.exceptions import HTTPError
from shutil import copy
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from launcher.exceptions import HashError
from launcher.mods.downloader import browser
from launcher.mods.downloader.base import DefaultDownloader
from launcher.mods.downloader.moddb import ModDBDownloader

from common import basic_url, data_dir, MockedResponse, moddb_start_url, moddb_page_info


class ChunkedResponse(MockedResponse):
    "Response that fails after its first chunk, like a dropped connection"

    def iter_content(self, *args, **kwargs):
        yield self._file.read_bytes()[:100]
        raise HTTPError('connection dropped')


class Forbidden(MockedResponse):
    "What ModDB answers behind a Cloudflare challenge"

    def __init__(self) -> None:
        super().__init__(403, None)

    @property
    def text(self) -> str:
        return '<html><title>Just a moment...</title></html>'


def make_history(profile: Path, rows) -> None:
    db = profile / 'Default' / 'History'
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db))
    con.execute('CREATE TABLE downloads (tab_url TEXT, referrer TEXT, target_path TEXT, state INT, end_time INT)')
    con.executemany('INSERT INTO downloads VALUES (?, ?, ?, 1, ?)',
                    [(u, '', str(p), i) for i, (u, p) in enumerate(rows)])
    con.commit()
    con.close()


class SettingsTestCase(TestCase):

    def test_cli_overrides_env(self):
        s = browser.Settings()
        s.update(Namespace(moddb_mode='browser', browser_browser='foo --bar', browser_parallel=5,
                           browser_download_dir=None, browser_no_warnings=True))
        self.assertEqual(s.mode, 'browser')
        self.assertEqual(s.browser, 'foo --bar')
        self.assertEqual(s.parallel, 5)
        self.assertTrue(s.no_warnings)

    def test_missing_args_keep_defaults(self):
        s = browser.Settings()
        mode = s.mode
        s.update(Namespace())
        self.assertEqual(s.mode, mode)


class ArchiveOkTestCase(TestCase):

    def test_archives(self):
        self.assertTrue(browser.archive_ok(data_dir / 'test.zip'))
        self.assertTrue(browser.archive_ok(data_dir / 'test.7z'))

    def test_html_page_is_not_an_archive(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'page.zip'
            p.write_text('<html>Just a moment...</html>')
            self.assertFalse(browser.archive_ok(p))

    def test_truncated_zip(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'cut.zip'
            p.write_bytes((data_dir / 'test.zip').read_bytes()[:60])
            self.assertFalse(browser.archive_ok(p))


class HistoryTestCase(TestCase):

    def test_maps_page_to_file(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            f = d / 'mod.zip'
            f.write_bytes(b'x')
            make_history(d / 'profile', [(moddb_start_url, f), ('https://example.com/other', f),
                                         ('https://www.moddb.com/addons/start/1', d / 'gone.zip')])
            out = browser.read_download_history(d / 'profile', d / 'scratch')
            self.assertEqual(out, {moddb_start_url: f})


class FetcherTestCase(TestCase):

    def setUp(self):
        self._settings = dict(vars(browser.settings))

    def tearDown(self):
        vars(browser.settings).update(self._settings)
        browser._fetchers.clear()
        browser._state['fails'] = 0

    def test_sequential_picks_up_new_file(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            browser.settings.browser = 'true'  # no profile: sequential mode
            browser.settings.download_dir = str(d / 'dl')
            f = browser.BrowserFetcher(d / 'cache')
            self.assertFalse(f.parallel)

            def fake_open(url):
                copy(data_dir / 'test.zip', d / 'dl' / 'mod.zip')

            with patch.object(f, 'open_tab', side_effect=fake_open), patch('time.sleep'):
                got = f.fetch(moddb_start_url)
            self.assertEqual(got, d / 'dl' / 'mod.zip')

    def test_parallel_downloads_ahead(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            browser.settings.browser = f'true --user-data-dir={d / "profile"}'
            browser.settings.download_dir = str(d / 'dl')
            browser.settings.parallel = 2
            f = browser.BrowserFetcher(d / 'cache')
            self.assertTrue(f.parallel)
            urls = [f'https://www.moddb.com/addons/start/{i}' for i in range(3)]
            f.set_queue(urls)
            opened = []

            def fake_open(url):
                opened.append(url)
                p = d / 'dl' / f'{browser.mod_id(url)}.zip'
                copy(data_dir / 'test.zip', p)
                rows.append((url, p))

            rows = []

            def history():
                return {u: p for u, p in rows if p.exists()}

            with patch.object(f, 'open_tab', side_effect=fake_open), \
                 patch.object(f, '_history', side_effect=history), patch('time.sleep'):
                first = f.fetch(urls[0])
                self.assertEqual(opened, urls)  # the next ones started ahead
                second = f.fetch(urls[1])
                self.assertEqual(opened, urls)  # already there: no new tab
                f.finish()  # at exit, the unused one goes to the cache and is remembered

            self.assertEqual(first.name, '0.zip')
            self.assertEqual(second.name, '1.zip')
            self.assertEqual(browser.cached(urls[2], d / 'cache'), d / 'cache' / 'moddb-2-2.zip')


class ModDBFallbackTestCase(TestCase):

    def setUp(self):
        self._settings = dict(vars(browser.settings))
        browser._state['fails'] = 0

    def tearDown(self):
        vars(browser.settings).update(self._settings)
        browser._fetchers.clear()
        browser._state['fails'] = 0

    @patch('launcher.mods.downloader.moddb.g_session.get', return_value=Forbidden())
    def test_refused_goes_to_browser_and_is_cached(self, mock_get):
        browser.settings.mode = 'auto'
        with TemporaryDirectory() as d:
            d = Path(d)
            got = d / 'from-browser.zip'
            copy(data_dir / 'test.zip', got)

            with patch.object(browser.BrowserFetcher, 'fetch', return_value=got) as fetch:
                o = ModDBDownloader(moddb_start_url, moddb_page_info)
                archive = o.download(d, use_cached=True)
                fetch.assert_called_once_with(moddb_start_url)

            self.assertEqual(archive, d / 'moddb-277404-from-browser.zip')
            self.assertTrue(archive.exists())

            # Second run: found through the map, no request at all
            mock_get.reset_mock()
            o = ModDBDownloader(moddb_start_url, moddb_page_info)
            self.assertEqual(o.download(d, use_cached=True), archive)
            mock_get.assert_not_called()

    @patch('launcher.mods.downloader.moddb.g_session.get', return_value=Forbidden())
    def test_direct_mode_does_not_fall_back(self, mock_get):
        browser.settings.mode = 'direct'
        with TemporaryDirectory() as d, patch.object(browser.BrowserFetcher, 'fetch') as fetch:
            with self.assertRaises(Exception):
                ModDBDownloader(moddb_start_url, moddb_page_info).download(Path(d))
            fetch.assert_not_called()

    def test_two_refusals_switch_auto_to_browser(self):
        browser.settings.mode = 'auto'
        self.assertFalse(browser.use_browser())
        browser.direct_failed()
        self.assertFalse(browser.use_browser())
        browser.direct_failed()
        self.assertTrue(browser.use_browser())


class DirectDownloadTestCase(TestCase):

    def test_interrupted_download_leaves_only_part(self):
        with TemporaryDirectory() as d, patch(
            'launcher.mods.downloader.g_session.get', return_value=ChunkedResponse(200, data_dir / 'test.zip')
        ):
            d = Path(d)
            with self.assertRaises(HTTPError):
                DefaultDownloader(basic_url).download(d)
            self.assertFalse((d / 'leet.zip').exists())
            self.assertEqual((d / 'leet.zip.part').stat().st_size, 100)

    def test_resume_with_range(self):
        data = (data_dir / 'test.zip').read_bytes()
        with TemporaryDirectory() as d:
            d = Path(d)
            (d / 'leet.zip.part').write_bytes(data[:100])
            rest = d / 'rest'
            rest.write_bytes(data[100:])
            with patch('launcher.mods.downloader.g_session.get', return_value=MockedResponse(206, rest)) as get:
                # MockedResponse only accepts 200 in raise_for_status
                with patch.object(MockedResponse, 'raise_for_status'):
                    DefaultDownloader(basic_url).download(d)
            self.assertEqual(get.call_args.kwargs['headers'], {'Range': 'bytes=100-'})
            self.assertEqual((d / 'leet.zip').read_bytes(), data)
            self.assertFalse((d / 'leet.zip.part').exists())

    def test_hash_mismatch_after_download(self):
        with TemporaryDirectory() as d, patch(
            'launcher.mods.downloader.g_session.get', return_value=MockedResponse(200, data_dir / 'test.zip')
        ):
            d = Path(d)
            with self.assertRaises(HashError):
                DefaultDownloader(basic_url, filehash='0' * 32).download(d)
            self.assertFalse((d / 'leet.zip').exists())
