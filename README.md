# Home Calendar

A Raspberry Pi 4 household calendar for a Waveshare 7.5-inch E-Ink display. The local dashboard manages accounts, shared events, calendar subscriptions, Ecowitt weather and readsb flyovers.

## Install or update from Windows

This deployment targets a Pi named calendar with Raspberry Pi OS, SPI enabled, a V2 display and the Waveshare drivers in /root/e-Paper. Stop the old foreground app with Ctrl+C before the first install. Reserve the Pi address in your router. From the project directory, replace the two example addresses with your own.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\install.ps1 -Weather 192.168.1.20 -Aircraft 192.168.1.21
~~~

The command uses SCP and SSH as root on calendar.local. Use -Pi with an IP address if needed. Confirm the host fingerprint on the Pi with ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub. Enter credentials only at SSH prompts. No GitHub push is required. The copy in /root/home-calendar is left alone. If you use a Pi checkout instead, run the following there as root with your own addresses.

~~~bash
ECOWITT_IP=192.168.1.20 ADSB_IP=192.168.1.21 bash deploy/install.sh
~~~

On first install the service copies the existing SQLite database from /root/home-calendar/instance into /var/lib/home-calendar. It generates a new session secret. Sign in again with your original account. If there is no admin, the installer prompts for one. Updates preserve the service database and /etc/home-calendar/settings. Run the installer again after code changes. Running git pull alone does not update the service.

## Dashboard

Open https://calendar.local on the home network. The installer generates a self-signed certificate. Compare its SHA-256 fingerprint in your browser with the installer output before trusting it. If the browser blocks local certificates, import the verified public certificate from /etc/home-calendar/calendar.crt for this device using your browser's certificate settings. Keep the private key on the Pi. Reinstall before the one-year certificate expires to renew it in the final week.

HTTPS binds to the Pi's private IPv4 address and the app accepts requests from the detected home subnet. This includes wired devices sharing that subnet. Isolate guests at the router and never forward port 443. If the IP changes, rerun installation. For a subnet change also update HOUSE_NET in /etc/home-calendar/settings.

- **Display** defaults to five minutes. Admins can select 5, 10, 15, 30 or 60 minutes. Manual refresh observes a three-minute minimum while running. The browser preview updates every minute. Status updates every 15 seconds.
- **Housemates** lets the admin create or remove accounts. Each member can change their password and manage their own feeds. Everyone can add or delete shared household events.
- **My calendars** accepts supported Google, Outlook and iCloud ICS subscription links. Busy only hides titles. Hidden pauses the feed and clears its cache. Sync runs every 15 minutes. Treat links as secrets. The SQLite database stores links and event data in plain text. Protect backups.
- **Receivers** stores private IPv4 addresses. Ecowitt readings refresh every minute and expire after 30 minutes. Aircraft polling runs every 10 seconds using readsb on port 8507. Distance is relative to the receiver. The history shows up to 100 passes from the past 24 hours. Saved dashboard settings override environment values.

## Service management

~~~bash
systemctl status home-calendar --no-pager
journalctl -u home-calendar -n 50 --no-pager
systemctl restart home-calendar
~~~

The application runs as home-calendar under systemd with automatic startup and restart. To stop it fully, stop both home-calendar.socket and home-calendar.service. The active files live under /opt/home-calendar. The default time zone is America/New_York. Change HOUSE_TZ in /etc/home-calendar/settings and restart the service to change it.
