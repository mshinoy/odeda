# Security

Odeda is a single-user app that runs on your own machine over your own data.

**Reporting a problem.** Open an issue with the **Security report (contact only)** form at
https://github.com/mshinoy/odeda/issues/new/choose. It asks only how to reach you (public on the
issue), with no details, and the maintainer will
contact you to take it from there. Please do not post a working exploit or anyone's data in
public.

**What to keep in mind when running it.**

- It listens on `127.0.0.1` by default. Keep it there, or put it behind a VPN (Tailscale, for
  example) or a reverse proxy with TLS. Do not expose the port to the open internet.
- The password is one shared secret with no lockout. Use a long random one.
- The Garmin client is unofficial. Your Garmin password is used once to get a token and is not
  stored; the token file is kept private to the container and left out of backups.
- The assistant, if you turn it on, sends your questions and the data it looks at to the model
  provider you choose. Settings says exactly what leaves the machine.
- The public demo at odeda.run holds only synthetic data and refuses every change.
