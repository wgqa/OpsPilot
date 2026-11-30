"""Keep this offline audit's Python processes on local networks."""
import ipaddress
import os
import socket


def check(host):
    if isinstance(host, bytes):
        host = host.decode("ascii")
    if host in (None, "", "localhost"):
        return
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    if not local:
        with open(os.environ["OPSPILOT_AUDIT_DENIED_LOG"], "a", encoding="utf-8") as log:
            log.write("non-loopback request blocked\n")
        raise OSError("Audit network fence denied a non-loopback address")


def wrap(function):
    def guarded(sock, address):
        if isinstance(address, tuple):
            check(address[0])
        return function(sock, address)
    return guarded


socket.socket.connect = wrap(socket.socket.connect)
socket.socket.connect_ex = wrap(socket.socket.connect_ex)
getaddrinfo = socket.getaddrinfo


def checked_getaddrinfo(host, *args, **kwargs):
    check(host)
    return getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = checked_getaddrinfo
AUDIT_FENCE_ACTIVE = True
