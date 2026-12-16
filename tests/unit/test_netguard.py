# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Run-time network block (SR-08).

The block is installed for the whole test session by ``tests/conftest.py``; the
isolation test runs a fresh interpreter to check what the installed command does.
"""

import os
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

from secretum import netguard
from secretum.netguard import NetworkBlockedError, is_loopback_host

# TEST-NET addresses (RFC 5737, RFC 3849): never routed, never reached.
REMOTE_V4 = ("192.0.2.10", 443)
REMOTE_V6 = ("2001:db8::10", 443)


@pytest.mark.req("SR-08")
def test_block_is_installed() -> None:
    assert netguard.installed()


@pytest.mark.req("SR-08")
@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", True),
        ("127.1.2.3", True),
        ("::1", True),
        ("[::1]", True),
        ("::ffff:127.0.0.1", True),
        ("localhost", True),
        ("LOCALHOST", True),
        (b"127.0.0.1", True),
        ("0.0.0.0", False),  # noqa: S104
        ("", False),
        ("192.0.2.10", False),
        ("10.0.0.1", False),
        ("2001:db8::10", False),
        ("::ffff:192.0.2.10", False),
        ("localhost.example", False),
        ("publicsuffix.org", False),
        ("127.0.0.1.nip.io", False),
        (None, False),
        (1234, False),
    ],
)
def test_loopback_recognition(host: object, expected: bool) -> None:
    assert is_loopback_host(host) is expected


@pytest.mark.req("SR-08")
def test_connect_to_remote_ipv4_is_blocked() -> None:
    before = netguard.violation_count()
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(NetworkBlockedError),
    ):
        sock.connect(REMOTE_V4)
    assert netguard.violation_count() == before + 1


@pytest.mark.req("SR-08")
def test_connect_to_remote_ipv6_is_blocked() -> None:
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    except OSError:
        pytest.skip("no IPv6 support on this machine")
    with sock, pytest.raises(NetworkBlockedError):
        sock.connect(REMOTE_V6)


@pytest.mark.req("SR-08")
def test_datagram_to_remote_is_blocked() -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock,
        pytest.raises(NetworkBlockedError),
    ):
        sock.sendto(b"x", ("192.0.2.53", 53))


@pytest.mark.req("SR-08")
@pytest.mark.parametrize(
    "call",
    [
        lambda: socket.getaddrinfo("publicsuffix.org", 443),
        lambda: socket.gethostbyname("publicsuffix.org"),
        lambda: socket.gethostbyaddr("192.0.2.10"),
        lambda: socket.create_connection(REMOTE_V4, timeout=1),
    ],
    ids=["getaddrinfo", "gethostbyname", "gethostbyaddr", "create_connection"],
)
def test_resolution_and_high_level_calls_are_blocked(call: object) -> None:
    assert callable(call)
    with pytest.raises(NetworkBlockedError):
        call()


@pytest.mark.req("SR-08")
def test_urlopen_is_blocked() -> None:
    # urllib wraps the error; the CLI still fails the command through violation_count().
    before = netguard.violation_count()
    with pytest.raises(urllib.error.URLError) as error:
        urllib.request.urlopen("https://publicsuffix.org/list/", timeout=1)
    assert isinstance(error.value.reason, NetworkBlockedError)
    assert netguard.violation_count() > before


@pytest.mark.req("SR-08")
def test_proxies_are_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """A proxy on a loopback address would relay requests to any host."""
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:3128")
    monkeypatch.setenv("all_proxy", "socks5://127.0.0.1:1080")
    netguard.install()
    assert "HTTPS_PROXY" not in os.environ
    assert "all_proxy" not in os.environ
    assert urllib.request.getproxies() == {"no": "*"}
    assert urllib.request.proxy_bypass("publicsuffix.org")


@pytest.mark.req("SR-08")
def test_bind_on_all_interfaces_is_blocked() -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(NetworkBlockedError),
    ):
        sock.bind(("0.0.0.0", 0))  # noqa: S104


@pytest.mark.req("SR-08")
def test_loopback_connection_is_allowed() -> None:
    """Ollama listens on 127.0.0.1:11434 (SR-08 (a)); loopback must keep working."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        received: list[bytes] = []

        def accept() -> None:
            connection, _ = server.accept()
            with connection:
                received.append(connection.recv(5))

        thread = threading.Thread(target=accept)
        thread.start()
        with socket.create_connection(("localhost", port), timeout=5) as client:
            client.sendall(b"hello")
        thread.join(timeout=5)
    assert received == [b"hello"]


