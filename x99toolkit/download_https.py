"""Verified HTTPS requests with diagnostics for each redirect hop."""
from __future__ import annotations

from http.client import HTTPSConnection
import ssl
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from .sessionlog import log


def _tls_context():
    if sys.platform == 'win32':
        import truststore

        context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        backend = 'Windows certificate chain engine'
    else:
        context = ssl.create_default_context()
        backend = ssl.OPENSSL_VERSION
    context.set_alpn_protocols(['http/1.1'])
    return context, backend


def _https_host(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None:
        raise URLError('Tool downloads require an HTTPS URL without embedded credentials.')
    return parsed.hostname


class _LoggedConnection(HTTPSConnection):
    def connect(self):
        super().connect()
        certificate = self.sock.getpeercert() or {}
        issuer = ', '.join(
            f'{name}={value}'
            for group in certificate.get('issuer', ())
            for name, value in group
        )
        if issuer:
            log('TOOL HTTPS', f'{self.sock.server_hostname}: verified certificate issuer: {issuer}')


class _LoggedHTTPSHandler(HTTPSHandler):
    def __init__(self, context, backend: str):
        super().__init__(context=context)
        self.context = context
        self.backend = backend

    def https_open(self, request: Request):
        host = _https_host(request.full_url)
        log('TOOL HTTPS', f'Connecting to {host} ({self.backend})')

        try:
            return self.do_open(_LoggedConnection, request, context=self.context)
        except (URLError, ssl.SSLError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            if isinstance(reason, ssl.SSLCertVerificationError):
                detail = getattr(reason, 'verify_message', None) or str(reason)
                code = getattr(reason, 'verify_code', None)
                if code is not None:
                    detail += f' (verification code {code})'
                raise URLError(
                    f'TLS certificate verification failed for {host} '
                    f'({self.backend}): {detail}'
                ) from exc
            raise URLError(f'HTTPS request to {host} failed: {reason}') from exc


class _HTTPSRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        source = _https_host(req.full_url)
        target = _https_host(newurl)
        log('TOOL HTTPS', f'HTTP {code}: {source} redirected to {target}')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen(request: Request, *, timeout: float):
    _https_host(request.full_url)
    context, backend = _tls_context()
    opener = build_opener(_LoggedHTTPSHandler(context, backend), _HTTPSRedirectHandler())
    try:
        return opener.open(request, timeout=timeout)
    except HTTPError as exc:
        # Keep signed redirect URLs out of the error shown to the user.
        host = _https_host(exc.url)
        exc.close()
        raise URLError(f'HTTP {exc.code} from {host}: {exc.reason}') from exc
