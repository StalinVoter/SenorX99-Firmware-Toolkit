import ssl
from urllib.error import URLError
from urllib.request import Request

import pytest

from x99toolkit import download_https


def test_reports_redirect_target_and_certificate_error_without_signed_query(monkeypatch):
    logs = []
    monkeypatch.setattr(download_https, 'log', lambda _, message: logs.append(message))
    origin = Request('https://github.com/download')
    target = 'https://release-assets.githubusercontent.com/download?sig=private'
    request = download_https._HTTPSRedirectHandler().redirect_request(origin, None, 302, 'Found', {}, target)
    handler = download_https._LoggedHTTPSHandler(ssl.create_default_context(), 'Test certificate engine')
    error = ssl.SSLCertVerificationError('certificate chain incomplete')
    error.verify_code = 20

    def fail(*args, **kwargs):
        raise URLError(error)

    monkeypatch.setattr(handler, 'do_open', fail)
    with pytest.raises(URLError, match=r'release-assets\.githubusercontent\.com.*verification code 20') as caught:
        handler.https_open(request)
    assert 'github.com redirected to release-assets.githubusercontent.com' in logs[0]
    assert 'private' not in str(caught.value) and all('private' not in entry for entry in logs)


def test_refuses_http_redirect():
    origin = Request('https://github.com/download')
    with pytest.raises(URLError, match='require an HTTPS URL'):
        download_https._HTTPSRedirectHandler().redirect_request(
            origin, None, 302, 'Found', {}, 'http://example.test/download'
        )


@pytest.mark.skipif(download_https.sys.platform != 'win32', reason='Windows native trust only')
def test_windows_tls_context_enforces_certificate_and_hostname():
    import truststore

    context, backend = download_https._tls_context()
    assert isinstance(context, truststore.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert backend == 'Windows certificate chain engine'
