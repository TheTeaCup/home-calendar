# Home Calendar

A shared calendar for two or more housemates. Open sample.png for the simulated 800 × 480 display. No accounts or example appointments are installed.

## Windows • VS Code PowerShell

Run in the project folder with Python 3.11 or newer.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app setup
.\.venv\Scripts\python.exe app.py
~~~

Run setup only once to create your admin account. Open http://127.0.0.1:8080 and sign in. Under Housemates, create the second account. Have your roommate change the initial password. Use Ctrl+C to stop. Run the last command to restart. Test with .\.venv\Scripts\python.exe -m unittest -v.

## Raspberry Pi OS

~~~bash
sudo apt update
sudo apt install -y python3-venv fonts-dejavu-core git python3-gpiozero python3-spidev python3-lgpio
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app app setup
.venv/bin/python app.py
~~~

Each installation has a separate database. Defaults are US Eastern time, Fahrenheit and mph. Set HOUSE_TZ to an IANA name before startup to change time zone.

## Local network

Default is loopback only. To test with dummy data on your home network, set HOUSE_BIND to the Pi's private wlan0 IPv4 address before starting, e.g. export HOUSE_BIND=192.168.1.42. Browse to http://192.168.1.42:8080 using your actual address. Reserve that address on your router. Limit inbound traffic to your trusted home subnet and Wi-Fi interface with the host firewall. Binding to a private address alone cannot exclude wired or routed clients. Never forward these ports.

The built-in server uses plain HTTP. Before entering real passwords or private links over Wi-Fi, use a local HTTPS reverse proxy with a trusted certificate, keep the backend on loopback and set HTTPS=1 for secure cookies. Use a local test account until then. Store secrets outside Git. The instance directory contains hashed passwords, the signing key, unencrypted feed links and cached data. The Pi owner can read these files. Protect backups accordingly.

## Calendars

Paste direct HTTPS or webcal ICS subscription URLs from supported Google Calendar, iCloud or Outlook hosts. No OAuth, redirects or sign-in pages. Treat links as credentials. Avoid publishing private calendars publicly. If a provider requires public sharing, leave it disconnected until authenticated integration is available. Use Busy only to omit titles, Show titles for public-class events or Hidden to clear the cache and pause. Shared events are visible and deletable by everyone. Feed updates run every 15 minutes and after connecting. Reload the page for new data. A failed sync keeps the prior cache. Dates cover roughly the next two months.

## Optional hardware

Confirm the panel revision. Enable SPI in raspi-config, reboot and install the official driver alongside the project.

~~~bash
git clone --depth 1 https://github.com/waveshareteam/e-Paper.git "$HOME/e-Paper"
export PYTHONPATH="$HOME/e-Paper/RaspberryPi_JetsonNano/python/lib"
export PANEL=V2
.venv/bin/python app.py
~~~

Use V1 for 640 × 384 or V2 for 800 × 480 black and white. Without PANEL the web preview works independently. The physical display refreshes every 15 minutes.

For a compatible Ecowitt custom upload gateway, set STATION_KEY to the exact PASSKEY sent by your gateway. The optional HTTP listener accepts form posts at /weather on port 8081 on HOUSE_BIND. With loopback binding, proxy only that endpoint to the station and restrict the source to its IP. Missing fields show dashes. Readings expire after 30 minutes. Gateway model and physical panel still need verification.


## Ecowitt GW2000B local polling

From the activated Pi environment, test with `python ecowitt.py YOUR_GATEWAY_IP`. Start with `ECOWITT_IP=YOUR_GATEWAY_IP python app.py` in your usual panel environment. Alternatively, save a private IPv4 address under Ecowitt gateway in the admin dashboard. A saved value overrides the environment, including a blank value to disable polling. Leave STATION_KEY unset for polling alone.

Polling uses the local HTTP endpoint /get_livedata_info every minute. The display refreshes every 15 minutes. Reload the dashboard to see the latest cached values. Failed polls preserve readings for up to 30 minutes from the last success. Missing fields show dashes. The piezo daily total comes from 0x10.

## Local aircraft receiver

Set ADSB_IP to the receiver's private IPv4 address before starting the app, or save it in the admin dashboard. Saved settings override the environment. The receiver must serve /data/receiver.json and /data/aircraft.json over HTTP on port 8507. Keep both Pi clocks synchronized. The receiver location is read at runtime. It is the distance reference, so it should be near your home.

The worker checks every 10 seconds. Defaults are a 5-mile horizontal radius and a 35,000 ft reported altitude ceiling. Ground targets and stale positions are skipped. Observations of the same aircraft less than five minutes apart form a pass. The panel shows the closest sampled position of the most recently seen pass, including local time. Type and speed depend on the feed. The dashboard lists up to 100 passes in the last 24 hours. No external API key is needed. A blank saved IP turns polling off. Changing settings clears the local pass history.
