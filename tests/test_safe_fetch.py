import ipaddress
import socket

import httpx
import pytest

import safe_fetch as sf

BLOCKED_IPS = ["127.0.0.1", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
               "0.0.0.0", "224.0.0.1", "::1", "::", "fe80::1", "fc00::1", "::ffff:127.0.0.1",
               "::ffff:10.0.0.1", "ff02::1"]
PUBLIC_IPS = ["93.184.216.34", "8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"]

FAKE_DNS = {"public.test": ["93.184.216.34"], "internal.test": ["10.0.0.5"],
            "mixed.test": ["93.184.216.34", "127.0.0.1"], "big.test": ["93.184.216.35"],
            "pdf.test": ["93.184.216.36"]}


@pytest.fixture()
def network(monkeypatch):
    """Fake DNS plus a fake web server, so no real network is used."""
    real = socket.getaddrinfo

    def fake_getaddrinfo(host, port, *a, **k):
        if host in FAKE_DNS:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in FAKE_DNS[host]]
        return real(host, port, *a, **k)

    requests = []

    def handler(request):
        requests.append(request)
        host, path = request.headers["host"], request.url.path
        if host == "public.test":
            routes = {
                "/ok": httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"}),
                "/to-internal": httpx.Response(302, headers={"location": "http://internal.test/secret"}),
                "/to-metadata": httpx.Response(301, headers={"location": "http://169.254.169.254/latest/"}),
                "/to-file": httpx.Response(302, headers={"location": "file:///etc/passwd"}),
                "/relative": httpx.Response(302, headers={"location": "/ok"}),
                "/loop": httpx.Response(302, headers={"location": "/loop"}),
                "/missing": httpx.Response(404, text="nope", headers={"content-type": "text/html"}),
            }
            return routes.get(path, httpx.Response(500))
        if host == "big.test":
            return httpx.Response(200, content=b"a" * 5_000_000, headers={"content-type": "text/html"})
        if host == "pdf.test":
            return httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
        return httpx.Response(500)

    real_client = httpx.Client
    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(sf.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    return requests


@pytest.mark.parametrize("address", BLOCKED_IPS)
def test_non_public_addresses_are_refused(address):
    assert not sf._is_public(ipaddress.ip_address(address))


@pytest.mark.parametrize("address", PUBLIC_IPS)
def test_public_addresses_are_allowed(address):
    assert sf._is_public(ipaddress.ip_address(address))


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com/x", "gopher://example.com", "javascript:alert(1)", "http:///nohost",
    "http://user:pw@example.com/", "http://example.com:8080/", "http://example.com:22/",
])
def test_unsafe_url_shapes_are_refused(url):
    with pytest.raises(ValueError):
        sf._check_url(url)


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost/", "http://[::1]/", "http://169.254.169.254/latest/meta-data/",
    "http://0.0.0.0/", "http://2130706433/", "http://0x7f.1/", "http://127.1/",
])
def test_internal_targets_are_refused_with_the_real_resolver(url):
    with pytest.raises(sf.UnsafeURL):
        sf.fetch_text(url)


@pytest.mark.parametrize("host", ["internal.test", "mixed.test"])
def test_hostnames_resolving_to_non_public_addresses_are_refused(network, host):
    with pytest.raises(sf.UnsafeURL):
        sf.fetch_text(f"http://{host}/")


def test_public_page_is_fetched_over_a_pinned_address(network):
    assert sf.fetch_text("http://public.test/ok") == "<p>hello</p>"
    request = network[-1]
    assert request.url.host == "93.184.216.34"          # connected to the validated IP...
    assert request.headers["host"] == "public.test"      # ...but the Host header keeps the name


def test_https_keeps_the_real_hostname_for_tls(network):
    sf.fetch_text("https://public.test/ok")
    assert network[-1].extensions["sni_hostname"] == "public.test"


def test_relative_redirects_are_followed(network):
    assert sf.fetch_text("http://public.test/relative") == "<p>hello</p>"


@pytest.mark.parametrize("path", ["/to-internal", "/to-metadata", "/to-file"])
def test_redirects_to_unsafe_places_are_blocked(network, path):
    with pytest.raises(sf.UnsafeURL):
        sf.fetch_text("http://public.test" + path)


def test_redirect_loops_stop(network):
    with pytest.raises(sf.UnsafeURL, match="redirects"):
        sf.fetch_text("http://public.test/loop")


def test_http_errors_are_not_treated_as_page_text(network):
    with pytest.raises(ValueError, match="404"):
        sf.fetch_text("http://public.test/missing")


def test_responses_are_capped(network):
    assert len(sf.fetch_text("http://big.test/")) == sf.MAX_BYTES


def test_non_text_content_is_refused(network):
    with pytest.raises(sf.UnsafeURL):
        sf.fetch_text("http://pdf.test/")


def test_fetch_page_tool_reports_internal_addresses_plainly():
    import agent
    out = agent.fetch_page("http://169.254.169.254/latest/meta-data/")
    assert out.startswith("ERROR: could not fetch page") and "not allowed" in out
