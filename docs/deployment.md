# Deploy the dashboard privately

For one manager, run the planner on a Mac or Linux host you control and use an [SSH tunnel](https://man.openbsd.org/ssh.1#L) from your laptop. Keep port 8765 on loopback. Other users on the host can reach loopback too, so choose a trusted machine.

The planner calls Python for advice, squad import and analytics. Static file hosting cannot run those endpoints. The bundled [Python HTTP server](https://docs.python.org/3.12/library/http.server.html) has no login and serialises solver requests. Avoid exposing it to the internet. A public service needs a production application server, HTTPS, authentication, explicit trusted origins, request limits and a bounded queue for solver work.

## Run on the host

Use the release ZIP and its matching checksum, or start in the project directory and skip extraction. The optional Linux service expects the project at `~/fpl-pro`. Use a fresh directory for a first install.

```bash
name=fpl-pro-0.2.0
shasum -a 256 -c "$name.zip.sha256"
python3.12 -m zipfile -e "$name.zip" "$HOME"
mv "$HOME/$name" "$HOME/fpl-pro"
cd "$HOME/fpl-pro"
```

Use Python 3.12 and a dedicated environment. The offline demo needs no account, trained model or capture.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/planner.txt
.venv/bin/python -m src.web.run --demo
```

On a local machine, open [the planner](http://127.0.0.1:8765/) and [model analytics](http://127.0.0.1:8765/analytics). For a remote host, connect as described below. Check that **Find best plan** produces a weekly plan and the analytics chart loads. The ZIP includes aggregate scores. See [model analytics](experiments.md#phase-2-and-model-analytics) for the additional inputs needed for player rankings and replays.

## Connect from another computer

With SSH access to the host, run this in a separate terminal or PowerShell on the client. Replace `user@host` with the SSH destination.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@host
```

Keep the tunnel open. Visit **http://127.0.0.1:8765/** exactly. The browser must use the same host and port as the server's printed origin. Using `localhost` or translating ports can load the page but fail on **Find best plan** with HTTP 403. If busy, run the server with `--port 8766` and use 8766 everywhere. Stop the tunnel with Ctrl+C.

## Use live data

Stop the demo with Ctrl+C. From the project root on the host, capture public FPL data and start the planner only if capture succeeds.

```bash
.venv/bin/python -m src.ingest.run && .venv/bin/python -m src.web.run
```

The server reads the latest processed snapshot at startup. Before a deadline, save your squad, stop the server, repeat the command and reload the page. Check the gameweek, capture time and selling prices. An open tab will ask you to reload if the server has switched to a different snapshot. An existing scheduled capture still requires a server restart. Between seasons use the demo or a saved `--snapshot`.

## Keep it running on Linux

On a host with a systemd user session, first capture data successfully and stop any foreground server. Install the [user service](../deploy/fpl-pro.service) from `~/fpl-pro`. It serves the latest saved snapshot and restarts on failure.

```bash
cd "$HOME/fpl-pro"
mkdir -p "$HOME/.config/systemd/user"
cp deploy/fpl-pro.service "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now fpl-pro.service
systemctl --user status fpl-pro.service
curl -fsS http://127.0.0.1:8765/data -o /dev/null
```

For startup at boot and operation after logout, an administrator can [enable lingering](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html) for this account with `loginctl enable-linger "$USER"`. This affects the user's other services too. Continue using the SSH tunnel for access.

Refresh from the project directory with the following command. A failed capture leaves the running server in place. Check the displayed deadline before using any older data.

```bash
.venv/bin/python -m src.ingest.run && systemctl --user restart fpl-pro.service
```

Inspect logs with `journalctl --user -u fpl-pro.service -n 50`. Stop automatic startup with `systemctl --user disable --now fpl-pro.service`. To upgrade, preserve the existing directory and its private data, install the new release in a fresh `~/fpl-pro`, repeat setup and recheck both pages. To roll back, restore the previous directory at the same path and restart the service.
