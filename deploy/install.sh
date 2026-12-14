#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]] || { echo "Run this installer as root."; exit 1; }
base=/opt/home-calendar
data=/var/lib/home-calendar
conf=/etc/home-calendar
src=/root/home-calendar/instance
driver=/root/e-Paper/RaspberryPi_JetsonNano/python/lib/waveshare_epd
[[ -f $driver/epd7in5_V2.py ]] || { echo "Waveshare V2 driver missing under $driver"; exit 1; }
if ss -Hltn 'sport = :8080' | grep -q .; then
  echo "Stop the previous calendar with Ctrl+C first. Port 8080 is in use."
  exit 1
fi
ipaddr=192.168.0.53
cidr=$(ip -4 -o addr show scope global | awk -v ip="$ipaddr" 'index($4,ip"/")==1 {print $4;exit}')
if [[ -z $cidr ]]; then
  echo "This Pi needs $ipaddr. Check hostname -I and your router reservation."
  exit 1
fi
if ss -Hltn 'sport = :80' | grep -q . && ! systemctl list-sockets --no-legend --no-pager home-calendar.socket | grep -Fq "$ipaddr:80 "; then
  echo "Port 80 is already in use. No service was stopped."
  exit 1
fi
subnet=$(python3 -c 'import ipaddress,sys
ip=ipaddress.ip_interface(sys.argv[1])
if not any(ip.network.subnet_of(ipaddress.ip_network(n)) for n in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12")): sys.exit("Expected a private home network")
print(ip.network)' "$cidr")
echo "Dashboard address $ipaddr, network $subnet"
apt-get update
apt-get install -y python3-venv python3-gpiozero python3-lgpio python3-spidev fonts-dejavu-core curl
getent passwd home-calendar >/dev/null || useradd --system --user-group --home-dir "$data" --shell /usr/sbin/nologin home-calendar
for group in gpio spi; do usermod -aG "$group" home-calendar; done
install -d -m 755 "$base" "$base"/{deploy,templates,static,drivers}
install -d -m 700 -o home-calendar -g home-calendar "$data"
install -d -m 750 -o root -g home-calendar "$conf"
python3 -m venv --system-site-packages "$base/venv"
"$base/venv/bin/python" -m pip install -r requirements.txt 'gunicorn>=23'
if [[ ! -e $conf/settings ]]; then
  cat > "$conf/settings" <<EOF
PANEL=V2
HOUSE_TZ=${HOUSE_TZ:-America/New_York}
HOUSE_NET=$subnet
ECOWITT_IP=${ECOWITT_IP:-}
ADSB_IP=${ADSB_IP:-}
EOF
  chmod 600 "$conf/settings"
fi
systemctl stop home-calendar.service home-calendar.socket 2>/dev/null || true
install -m 644 app.py board.py flights.py ecowitt.py "$base/"
install -m 644 templates/home.html "$base/templates/"
install -m 644 static/style.css static/dashboard.js "$base/static/"
install -m 644 deploy/gunicorn.conf.py "$base/deploy/"
cp -R "$driver" "$base/drivers/"
chmod -R a+rX "$base/drivers/waveshare_epd"
if [[ ! -e $data/home.db && -s $src/home.db ]]; then
  python3 - "$src/home.db" "$data/home.db" <<'PY'
import sqlite3,sys
with sqlite3.connect(sys.argv[1]) as source, sqlite3.connect(sys.argv[2]) as target:
    source.backup(target)
PY
  chown home-calendar:home-calendar "$data/home.db"
  chmod 600 "$data/home.db"
fi
cd "$base"
run_app() {
  runuser -u home-calendar -- env HOUSE_DATA="$data" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$base/drivers" "$base/venv/bin/python" "$@"
}
if ! run_app -c 'import app; raise SystemExit(not app.db().execute("select 1 from users where admin=1").fetchone())'; then
  run_app -m flask --app app setup
fi
run_app -c 'import app; print("Preview:",app.render_board(app.db()).size)'
cd - >/dev/null
install -m 644 deploy/home-calendar.service /etc/systemd/system/
cat > /etc/systemd/system/home-calendar.socket <<EOF
[Unit]
Description=Home Calendar local HTTP
[Socket]
ListenStream=$ipaddr:80
FreeBind=yes
[Install]
WantedBy=sockets.target
EOF
systemctl daemon-reload
systemctl enable --now home-calendar.socket
systemctl enable --now home-calendar.service
if ! curl --noproxy "*" --retry 10 --retry-delay 2 --retry-all-errors -fsS --max-time 5 "http://$ipaddr/" >/dev/null; then
  systemctl status home-calendar --no-pager || true
  exit 1
fi
systemctl is-active home-calendar.service
echo "Ready at http://$ipaddr"
