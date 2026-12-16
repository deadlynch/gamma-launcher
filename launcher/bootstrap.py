"""
"""

from pathlib import Path
from platform import machine, system
from os import environ, execve, getenv, pathsep
from sys import argv, stderr


def is_in_pyinstaller_context() -> bool:
    "Determine if process is running from a pyinstaller executable"
    return bool(getenv("_PYI_ARCHIVE_FILE"))


def __pyi_ssl_certs_workaround() -> None:
    # Only run in Pyinstaller context
    if not is_in_pyinstaller_context():
        return

    if getenv('SSL_CERT_DIR') or getenv('SSL_CERT_FILE'):
        return

    ssl_files = (
        '/etc/ssl/certs/ca-certificates.crt',
        '/etc/pki/tls/certs/ca-bundle.crt',
        '/etc/ssl/ca-bundle.pem',
        '/etc/pki/tls/cacert.pem',
        '/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem',
        '/etc/ssl/cert.pem',
    )
    ssl_dirs = (
        '/etc/ssl/certs',
        '/etc/tls/pki/certs',
    )

    for file in ssl_files:
        if Path(file).exists():
            environ.update({'SSL_CERT_FILE': file})
            execve(argv[0], argv, environ)

    for dir in ssl_dirs:
        if Path(dir).exists():
            environ.update({'SSL_CERT_DIR': dir})
            execve(argv[0], argv, environ)

    print(
        '[~] Lookup SSL Cert failed: In case of SSL errors during HTTPS transaction '
        'set SSL_CERT_DIR or SSL_CERT_FILE env variable.',
        file=stderr
    )


def __find_7z_path() -> None:
    # Adding default 7-Zip path or user defined to PATH
    if getenv('LAUNCHER_WIN32_7Z_PATH'):
        environ['PATH'] += pathsep + getenv('LAUNCHER_WIN32_7Z_PATH')
        return

    default_install_path = (
        'C:\\Program Files\\7-Zip',
        'C:\\Program Files (x86)\\7-Zip',
    )

    for dir in default_install_path:
        if Path(dir).exists():
            environ['PATH'] += pathsep + dir
            break
    else:
        print(
            '[~] 7z default path not found. '
            'Set LAUNCHER_WIN32_7Z_PATH env variable to allow archive manipulation',
            file=stderr
        )


def __find_unrardll() -> None:
    # Optional on Windows: archives are extracted with 7-Zip there; UnRAR.dll is
    # only picked up when present. Already set by user, do nothing
    if getenv('UNRAR_LIB_PATH'):
        return

    install_path = {
        'AMD64': 'C:\\Program Files (x86)\\UnrarDLL\\x64\\UnRAR64.dll',
    }

    lib_path = install_path.get(machine())
    if not lib_path:
        return

    if not Path(lib_path).exists():
        return

    environ['UNRAR_LIB_PATH'] = lib_path


def __linux_bootstrap() -> None:
    __pyi_ssl_certs_workaround()


def __windows_bootstrap() -> None:
    __find_7z_path()
    __find_unrardll()


def __noop() -> None:
    pass


def bootstrap() -> None:
    """Executed on module import

    This will run some fixes / workaround based on OS running
    """
    {
        'Linux': __linux_bootstrap,
        'Windows': __windows_bootstrap,
    }.get(system(), __noop)()


bootstrap()
