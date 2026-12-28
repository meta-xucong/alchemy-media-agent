"""Opt-in connection selection. Only a verified, single TLS socket can carry HTTP."""
import errno
import http.client
from ipaddress import IPv4Address
import os
import selectors
import socket
import ssl
import time
from urllib.request import HTTPSHandler

_HOST = "alchemy.aiself.vip"
_preferred = ((), 0.)
_PENDING = {0, errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY,
            getattr(errno, "WSAEWOULDBLOCK", 10035)}


def routes():
    option = os.getenv("ALCHEMY_INGRESS_IPS", "").strip()
    if not option:
        return ()
    try:
        ips = tuple(str(IPv4Address(part.strip())) for part in option.split(","))
        if len(ips) == 2 and ips[0] != ips[1]:
            return ips
    except ValueError:
        pass
    raise ValueError("ALCHEMY_INGRESS_IPS requires two distinct IPv4 addresses")


def enabled(base_url):
    return base_url.lower() in ("https://" + _HOST, "https://" + _HOST + ":443") and bool(routes())


def _connect(context, ips, timeout):
    global _preferred
    if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
        raise ssl.SSLError("TLS verification required")
    now = time.monotonic()
    deadline = now + min(timeout, 10.)
    first = int(_preferred[0] == ips and now < _preferred[1])
    order = [ips[first], ips[1-first]]
    backup_at = now + min(.5, timeout / 2)
    with selectors.DefaultSelector() as sel:
        try:
            while (now := time.monotonic()) < deadline:
                if order and (not sel.get_map() or now >= backup_at):
                    ip = order.pop(0)
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
                        s = context.wrap_socket(raw, server_hostname=_HOST, do_handshake_on_connect=False)
                    try:
                        s.setblocking(False)
                        code = s.connect_ex((ip, 443))
                        if code not in _PENDING:
                            raise OSError(code, "TCP connection failed")
                        sel.register(s, selectors.EVENT_WRITE, ip)
                    except OSError:
                        s.close()
                        if not order and not sel.get_map():
                            raise
                        continue
                until = min(backup_at, deadline) if order else deadline
                for key, _ in sel.select(max(0., until - time.monotonic())):
                    s = key.fileobj
                    try:
                        code = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                        if code:
                            raise OSError(code, "TCP connection failed")
                        s.do_handshake()
                    except ssl.SSLWantReadError:
                        sel.modify(s, selectors.EVENT_READ, key.data)
                    except ssl.SSLWantWriteError:
                        sel.modify(s, selectors.EVENT_WRITE, key.data)
                    except ssl.SSLCertVerificationError:
                        raise
                    except OSError:
                        sel.unregister(s)
                        s.close()
                        if not order and not sel.get_map():
                            raise
                    else:
                        s.settimeout(timeout)
                        sel.unregister(s)
                        if key.data == ips[0]:
                            _preferred = ((), 0.)
                        elif not first:
                            _preferred = (ips, time.monotonic() + 30.)
                        return s
            raise TimeoutError("TLS connection deadline")
        finally:
            for key in list(sel.get_map().values()):
                key.fileobj.close()


class HTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        if self.host.lower() == _HOST and self.port == 443 and not self._tunnel_host:
            ips = routes()
            if ips:
                self.sock = _connect(self._context, ips, self.timeout)
                return
        super().connect()


class IngressHandler(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(HTTPSConnection, req, context=self._context)
