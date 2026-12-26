# Home Calendar

Home Calendar shows household events, calendar subscriptions, Ecowitt weather and readsb flyovers on a 7.5-inch E-Ink display. The tested Wi-Fi build uses a Linux server to render the calendar and an ESP32 to drive the display. The [standalone Raspberry Pi installation](#install-on-the-calendar-pi-from-github) remains available.

1. Install the Docker backend below.
2. [Flash the ESP32, wire the original nine-pin cable and test the screen](firmware/README.md).
3. [Pair Wi-Fi and verify the first calendar refresh](firmware/README.md#pair-wi-fi-and-verify).

The ESP32 alternates one full refresh with five differential updates to reduce flashing. See [partial refresh and screen care](firmware/README.md#partial-refresh-and-screen-care) to adjust this or use full refresh only.

## Docker backend for the ESP32

For a fresh installation, use a Linux server with Git, Docker Engine, Docker Compose v2, iproute2 and curl. Reserve 192.168.0.3 on the 192.168.0.0/24 LAN. The server and display must be reachable from the same trusted network. HTTP carries credentials and calendar data in clear text. Keep port 18743 private. This deployment leaves port 8080 alone.

~~~bash
git clone https://github.com/TheTeaCup/home-calendar.git
cd home-calendar
sudo bash setup.sh
~~~

Create the first administrator at the prompt with a password of at least 12 characters. Open http://192.168.0.3:18743/ and sign in. Configure feeds and receiver addresses under Dashboard. The installer starts a fresh database without importing any Pi accounts. Compose restarts the service after reboot.

If using another server, change the IP in `setup.sh`, `compose.yaml` and the URL in `firmware/src/main.cpp` before building. Match `HOUSE_NET` to the client subnet. If changing ports, update the Compose mapping, `HOUSE_PORT`, Dockerfile bind address, installer checks and firmware URL together.

For USB pairing, read the token locally with `sudo cut -d= -f2 .env` and enter it in the Windows device setup prompt. The display polls after five minutes and retries after 30 seconds if no frame is due. Changes to the interval and manual refresh requests take effect at a future poll. A frame request does not confirm a physical refresh.

### Updates and backups

Protect the server's `.env` and the `home-calendar_calendar-data` volume containing SQLite and the session secret. Stop the service before making a file-based backup. Avoid `docker compose down -v` because it removes the data volume.

For a Git checkout, use `git pull --ff-only` before rebuilding. For an existing tarball installation, extract the updated backend bundle into the same directory, preserving `.env` and `.admin-created`. Rebuilding the server does not reflash the ESP32.

~~~bash
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail 50 calendar
~~~

For the optional console transfer used in the original installation, run `py -3 deploy/serve_bundle.py` on the Windows PC at 192.168.0.57. For 20 minutes it serves only the backend archive to 192.168.0.3. In the Linux install directory run `curl -fO http://192.168.0.57:18744/calendar.tar.gz`, compare `sha256sum calendar.tar.gz` with the Windows output, then run `tar -xzf calendar.tar.gz`. Use `sudo bash setup.sh` on first install.

## Add a household event

Sign in, open Calendar and select a date. Dots mark scheduled days. Enter a title and select the start and end times in the displayed home time zone, or check All day for a single date. Choose Add to household. Both accounts can see the saved event and remove it under Manage. The E-Ink display shows the next three events on its regular refresh cycle. Subscribed calendars remain read-only.

## Install on the calendar Pi from GitHub

Run as root on Raspberry Pi OS with Python 3.11 or newer. Reserve 192.168.0.53 for this Pi in your router. The installer checks for this address and an available port 80. Stop the old foreground app with Ctrl+C. Keep the original instance directory if you want to import its data.

On a fresh OS, install Git and enable SPI. Reboot once and reconnect.

~~~bash
apt update
apt install -y git
raspi-config nonint do_spi 0
reboot
~~~

For a fresh checkout, run the following. Skip the Waveshare clone if the driver already exists.

~~~bash
cd /root
git clone https://github.com/TheTeaCup/home-calendar.git
if [ ! -d /root/e-Paper ]; then
  git clone --depth 1 https://github.com/waveshareteam/e-Paper.git /root/e-Paper
fi
cd /root/home-calendar
ECOWITT_IP=192.168.0.72 ADSB_IP=192.168.0.3 bash deploy/install.sh
~~~

For updates to an existing checkout, use the following instead.

~~~bash
cd /root/home-calendar
git pull --ff-only
ECOWITT_IP=192.168.0.72 ADSB_IP=192.168.0.3 bash deploy/install.sh
~~~

## Deploy directly from Windows

From the VS Code project directory, run the following to upload the current local files without pushing to GitHub. This requires the same Pi and driver setup.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\install.ps1 -Weather 192.168.0.72 -Aircraft 192.168.0.3
~~~

The script uses SCP and SSH as root on 192.168.0.53. Verify the SSH fingerprint on the Pi with ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub.

On first install the service copies the existing SQLite database from /root/home-calendar/instance into /var/lib/home-calendar. It generates a new session secret. Sign in again with your original account. If there is no admin, the installer prompts for one. Updates preserve the service database and /etc/home-calendar/settings. Run the installer again after code changes. Running git pull alone does not update the service.

## Dashboard

Open http://192.168.0.53 from the home subnet. The systemd socket listens on that IPv4 address on port 80. Other Host headers are rejected. The app also allows wired clients on the same subnet. HTTP sends logins, session cookies and calendar links without encryption. Use only on a trusted network and never forward port 80. The service starts automatically after reboot.

- **Display** defaults to five minutes. Admins can select 5, 10, 15, 30 or 60 minutes. Manual refresh observes a three-minute minimum while running. The browser preview updates every minute. Status updates every 15 seconds.
- **Housemates** lets the admin create or remove accounts. Each member can change their password and manage their own feeds. Everyone can add or delete shared household events.
- **My calendars** accepts supported Google, Outlook and iCloud ICS subscription links. Busy only hides titles. Hidden pauses the feed and clears its cache. Sync runs every 15 minutes. Treat links as secrets. The SQLite database stores links and event data in plain text. Protect backups.
- **Receivers** stores private IPv4 addresses. Ecowitt readings refresh every minute and expire after 30 minutes. Aircraft polling runs every 10 seconds using readsb on port 8507. Distance is relative to the receiver. The history shows up to 100 passes from the past 24 hours. Saved dashboard settings override environment values.

## Optional airport routes

Under Receivers, check Show airport routes and save. The Pi sends eligible airline callsigns from the 24-hour flyover history to [ADSBDB](https://www.adsbdb.com/) over HTTPS. The feature defaults to off. No API key is required. The lookup omits your receiver location and skips aircraft identifiers without a callsign.

Matches show published origin and destination codes in Flyovers and alongside the latest callsign on E-Ink. Codes use IATA where available, otherwise ICAO. Schedules, reused callsigns and diversions can cause mismatches. Without a match the panel retains its aircraft type field. Lookup results are kept in memory only. The dashboard preview updates every minute and the physical screen follows its normal refresh interval.

## Raspberry Pi service management

~~~bash
systemctl status home-calendar --no-pager
journalctl -u home-calendar -n 50 --no-pager
systemctl restart home-calendar
~~~

The application runs as home-calendar under systemd with automatic startup and restart. To stop it fully, stop both home-calendar.socket and home-calendar.service. The active files live under /opt/home-calendar. The default time zone is America/New_York. Change HOUSE_TZ in /etc/home-calendar/settings and restart the service to change it.
