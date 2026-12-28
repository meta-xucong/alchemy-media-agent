# Alchemy service DNS on the VPS

## Scope and failure model

The December incident exposed two different failures. One V2 task completed
after its caller stopped polling. A later task lost account connectivity before
dispatch, then lost progress reads for an already accepted Bridge task. Neither
failure authorizes a new image or debit. The queue and wallet retain their
existing identities. This change covers outbound DNS on the Alchemy VPS. It
cannot repair a caller's TCP connection to an already resolved public IP.

The shared profile applies to the host-network gateway (V1, V3, Lab, API
access), the V2 API, queue worker and sync worker, and both host-network
RenderBridge containers. Each reads the same read-only resolver file. The host
resolver, other services, Windows clients and remote rendering PCs are untouched.

* The existing loopback cache races the provider resolver and the two existing
  upstreams. Use an independent provider resolver that resolves public names
  consistently. All three can see ordinary cache misses. Do not use split DNS
  with conflicting answers. Positive cache TTL is capped at 300 seconds.
  Expired answers may be served for a further 600 seconds during refresh.
  Negative caching remains disabled. If the daemon exits, libc can still use
  the provider resolver and one public fallback.
* Account and Bridge names have separate ordered lists of approved addresses.
  Before startup and about every 30 seconds, an unprivileged check opens TLS
  on port 443 with the original SNI and certificate verification. No HTTP,
  customer inputs or credentials are sent. Use a private or loopback address
  first only if it terminates the correct HTTPS service. A successful TLS probe
  checks reachability and identity, not the application's business health.
* The first verified address per name wins. If every address fails, remove the
  override for that name. New connections then use ordinary DNS. On recovery,
  return to the preferred address. An atomic update and SIGHUP only on changes
  prevent dnsmasq from merging a cached public answer with a new local answer.
  Verified names answer both A and AAAA locally. An IPv4-only destination
  returns no AAAA data immediately. Other names, including child domains,
  retain ordinary resolution unless explicitly verified themselves.
  SIGHUP clears the dedicated positive cache. Existing connections, task
  endpoints, workspace IDs, admission policy and billing keys stay unchanged.

## Stage a shared profile offline

Use Linux with Python 3.10+, systemd and dnsmasq supporting bounded
`use-stale-cache` (tested with 2.91). Put the site values outside Git.
The following example uses reserved demonstration addresses. Replace all
values using approved deployment records. Verify the resolver is reachable
independently of both public servers, including TCP and UDP on port 53.
Measure it from the intended VPS. Do not guess a resolver from its gateway IP.

```json
{
  "primary": "192.0.2.53",
  "account": {"host": "account.example.org", "addresses": ["192.0.2.10", "192.0.2.11"]},
  "render_bridge": {"host": "bridge.example.org", "addresses": ["192.0.2.20"]}
}
```

Use the exact HTTPS names of `VEYRA_SUB2API_BASE_URL` and
`ALCHEMY_RENDER_BRIDGE_URL`. Verify each address actually serves the expected
read-only service with the original Host and SNI. Never use a rendering worker,
arbitrary DNS answer or unverified HTTP listener as a route.

```sh
python3 -IB policy.py stage /secure/site.json /secure/new-preview --units /path/to/unit-snapshot
```

This emits a new private directory only. The source unit directory defaults
to `/etc/systemd/system`. Use trusted copies of the two base Bridge service
files. Only Docker run with host networking is accepted. Before installation
compare the generated ExecStart overrides with the effective units, including
existing drop-ins. The only change should be a read-only resolver mount.
Regenerate these overrides whenever either Docker command or image changes.
Handle the preview as private operational data.

## Activation and rollback during an approved maintenance window

1. Save the previous resolver policy, service units and drop-ins outside the
   release. Confirm no active work and use the normal admission and drain
   checks before any container replacement. Keep the current release and
   previous release available for rollback.
2. Install the reviewed files under the preview's `etc/` at the corresponding
   paths, preserving unrelated drop-ins. Files need root ownership and read
   access for their services. Keep the runtime service files LF-terminated.
   The V2 mounts are part of the guarded unit templates, so no additional V2
   drop-ins are allowed. No changes to host `/etc/resolv.conf` are needed.
3. Run `python3 -IB policy.py check`, `dnsmasq --test --conf-file=/etc/alchemy/resolver/site.conf`
   and systemd unit verification. Reload the systemd manager, enable the DNS
   service and timer, and restart the dedicated DNS service. Check both names
   against `127.0.0.55` and the verified file under `/run/alchemy-dns-routes`.
   Check the service journal for the timer's route check. The timer requests
   a service reload. Only a change to the address set signals dnsmasq.
4. Apply Bridge mounts by recreating the drained Bridge services under their
   existing units. The guarded Alchemy activation applies the gateway mount
   and V2 units. It verifies staged configuration before switching and runs
   `python3 -IB policy.py runtime` after workers start. Recheck the six process
   mounts, original task reads and direct downloads. No test job is required.
5. For an infrastructure rollback, drain first, restore the previous files
   and drop-ins, stop the new timer, restore the prior resolver and recreate
   only affected services. Confirm the old mounts and lookups. An application
   rollback alone keeps the site overlay for the gateway. Older V2 units
   without the binding revert to their previous behavior.

## Legacy gateway-only mode

Hosts without a site profile retain the legacy mode. The guarded activation loads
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

This runs the baseline and shared configurations against synthetic DNS and
TLS servers. Only the bounded stale window is shortened in the time-based test.
The test needs the OpenSSL CLI, dnsmasq, iproute2 and util-linux.
The process refuses to run in the host namespaces. It does not need Docker,
real credentials, external DNS, or an Alchemy server.

## Provisioning only the legacy gateway cache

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
