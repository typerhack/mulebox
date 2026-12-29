# A relay on a VPS

Remote access goes through a relay on a VPS you already have, on port 443. This page sets the relay up, in
order. An agent can follow it from nothing, and a person can check what it did. The examples use the relay's
name `m.example.com`, the VPS's ssh name `vps-1`, its address `203.0.113.7` and the user `alice`.

The relay is the first of three parts. The node connects out to it, and a paired dev machine goes through it
when the node does not answer at home. Installing it changes nothing for mulebox at home. The other two
parts come after it: [away.md](away.md#set-it-up-once) has the short path, and [install.md, Remote access, in
order](install.md#remote-access-in-order) every step.

A relay you have already is brought up to date with [Upgrading the relay](#upgrading-the-relay-the-user).

## What runs where

| Where | What | Its part |
| --- | --- | --- |
| The VPS | `mulebox-relay`, a service under a system user of its own, or its image in Docker (In Docker, below), on `127.0.0.1:8478` only | joins a dev machine's connection to its home's coordinator, moves the bytes |
| The VPS | one site for the relay's name in the web server already there, nginx or Caddy | HTTPS on 443; the relay's one address passed to it, all else a 404 |
| The coordinator's node | `mulebox-gateway` (paired devices, keys, 2FA) | connects out to the relay while remote access is on |
| The dev machine | `mulebox-link` | connects to the relay away from home |

What protects remote access is mulebox's own mutual TLS inside, end to end between the dev machine
and the gateway, with keys pinned at pairing (install.md, Pairing a dev machine). The relay, the
web server, the VPS's owner and a CDN in front see only ciphertext: they can cut or delay traffic
and see who connects when and how much, but read, change or make up nothing. The name and its
HTTPS certificate are a convenience for getting through networks; they protect nothing beyond the
hop to the VPS.

The relay keeps on disk only each home's token hash (`/var/lib/mulebox-relay/homes.json`, mode
0600). Install puts a decoy beside it, which the relay never reads ([A decoy](#a-decoy)). Device token hashes, which the coordinator lists, and live connections are in memory only.
Its log (`journalctl -u mulebox-relay`) has which home and device connected, from which address,
how many bytes and for how long, never a byte of what passed. It is **off** until somebody switches it on:
install does not start it.

## Which setup do you have

| You have | What to do |
| --- | --- |
| A VPS with nginx or Caddy | the steps below: mulebox writes the relay's site for it |
| A VPS with another web server on 443 (Traefik, HAProxy, a hosting panel) | the same steps with `--web-server other`: mulebox installs the relay and prints what your server must pass on ([below](#another-web-server)) |
| A VPS with nothing on 443 | install Caddy or nginx first; mulebox installs no web server |
| A VPN to your home (WireGuard, Tailscale) | no relay is needed: when the node's ssh answers over the VPN, every command and the dashboard work as at home |
| A domain of your own, and no VPS | not covered: the relay needs a machine on the internet |
| Your own web server at home, wanting the dashboard on your domain | don't: the dashboard steers your node, and a password alone would stand between it and the internet. Use the relay or a VPN |

The dashboard is never on the VPS either. Away from home `mulebox dashboard open` serves it on your own dev
machine, with the node's facts brought through the relay ([away.md](away.md)).

## Who does what

| Step | Who | Root |
| --- | --- | --- |
| `mulebox relay plan`, `plan --print`, `plan --uninstall` | an agent, alone | no |
| `mulebox relay check`, `check --vps`, `status` | an agent, alone | no |
| `mulebox relay home list` | read-only, but the homes file is root's: the owner, or an agent with the owner's yes | yes |
| `mulebox away off` (from the dev machine) | an agent, alone: it only lowers exposure | no |
| `mulebox away on`, `away status` (from the dev machine, at home) | on: the owner, or an agent with the owner's yes and code; status: an agent, alone | no |
| `mulebox dashboard open --relay` (from the dev machine, at home or away) | the owner: its page starts and stops the relay | no |
| `mulebox relay off` | it only lowers exposure, but needs sudo: an agent uses `mulebox away off` instead | yes |
| `install`, `uninstall`, `on`, `home add|remove`, `cloudflare-ips` | the owner, or an agent with the owner's yes | yes |
| DNS records and Cloudflare's settings | the owner only | - |

An agent never changes DNS or a CDN's settings, and never runs sudo without the user's yes: it
shows the plan and the exact command, and the user runs it or says yes.

## 1. Ask the user, in one message

1. The VPS's ssh name from the dev machine (`vps-1`), with login by key and no prompt. Linux with
   systemd, and a web server already on its ports 80 and 443 (mulebox installs none): nginx or
   Caddy, or another one, which they then set up themselves ([Another web server](#another-web-server)).
2. The relay's name: a subdomain that serves nothing else (`m.example.com`), or none, for a name
   made from the VPS's address under sslip.io (`203-0-113-7.sslip.io`).
3. Whether the name is behind Cloudflare (proxied, the orange cloud), and if so whether they made
   a Cloudflare origin certificate for it (below), which is the simplest there.

## 2. mulebox on the VPS (the user, once)

```
ssh vps-1
uv tool install mulebox            # or: pipx install mulebox
mulebox --version
```

## 3. The plan (the agent, alone)

```
ssh vps-1 mulebox relay plan --name m.example.com --cdn cloudflare \
  --cert /home/alice/m.example.com.pem --key /home/alice/m.example.com.key
```

`plan` only reads, needs no root, and changes nothing. It says what it found: the system, nginx
and Caddy (installed, running) and which one it would use, what listens on 80, 443 and the
relay's port, another site already serving the name, where the name points in DNS (this VPS,
Cloudflare, elsewhere, nowhere), the certificate, an earlier install. Then every change install
would make, in order, with the full text of every file, and what stops it:

- `relay.web_server`: both nginx and Caddy run, or neither (name one with `--web-server`, or `other`).
- `relay.name_taken`: another site already serves the name.
- `relay.conflict`: a file mulebox did not write is where it would write.
- `relay.dns`: no certificate can be fetched, as the name has no record or points elsewhere.
- `relay.certificate`: a given certificate does not cover the name or has expired, or certbot
  is missing.

Each comes with its fix. `--json` gives the same for an agent to read (`found`, `steps`,
`refusals`, `warnings`, `digest`). The plan ends with its digest and the install command that does
exactly that. `--print` prints only the web server's site, for an owner who keeps the web server's
configuration by hand; `--uninstall` shows what uninstall would take away.

Options, the same for `plan` and `install`: `--name` or `--ip` (for sslip.io, found by itself when
left out), `--web-server nginx|caddy|other` (default: the one running), `--cdn none|cloudflare`,
`--cert` and `--key` (PEM files), `--email` (Let's Encrypt's contact, with certbot), `--port` (the
relay's loopback port, 8478), `--binary` (a relay program you built), `--cloudflare-ips` (the
ranges from a file).

## 4. Install (the user's yes)

The agent shows the user the plan and its digest, and the user runs, on the VPS:

```
sudo "$(command -v mulebox)" relay install --expect <digest> --name m.example.com \
  --cdn cloudflare --cert /home/alice/m.example.com.pem --key /home/alice/m.example.com.key
```

install makes the same plan again and carries it out step by step. With `--expect` it refuses
(`relay.plan_changed`) when the VPS changed since the plan was shown. Some steps only root can tell are needed (the sudo
rule, a certificate and its key, Docker's image): the plan shows them, and they do not
change the digest by being needed or not. The sudo rule's text and a given certificate's file name are always in the digest. A
certificate from Let's Encrypt counts as the plan saw it: there, or to be fetched. Where the plan could not see it, it says so ("only if root
finds no certificate there yet"), its digest has certbot's command and the site for port 80, and install takes it either way. It refuses before any change
on any refusal of the plan, and when the web server's own check (`nginx -t`, or `caddy validate`)
already fails. If a step fails, every change made is put back in reverse order, the web server's
configuration is checked again and, if it had been reloaded, reloaded, so it is left as it was;
the error says so. A second install with the same options finds nothing to change; one from a newer mulebox
updates the relay in place and restarts it if it is on (off stays off). Every file it
writes starts with a line saying mulebox wrote it and that `mulebox relay uninstall` removes it,
and a later install or uninstall touches a file only while that line is there.

What it writes, and nothing else:

| Path | What |
| --- | --- |
| `/usr/local/bin/mulebox-relay` | the relay's program, of the same mulebox version, from the GitHub release with its SHA-256 checked (or `--binary`) |
| `/usr/local/bin/mulebox` | a link to your own mulebox, so that `sudo mulebox` works (left alone if something else is there) |
| `/etc/systemd/system/mulebox-relay.service` | its service: its own user, no new privileges, the system read-only but its state folder; not enabled |
| `/etc/mulebox-relay/relay.json` | its settings (below) |
| nginx: `/etc/nginx/sites-available/zz-mulebox-relay.conf` and its link in `sites-enabled` (or `conf.d/zz-mulebox-relay.conf`) | the relay's site |
| Caddy: `/etc/caddy/mulebox-relay.caddy`, and one line `import /etc/caddy/mulebox-relay.caddy` at the end of `/etc/caddy/Caddyfile` | the relay's site; the line is added once |
| `/etc/mulebox-relay/cloudflare-ips.conf` | Cloudflare's ranges (nginx with `--cdn cloudflare`; Caddy has them in its site) |
| `/etc/mulebox-relay/tls/` | the certificate given with `--cert` and `--key` (the key root's, mode 600; Caddy's group can read it with Caddy) |
| `/var/lib/mulebox-relay/` | the homes (mode 700, the relay's user) |
| `/var/lib/mulebox-relay-acme/` | certbot's webroot (nginx with Let's Encrypt only) |
| `/etc/sudoers.d/mulebox-relay` | the rule that lets the owner switch the relay with no password (section 7) |
| `/etc/mulebox-relay/installed.json` | what install wrote, for uninstall and check |

It also makes the system user `mulebox-relay`. Both sites come from one description, so they
answer the same: everything on the relay's name is a 404 (nginx's usual page, or Caddy's empty
one), the same as any missing page on the VPS: any path, the relay's address without a valid
token, and the relay's address while the relay is off (the web server's 502 is turned into that
404). Only a valid connection gets an answer of its own: a valid token past its limits gets 429,
and a device whose home did not answer 503. Requests carry no body (1 KB at most), the relay is
dialled for 5 s at most, and nginx keeps a quiet connection 120 s (Caddy has no idle limit of its
own; the relay closes one idle for 60 s).

**Certificates.** With nginx and no `--cert`, Let's Encrypt's through certbot (`sudo apt install
certbot`): install serves the challenge on port 80, fetches it, and certbot renews it and reloads
nginx. With Caddy and no `--cert`, Caddy gets and renews its own. With `--cert` and `--key`,
those files (copied into `/etc/mulebox-relay/tls/`), such as a Cloudflare origin certificate.

nginx serves the relay's name on 80 and 443 on all addresses: if your other sites listen on a
specific address (`listen 203.0.113.7:443`), nginx picks among those for that address; give the
relay's site the same form by hand (`plan --print`).

## 5. DNS and Cloudflare (the user)

**A name of your own.** An `A` record for `m.example.com` to the VPS's address (and `AAAA` for its
IPv6 address, if it has one), before install when the certificate is fetched (Let's Encrypt or
Caddy's own): plan says where it points now.

**No domain.** Leave out `--name`: the name is made from the VPS's public IPv4 address under
sslip.io, whose DNS answers with that address, and which Let's Encrypt certifies. `--ip
203.0.113.7` gives the address where the provider puts the VPS behind NAT. It depends on sslip.io's
DNS, and cannot be behind a CDN.

**Behind Cloudflare** (`--cdn cloudflare`), the user sets, for the name's zone:

- DNS: the `A` record proxied (orange cloud).
- SSL/TLS, Overview: encryption mode **Full (strict)**. Flexible would send the relay's requests
  to port 80, where they meet a 404 (`mulebox relay check --vps` finds it).
- Network: WebSockets on (the default on every plan).
- The certificate, one of:
  - **A Cloudflare origin certificate** (SSL/TLS, Origin Server, Create certificate, for
    `m.example.com`, PEM): trusted by Cloudflare only, so only with the proxy on, and good for
    years. Save both parts on the VPS and give them as `--cert` and `--key`. The simplest here, with
    nginx or Caddy.
  - **Let's Encrypt, or Caddy's own.** The first one is fetched over port 80, which Cloudflare's
    proxy (and its Always Use HTTPS) gets in the way of: set the record to DNS only (grey cloud)
    until install is done, then proxied again. With nginx, renewals then work through the proxy,
    as the challenge is served on 443 too.

Cloudflare closes a connection idle for about 100 seconds; mulebox's heartbeats every 20 seconds
keep it open. A request body is capped at 100 MB on the free plan; mulebox sends 4 MB chunks.

The client's address reaches the VPS in the `CF-Connecting-IP` header. The web server trusts it
only on connections from Cloudflare's published ranges (https://www.cloudflare.com/ips/), fetched
by install: nginx through `set_real_ip_from` in `/etc/mulebox-relay/cloudflare-ips.conf`, Caddy
through `remote_ip` matchers in its site. From anywhere else the direct peer's address counts.
Cloudflare changes them rarely; fetch them again now and then, for example monthly from root's
crontab: `sudo mulebox relay cloudflare-ips`, which makes the install again with
them, checked and reloaded, all put back if the web server refuses.

Proxied hides the VPS's address and may get through strict networks better, but Cloudflare sees
the metadata the VPS sees; DNS only is a little faster and leaks less, but shows the address.
Without a CDN (`--cdn none`, the default) the web server passes the direct peer's address.

## 6. Check (the agent, alone)

```
mulebox relay check m.example.com --vps vps-1
```

Read-only, no root. From the dev machine: the name in DNS, a trusted HTTPS certificate and its
days left (it fails under 14), a request for `/` and the relay's address with a token no home has
each answering 404, plain HTTP answering 404 or sending on to HTTPS, and Cloudflare in front as its
answers show it (its 521, 522, 523, 525 and 526 are named with their fix). With `--vps`, the VPS's
own half over ssh (`mulebox relay check --here` there): the install, the relay's user, program and
site, the web server running, and, while the relay is on, a request through the public name that
the relay must count, with the client's address as the web server passed it on; a request that
never reaches the relay means a Cloudflare mode of Flexible or a site not loaded, an address of the
loopback or of Cloudflare means the real address is lost. Every failure has its code and fix;
`--json` gives `{"ok", "checks": [...]}`. The relay is off after install, so its own path is
checked only once the user switched it on.

## 7. The home's token, and the switch (the user)

```
sudo mulebox relay home add home    # the line for your node, shown once
mulebox relay status                # installed, on or off, homes connected (--json)
sudo mulebox relay on               # start it, until switched off
sudo mulebox relay on --for 3h      # start it; it stops by itself (30m, 3h, 2d; at most 7d)
sudo mulebox relay off              # stop it: all remote access ends at once
```

`sudo mulebox` works because install links your mulebox at `/usr/local/bin/mulebox`, where sudo looks. Before
the first install, or where your sudo leaves that folder out, it is `sudo "$(command -v mulebox)"`.
Install never replaces another program at that path (it says so, and leaves it), and uninstall takes away
only its own link.

**The token.** A home is one coordinator. `relay home add` shows its line (`mbh1_...`) once, and the relay
keeps only the hash. Take the whole line: after the second `_` it has the hash of this VPS's
[decoy](#a-decoy). A node whose mulebox is older than 1.220 refuses that line; upgrade it, or give it the part before
the second `_`. The line goes to the node, where `mulebox remote setup`'s sudo line asks for it, or to the
node's dashboard, Remote access, **Add a relay**. Keep it secret, and never put it on a command line. It
lets the node in at the relay and gives no right in mulebox.

`relay home list` shows the homes. `relay home remove <home>` stops a token at its next connection, and `relay
home add <home> --replace` gives a new one, which cuts the node off until it is set there.

**The switch.** Day to day you do not come here: `mulebox away on` and `off` on the dev machine, or its own page
(`mulebox dashboard open --relay`), switch the relay with no password
([away.md](away.md#always-connected-and-the-relays-switch)). The last one given counts:

- `away on --for 12h` stops the relay when away mode ends; `--always` runs it until it is stopped, and starts
  it again when the VPS does.
- `relay on` here runs it until it is switched off, or to the end of its `--for`. It lets a dev machine in only
  while the node's own lock is open too.
- While [nodes in other places](install.md#a-node-in-another-place) use it (`mulebox remote nodes on`), no end time
  stops it: `--for` is refused, here and on the dev machine's page, and `mulebox away off` leaves it running. `relay off` here stops it for
  all, also at the next start of the VPS.

**What makes the switch work.** Install writes `/etc/sudoers.d/mulebox-relay` for the user who ran sudo (or
`--owner <user>`), checked by `visudo -c`. It allows exactly
`systemctl start|stop|enable|disable mulebox-relay.service` and `mulebox-relay --state
/var/lib/mulebox-relay until` (as the relay's user: the time it stops by itself, `no end`, `nodes on|off`, or
`back ...`, which undoes a start unless another machine switched it since, on stdin) and nothing else. Every program in it belongs to root. mulebox itself, in the owner's home, is not
one, as a rule for it would be root for anyone with the owner's user. Uninstall removes the rule. A relay
installed by an older mulebox may not know all of it: run `relay install` again.

**A second relay**, on another VPS, is installed the same way, with a token of its own. On the node it is added
beside the first ([More than one relay](away.md#more-than-one-relay)). Neither relay knows of the other.

## 8. What the agent reports

The plan it showed and its digest, whether install passed (or the error, which says that all was
put back), the output of `mulebox relay check m.example.com --vps vps-1`, what the user still has
to do (DNS, Cloudflare's mode, the home's token), and that the relay stays off until switched on.

Next, on the node and the dev machine: [install.md, Remote access, in
order](install.md#remote-access-in-order), from step 3.

## Upgrading the relay (the user)

The relay goes first, then the node, then the dev machines ([Upgrade a setup you
have](away.md#upgrade-a-setup-you-have)). An older node goes on working through a newer relay.

On the VPS, as the user who installed mulebox there: the new mulebox, then install again with the
options of the first install, which `/etc/mulebox-relay/installed.json` keeps (readable by all),
and the certificate install kept in `/etc/mulebox-relay/tls/` (root's alone, so plan leaves its
check to install):

```
uv tool install --force mulebox==<version>
ARGS=$(python3 -c 'import json,shlex; r=json.load(open("/etc/mulebox-relay/installed.json")); a=["--name",r["name"],"--web-server",r["web"],"--cdn",r.get("cdn") or "none","--port",str(r["port"])]+(["--docker"] if r.get("docker") else []); t="/etc/mulebox-relay/tls/"+r["name"]; a+=["--cert",t+".crt","--key",t+".key"] if r.get("certificate")=="given" else []; print(" ".join(map(shlex.quote,a)))')
eval ~/.local/bin/mulebox relay plan $ARGS
eval sudo ~/.local/bin/mulebox relay install $ARGS
```

Install changes only what differs: the program, the sudo rule, the site. It keeps the homes and
their tokens; never run `relay home add` for a coordinator that is already set, as a new token
cuts it off until it is set on the node again. A relay that was on is restarted with the new
program, so remote sessions drop once; one that was off stays off. It ends with the hash of the
[decoy](#a-decoy) for each home, which a node set up before 1.220 is given once.

## A decoy

`relay install` puts one more file on the VPS, `/var/lib/mulebox-relay/device-backup.json` (in Docker, in the volume `mulebox-relay`), which only
root can read. It holds a token like a dev machine's, which **no machine of yours has** and which opens nothing. If anybody uses it, your
node's dashboard says so under Notices, To answer: when, how often and from which address. Most likely they read it on that VPS; else they have a
copy or backup of its disk, or the relay itself was changed and makes it up. The relay's row keeps the number of uses, also after **Seen**.

A new relay needs nothing for it: the line `relay home add` gives has both. For a relay installed before this:

1. On the VPS, [upgrade the relay](#upgrading-the-relay-the-user). Install ends with `the hash for home: ...`, and says it again each time it runs.
2. On the node's dashboard, Remote access, the relay's three dots, **Watch for a break-in**: paste the hash and type your code. The hash is
   no secret; the code is there so that nobody else sets a false one. Or, with no code, at the node's
   terminal, where it is asked: `sudo -u mulebox-gateway /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway relay decoy` (`--name
   studio` for a relay that is not the first).

**When it was used**, take the VPS as broken into, also if everything there looks right:

1. Turn the relay off on the node's dashboard, Remote access. With no code, and at once.
2. Set the VPS up anew from nothing, with new passwords and ssh keys; do not clean the old one.
3. Install the relay there again and add a home. On the dashboard remove the old relay and add the new one with its new line, then pick who uses it. Each
   machine gets a new token for it at home.

Your jobs and files were not open to the intruder: the relay sees only sealed bytes. They could see when your machines connect and from
where, and stop the relay.

**When To know says that a relay is no longer watched**, its hash is gone: a home token was given alone, or an older mulebox wrote the relay's
settings. When it says that a relay **does not take the alarm**, another node there gave the same hash. Both ways: run install again on the VPS and
give the hash it names for your home, as in 1 and 2.

**What silence does not prove.** No notice does not mean that nobody was in. The decoy works only while the relay runs and your node is connected to
it. mulebox is open source, so a careful intruder knows this file and leaves it alone, or changes the relay so that it tells nothing. It is one more
alarm, not a guard: keep the VPS up to date all the same.

It never stops or locks anything by itself, as whoever holds the VPS could then shut you out with it. Trying the token yourself, or a
backup tool that does, raises the notice as well: **Seen** puts it away until it is used again. Each home has a token of its own, which goes with
`relay home remove`; `uninstall --purge` removes the file.

## Another web server

With `--web-server other` on `plan` and `install`, mulebox installs the relay's service and nothing for the web
server: it reads and changes none of that server's configuration, and fetches no certificate. Both commands print
the rules for your server, and `mulebox relay plan --print --web-server other --name m.example.com` prints them alone:

1. HTTPS on 443 for the relay's name, with a valid certificate.
2. Exactly the path `/mulebox/relay` goes to `http://127.0.0.1:8478`, over HTTP/1.1.
3. The WebSocket upgrade is passed on (`Upgrade`, `Connection: upgrade`, `Host`).
4. `X-Real-IP` is set to the client's address, replacing any the client sent. Behind Cloudflare it is the address in
   `CF-Connecting-IP`, only on connections from Cloudflare's ranges.
5. Every other path answers 404, and so does that one while the relay is off.
6. No buffering, and a quiet connection stays open for 120 s or more.
7. No sign-in of its own on that path.

The relay listens on the VPS's loopback alone, so a web server in a container needs the host's network
(`network_mode: host`). Then `mulebox relay check m.example.com --vps vps-1` finds whether it all works: with the
relay on, a request through the public name must reach it with the client's address. To go from nginx or
Caddy to `other`, or back, uninstall first; the homes stay.

## In Docker (`--docker`)

A VPS that runs Docker can run the relay as the release's image in place of a system user and a
program: `--docker` on `plan`, `install` and the rest, with the same options otherwise. The web
server's site, the certificate, the settings, `on`, `off`, `status`, `check`, `home` and `mulebox
away` are the same; only how the relay runs differs.

```
ssh vps-1 mulebox relay plan --docker --name m.example.com --cdn cloudflare \
  --cert /home/alice/m.example.com.pem --key /home/alice/m.example.com.key
sudo "$(command -v mulebox)" relay install --docker --expect <digest> --name m.example.com ...
```

**The image.** `ghcr.io/typerhack/mulebox-relay`, made by each release from the same static
binary as the program (releasing.md, Making a release): no base image, so no shell and no other
program in it, its own user (65532), about 2 MB. The release names it by its digest in
`mulebox-relay-<version>-image.txt`, which install downloads with its SHA-256 file and checks like
the binaries, so Docker pulls exactly the image the release built and signed. To check it
yourself, `gh attestation verify oci://ghcr.io/typerhack/mulebox-relay@sha256:<digest> --repo
typerhack/mulebox`. `--image <name>` runs an image already on the VPS in place of the release's
(one you built from crates/mulebox-relay/Dockerfile); it is never pulled.

**How it runs.** The service is a thin one around `docker run`, so the relay stays off unless
switched on, as the program does, and a VPS that restarts leaves it off. The container:

- is read-only, with no capabilities (`--cap-drop ALL`) and no new privileges, as user 65532;
- shares the VPS's network and listens on `127.0.0.1:8478` only, as the program does (the relay
  refuses any other address), so no port is published and Docker adds no firewall rule;
- keeps the homes in one named volume, `mulebox-relay`, at `/var/lib/mulebox-relay`;
- reads `/etc/mulebox-relay/relay.json` read-only, and writes its status to `/run/mulebox-relay/`;
- is removed when it stops (`--rm`); systemd restarts it after a failure (`Restart=on-failure`),
  and it stays stopped when its time ends.

`mulebox relay home add|list|remove` runs the image on the volume with no network, whether the
relay is on or off. `mulebox away on` sets away mode's end the same way, through the sudo rule,
whose last line is that one `docker run` in place of the program's.

What install does in place of the user, the program and the state folder: pull the image by its
digest, name it `mulebox-relay:installed` on the VPS (the name the sudo rule uses), and make the
volume. Docker answers root alone on most VPSes, so `plan` without root lists these steps as done
only if needed, and install checks. An upgrade pulls the new image, restarts the relay if it is
on, then removes the old image. Switching an installed relay between the program and Docker is
refused (`relay.conflict`): uninstall first, then add the homes again. Docker missing or not
running, or a mulebox version with no image, is `relay.docker`.

Uninstall stops it and removes the service, the files, any container left and the image; the
volume (the homes and the [decoy](#a-decoy)) only with `--purge`.

## Settings

In `/etc/mulebox-relay/relay.json` (a key left out keeps its default; an unknown key is refused;
`sudo systemctl restart mulebox-relay` applies a change while it is on):

| Key | Default | What |
| --- | --- | --- |
| `listen` | `127.0.0.1:8478` | a loopback address only (`--port` sets the port) |
| `max_connections` | 512 | connections at once, all together |
| `device_connections` / `home_connections` | 16 / 64 | connections at once per device token / per home |
| `device_handshakes_per_minute` / `home_handshakes_per_minute` | 60 / 240 | new connections per token |
| `device_bytes_per_second` | 33554432 (32 MB) | bytes per device, both ways together |
| `failed_per_minute` | 30 | refused requests from one address before the rest are not even looked at |
| `max_devices` / `max_waiting` | 256 / 32 | device tokens a home may list / devices waiting for their home |
| `idle_s` / `ping_s` / `accept_wait_s` / `header_timeout_s` | 60 / 20 / 10 / 10 | seconds |

## Undo

`mulebox relay plan --uninstall` shows what goes, then the user runs `sudo mulebox relay
uninstall`. It stops and removes the service, the relay's site (nginx: the file and its
link; Caddy: the file and its import line), the settings, the program and the link for sudo, only files that still
carry install's first line; then checks and reloads the web server. Other sites are not touched. A
failed step puts everything back, as install does. It keeps the homes, the decoy beside them and the certificate;
`--purge` also removes those, the webroot, certbot's certificate and the system user.

Without mulebox, by hand: `/etc/mulebox-relay/installed.json` lists every file install wrote.

- nginx: `sudo systemctl disable --now mulebox-relay`, remove those files and
  `/usr/local/bin/mulebox-relay`, then `sudo nginx -t && sudo systemctl reload nginx`.
- Caddy: the same, and take the line `import /etc/caddy/mulebox-relay.caddy` out of
  `/etc/caddy/Caddyfile`, then `caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
  && sudo systemctl reload caddy`.
- Then `sudo systemctl daemon-reload` and `sudo userdel mulebox-relay`.
