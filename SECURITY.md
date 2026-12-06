# Security

Odeda is a single-user app that runs on your own machine over your own data.

**Reporting a problem.** Open a private report through GitHub's "Report a vulnerability" button on
the Security tab of this repository. If that is not available, open an issue that says only that
you have a security report and how to reach you, with no details. Please do not post a working
exploit or anyone's data in public.

**What to keep in mind when running it.**

- It listens on `127.0.0.1` by default. Keep it there, or put it behind a VPN (Tailscale, for
  example) or a reverse proxy with TLS. Do not expose the port to the open internet.
- The password is one shared secret with no lockout. Use a long random one.
- The Garmin client is unofficial. Your Garmin password is used once to get a token and is not
  stored; the token file is kept private to the container and left out of backups.
- The assistant, if you turn it on, sends your questions and the data it looks at to the model
  provider you choose. Settings says exactly what leaves the machine.
- The public demo at odeda.run holds only synthetic data and refuses every change.