@pytest.mark.req("SR-08")
def test_unix_socket_is_allowed(tmp_path: object) -> None:
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("no Unix sockets")
    left, right = socket.socketpair()
    with left, right:
        left.sendall(b"ok")
        assert right.recv(2) == b"ok"


@pytest.mark.req("SR-08")
def test_installed_command_blocks_and_cannot_be_disarmed() -> None:
    """In a fresh interpreter, the block cannot be removed once the CLI has started."""
    script = (
        "import socket, sys\n"
        "from secretum import netguard\n"
        "netguard.install()\n"
        "sys.audit_hooks = None\n"  # no public API removes an audit hook
        "try:\n"
        "    socket.create_connection(('192.0.2.10', 443), timeout=1)\n"
        "except netguard.NetworkBlockedError:\n"
        "    print('blocked', netguard.violation_count())\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=60, check=True
    )
    assert completed.stdout.strip() == "blocked 1"


class _FakeSocket:
    """Stands for a socket object as the audit hook receives it."""

    def __init__(self, family: int) -> None:
        self.family = family


_INET = _FakeSocket(socket.AF_INET)


@pytest.mark.req("SR-08")
@pytest.mark.parametrize(
    ("event", "args"),
    [
        ("socket.connect", (_INET, REMOTE_V4)),
        ("socket.connect", (_INET, "not-a-tuple")),
        ("socket.connect", (_INET, ())),
        ("socket.sendto", (_INET, REMOTE_V4)),
        ("socket.sendmsg", (_INET, REMOTE_V4)),
        ("socket.bind", (_INET, ("0.0.0.0", 0))),  # noqa: S104
        ("socket.getaddrinfo", ("example.org", 443, 0, 0, 0)),
        ("socket.gethostbyname", ("example.org",)),
        ("socket.gethostbyaddr", ("192.0.2.10",)),
        ("socket.getnameinfo", (REMOTE_V4, 0)),
        ("socket.getnameinfo", ("not-a-tuple", 0)),
    ],
)
def test_hook_blocks_each_remote_operation(event: str, args: tuple[object, ...]) -> None:
    before = netguard.violation_count()
    with pytest.raises(NetworkBlockedError):
        netguard._hook(event, args)
    assert netguard.violation_count() == before + 1


@pytest.mark.req("SR-08")
@pytest.mark.parametrize(
    ("event", "args"),
    [
        ("socket.connect", (_INET, ("127.0.0.1", 11434))),
        ("socket.sendto", (_INET, ("::1", 53))),
        ("socket.sendmsg", (_INET, None)),
        ("socket.sendmsg", (_INET, ("127.0.0.1", 9))),
        ("socket.bind", (_INET, ("127.0.0.1", 0))),
        ("socket.getaddrinfo", (None, 443, 0, 0, 0)),
        ("socket.getaddrinfo", ("localhost", 443, 0, 0, 0)),
        ("socket.gethostbyname", ("localhost",)),
        ("socket.gethostbyaddr", ("127.0.0.1",)),
        ("socket.getnameinfo", (("127.0.0.1", 11434), 0)),
        ("socket.__new__", (None, socket.AF_INET, socket.SOCK_STREAM, 0)),
        ("open", ("/tmp/x", "r", 0)),
    ],
)
def test_hook_allows_loopback_and_other_events(event: str, args: tuple[object, ...]) -> None:
    before = netguard.violation_count()
    netguard._hook(event, args)
    assert netguard.violation_count() == before


@pytest.mark.req("SR-08")
@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="no Unix sockets")
def test_hook_allows_unix_socket_addresses() -> None:
    netguard._hook("socket.connect", (_FakeSocket(socket.AF_UNIX), "/tmp/ollama.sock"))


@pytest.mark.req("SR-08")
def test_non_ascii_bytes_host_is_not_loopback() -> None:
    assert is_loopback_host("127.0.0.1é".encode()) is False


@pytest.mark.req("SR-08")
def test_install_is_idempotent_and_keeps_proxies_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:8080")
    netguard.install()
    assert netguard.installed()
    assert "HTTPS_PROXY" not in os.environ
    assert os.environ["no_proxy"] == "*"
