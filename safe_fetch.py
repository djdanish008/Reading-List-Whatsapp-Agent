"""Fetch a web page for a user without letting them reach internal systems (SSRF protection).

A user can send the bot any URL, so the server must not become a way to probe localhost, the
host's private network or cloud metadata endpoints. Every hop of a request is checked:

  - only http/https, on ports 80/443, with no credentials in the URL
  - the hostname is resolved first and EVERY address must be globally routable
  - the connection goes to the address we validated (not a second DNS lookup), which defeats
    DNS rebinding; TLS still verifies the certificate against the real hostname
  - redirects are followed manually and each target is validated again
  - response size, total time and content type are capped
"""

import ipaddress
import socket
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

MAX_BYTES = 2_000_000
MAX_REDIRECTS = 5
DEADLINE_SECONDS = 20
ALLOWED_PORTS = {80, 443}
TEXT_TYPES = ("text/", "application/xhtml")
REDIRECT_CODES = {301, 302, 303, 307, 308}


class UnsafeURL(ValueError):
    """The URL points somewhere we refuse to fetch."""


def _is_public(ip):
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _check_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeURL("only http and https links are supported")
    if parts.username or parts.password:
        raise UnsafeURL("links with a username or password are not supported")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise UnsafeURL("that port is not allowed")
    return parts, port


def _public_addresses(host, port):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError(f"could not find {host}")
    addresses = []
    for info in infos:
        text = info[4][0].split("%")[0]
        if not _is_public(ipaddress.ip_address(text)):
            raise UnsafeURL("that address is not allowed")
        if text not in addresses:
            addresses.append(text)
    if not addresses:
        raise ValueError(f"could not find {host}")
    return addresses


def _get_once(client, url, deadline, user_agent):
    parts, port = _check_url(url)
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    default_port = 443 if parts.scheme == "https" else 80
    host_header = host if port == default_port else f"{host}:{port}"
    extensions = {"sni_hostname": parts.hostname} if parts.scheme == "https" else {}
    last_error = None
    for address in _public_addresses(parts.hostname, port):
        netloc = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
        pinned = urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
        try:
            with client.stream("GET", pinned, extensions=extensions,
                               headers={"Host": host_header, "User-Agent": user_agent}) as r:
                if r.status_code in REDIRECT_CODES and r.headers.get("location"):
                    return "redirect", urljoin(url, r.headers["location"])
                if r.status_code >= 400:
                    raise ValueError(f"the site answered with an error (HTTP {r.status_code})")
                if not r.headers.get("content-type", "text/html").lower().startswith(TEXT_TYPES):
                    raise UnsafeURL("that link is not a web page")
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) >= MAX_BYTES or time.monotonic() > deadline:
                        break
                return "body", bytes(body[:MAX_BYTES]).decode(r.encoding or "utf-8", errors="replace")
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            last_error = e
    raise last_error


def fetch_text(url, user_agent="Mozilla/5.0"):
    """Return the (size-capped) text of a public web page, or raise."""
    deadline = time.monotonic() + DEADLINE_SECONDS
    with httpx.Client(timeout=10) as client:
        for _ in range(MAX_REDIRECTS + 1):
            kind, value = _get_once(client, url, deadline, user_agent)
            if kind == "body":
                return value
            url = value
    raise UnsafeURL("too many redirects")
