"""`mulebox relay`: the relay for remote access, on a VPS (docs/design.md, Remote access through
a relay, The relay; docs/relay.md). The relay itself is the Rust program
`mulebox-relay` (crates/mulebox-relay); this package plans and installs it, its service and its site in
nginx or Caddy, checks it end to end, switches it on and off, and manages the homes it admits."""
