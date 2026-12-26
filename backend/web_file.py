# Downloads a file from a link someone typed in, without letting it reach private networks
import http.client
import socket
import ssl
import time
from ipaddress import IPv4Address
from threading import BoundedSemaphore, Timer
from urllib.parse import urljoin, urlsplit

from routes import USER_AGENT

BIGGEST = 2_000_000  # Bytes
LONGEST = 20  # Seconds
MOST_REDIRECTS = 5
PORTS = (443, 8443)

slots = BoundedSemaphore(4)


class LinkError(Exception):
    pass


def is_public(address: str) -> bool:
    ip = IPv4Address(address)
    return ip.is_global and not ip.is_multicast


class PublicConnection(http.client.HTTPSConnection):
    open_socket = None

    # Connects to the address that was checked, so it can't change in between
    def connect(self):
        found = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)
        addresses = [address[0] for *_, address in found]
        if not addresses or not all(is_public(address) for address in addresses):
            raise LinkError("That link isn't on the public internet")
        plain = socket.create_connection((addresses[0], self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(plain, server_hostname=self.host)
            self.open_socket = self.sock
        except BaseException:
            plain.close()
            raise

    # Ends any read that's still waiting. self.sock can be None before then
    def give_up(self):
        if self.open_socket is not None:
            try:
                socket.socket.shutdown(self.open_socket, socket.SHUT_RDWR)
            except OSError:
                pass


# Calendar links often start with webcal://
def clean_link(link: str) -> str:
    link = "".join(link.split())
    kind, separator, rest = link.partition("://")
    if not separator:
        kind, rest = "https", link
    if kind.lower() not in ("https", "http", "webcal", "webcals"):
        raise LinkError("The link should start with https://")
    link = f"https://{rest}"
    try:
        parts = urlsplit(link)
        host, port = parts.hostname, parts.port or 443
        link.encode("ascii")
    except ValueError:
        raise LinkError("That link doesn't look right")
    if not host or "." not in host or parts.username is not None or port not in PORTS:
        raise LinkError("That link doesn't look right")
    return link.partition("#")[0]


# Returns where it moved to, or what's in it
def ask_once(link: str, stop_at: float) -> tuple[str | None, bytes]:
    parts = urlsplit(link)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    connection = PublicConnection(
        parts.hostname, parts.port or 443, timeout=8, context=ssl.create_default_context()
    )
    timer = Timer(max(0, stop_at - time.monotonic()), connection.give_up)
    timer.daemon = True
    timer.start()
    try:
        connection.request(
            "GET", path, headers={"User-Agent": USER_AGENT, "Accept": "text/calendar, */*;q=0.5"}
        )
        response = connection.getresponse()
        if response.status in (301, 302, 303, 307, 308):
            return response.getheader("Location", ""), b""
        if response.status in (401, 403, 404, 410):
            raise LinkError("That link doesn't work any more, or it needs a login")
        if response.status != 200:
            raise LinkError("That link isn't working at the moment")
        body = b""
        while part := response.read1(65536):
            body += part
            if len(body) > BIGGEST:
                raise LinkError("That calendar is too big")
            if time.monotonic() >= stop_at:
                break
        if time.monotonic() >= stop_at:
            raise LinkError("That link took too long to answer")
        return None, body
    finally:
        timer.cancel()
        connection.close()


def download(link: str) -> str:
    stop_at = time.monotonic() + LONGEST
    if not slots.acquire(timeout=5):
        raise LinkError("Lots of people are doing this at the moment. Try again in a minute")
    try:
        for _ in range(MOST_REDIRECTS + 1):
            link = clean_link(link)
            if time.monotonic() >= stop_at:
                raise LinkError("That link took too long to answer")
            moved_to, body = ask_once(link, stop_at)
            if moved_to is None:
                return body.decode("utf-8-sig", errors="replace")
            link = urljoin(link, moved_to)
        raise LinkError("That link keeps sending us somewhere else")
    except (OSError, http.client.HTTPException, ValueError):
        raise LinkError("We couldn't open that link")
    finally:
        slots.release()
