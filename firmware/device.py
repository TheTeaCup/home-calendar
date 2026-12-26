"""USB setup and diagnostics. Run with the same Python used for PlatformIO."""
import argparse
import getpass
import re
import time

import serial


def command(action):
    if action != "setup":
        return action.encode()
    ssid = input("2.4 GHz Wi-Fi name: ")
    password = getpass.getpass("Wi-Fi password: ")
    token = getpass.getpass("Calendar device token (64 hex characters): ")
    if (not 1 <= len(ssid.encode()) <= 32 or not 8 <= len(password.encode()) <= 63
            or any(c in ssid + password for c in "\t\r\n")
            or not re.fullmatch("[0-9a-fA-F]{64}", token)):
        raise SystemExit("Check Wi-Fi name, password length and device token.")
    return f"set {ssid}\t{password}\t{token}".encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("port")
    parser.add_argument("action", choices=("status", "test", "setup", "probe"))
    args = parser.parse_args()
    payload = command(args.action)
    with serial.Serial(args.port, 115200, timeout=0.5) as port:
        port.dtr = False
        port.rts = False
        time.sleep(2)
        port.reset_input_buffer()
        port.write(payload + b"\n")
        deadline = time.monotonic() + (60 if args.action == "test" else 12)
        while time.monotonic() < deadline:
            line = port.readline().decode(errors="replace").strip()
            if line:
                print(line)
            if args.action == "setup" and line == "Setup saved":
                print("Waiting up to 90 seconds for the first calendar frame...")
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    event = port.readline().decode(errors="replace").strip()
                    if event.startswith(("Waiting for Wi-Fi", "No complete frame", "BUSY before",
                                         "Busy Timeout", "_Power", "_Update", "Display cycle finished")):
                        print(event)
                    if event.startswith("Display cycle finished"):
                        break
                else:
                    print("Settings saved, but no full display cycle observed yet.")
                break
            if line.startswith(("Calendar ", "Setup saved", "Display cycle finished", "Probe complete")):
                break
        else:
            raise SystemExit("No successful response. Check the port and firmware.")
