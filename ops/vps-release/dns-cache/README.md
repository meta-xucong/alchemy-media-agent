# Alchemy gateway DNS on the VPS

This is opt-in for the host-networked gateway. The guarded activation loads
`compose.yml` only for a running `alchemy-dns-cache.service` with an identical
configuration. It does not change the host resolver, the V2 systemd services,
the desktop, or the candidate build. It caches DNS records only. The account
client still verifies TLS and checks every request.

Use only where 8.8.8.8 and 1.1.1.1 are the approved upstreams and no internal
split DNS is required. Both see each cold query. The first valid reply wins.
Positive records expire by their TTL or 300 seconds, whichever is shorter.
Negative records are not retained. libc can use the two original upstreams
directly if the local cache stops. The one-second limit applies per server,
not to an entire HTTP operation.

## Offline verification

On Linux with dnsmasq-base, util-linux, iproute2 and Python 3, run from this
directory in a new private network and mount namespace.

```sh
sudo unshare -mn --propagation private -- python3 check-isolated.py
```

This runs the exact configuration against two synthetic loopback upstreams.
The process refuses to run in the host namespaces. It does not need Docker,
real credentials, external DNS, or an Alchemy server.

## Provisioning for an approved release

Check host networking, the current upstreams, and availability of UDP and TCP
on 127.0.0.55 port 53. If occupied or if public DNS is inappropriate, leave
the unit disabled. Install the distribution's dnsmasq-base binary only, not
the system-wide dnsmasq service. Provision as root from this directory.

```sh
dnsmasq --test --conf-file="$PWD/dnsmasq.conf"
install -D -m 0644 dnsmasq.conf /etc/alchemy/dns-cache.conf
install -m 0644 alchemy-dns-cache.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now alchemy-dns-cache.service
systemctl is-active alchemy-dns-cache.service
ss -luntp 'sport = :53'
```

Verify the actual account hostname via both UDP and TCP on the loopback
listener before cutover. If changing an existing configuration restart only
this dedicated resolver after installing its files. Use the normal guarded
activation with the task drain checks. Verify the gateway container's
`/etc/resolv.conf`, repeat a cold and a warm account hostname lookup, and
compare gateway connect timing. Never restart the application to prewarm DNS.

For rollback disable and stop just this unit. Already-running containers
retain direct fallback until the next guarded recreation, which omits the
overlay. A rollback release without this directory uses its original DNS.
