# ESP32 calendar display

The following combination displayed both the checkerboard and the live calendar during testing.

- AITRIP 30-pin ESP-WROOM-32 with CP2102 USB-C and 4 MB flash
- Waveshare 7.5-inch monochrome 800 × 480 V2 panel and e-Paper Driver HAT Rev 2.3
- Original Waveshare nine-wire cable and the panel's existing flat ribbon
- GxEPD2 750 T7 driver at 1 MHz SPI, 2 ms reset pulse

The ESP32 powers and controls the HAT. The [Docker backend](../README.md#docker-backend-for-the-esp32) renders each frame. The Pi can stay disconnected throughout.

## Windows setup

1. Install Python 3 with pip. Open PowerShell in the repository root in VS Code. Arduino IDE and the PlatformIO extension are optional.
2. Connect a USB data cable. In Device Manager look under Ports for Silicon Labs CP210x. If the CP2102 has a yellow warning or code 28, download the [Silicon Labs CP210x Universal Windows Driver](https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers) or use [Microsoft Update Catalog](https://www.catalog.update.microsoft.com/Search.aspx?q=VID_10C4%26PID_EA60). Extract the driver, right-click silabser.inf and choose Install. Approve the Windows administrator prompt.
3. Run the following once. Skip virtual environment creation if it already exists.

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install platformio==6.2.0
.\.venv\Scripts\python.exe -m serial.tools.list_ports -v
~~~

## Flash and verify

Use the CP210x port in place of COM3 throughout. Close serial monitors first. Upload replaces the current application. Save a backup first if you need it. The first build downloads the compiler and libraries.

~~~powershell
$env:PLATFORMIO_CORE_DIR = "$PWD\.pio-core"
.\.venv\Scripts\pio.exe run -d firmware
.\.venv\Scripts\pio.exe run -d firmware -t upload --upload-port COM3
.\.venv\Scripts\python.exe firmware/device.py COM3 status
~~~

Expect a verified upload and `Calendar waiting for setup` on a fresh device. Previously saved settings survive normal uploads. If connection stalls, hold BOOT during Connecting and release when writing starts. Press EN once after upload if needed.

## Wire and test the panel

**Unplug USB and disconnect the Pi before wiring.** Leave the flat display ribbon seated and keep the switch settings that worked on the Pi. The interface selector should be in 4-wire SPI mode (0). Verify your revision against the [Waveshare HAT manual](https://www.waveshare.com/wiki/E-Paper_Driver_HAT).

Plug the original cable into the **small white nine-pin socket** beside the printed signal labels. Leave the black 40-pin socket empty. Trace each wire from its printed signal to the corresponding ESP32 header. Wire colors can vary.

| HAT label | ESP32 header | Function |
|---|---|---|
| VCC | 3V3 | 3.3 V supply |
| GND | GND | Common ground |
| DIN | D23 | SPI data (MOSI) |
| CLK | D18 | SPI clock |
| CS | D5 | Chip select |
| DC | TX2 (GPIO17) | Data or command |
| RST | RX2 (GPIO16) | Reset |
| BUSY | D4 | Panel status input |
| PWR | D27 | Power enable |

Rev 2.3 needs both VCC and PWR. Keep VCC on 3V3 and leave VIN unused. Check all nine wires before reconnecting USB.

Before Wi-Fi pairing, power the ESP32 by USB. The probe samples BUSY during reset without refreshing. The test draws a checkerboard. Wait at least three minutes between screen refreshes, including before first pairing.

~~~powershell
.\.venv\Scripts\python.exe firmware/device.py COM3 probe
.\.venv\Scripts\python.exe firmware/device.py COM3 test
~~~

Look for a black-and-white checkerboard. A successful test took about 2.62 seconds for the full update. Timings vary. A completion message alone cannot verify the image.

## Pair Wi-Fi and verify

From the Linux installation folder, run `sudo cut -d= -f2 .env`. Copy only the 64 hex characters. Keep the token out of screenshots and chat.

After installing the Docker backend, run the following locally and enter the 2.4 GHz network name, Wi-Fi password and the 64-character DISPLAY_TOKEN value from the server's .env file. These are stored in ESP32 flash. Keep credentials and flash backups private.

~~~powershell
.\.venv\Scripts\python.exe firmware/device.py COM3 setup
~~~

After `Setup saved`, the board restarts. The Windows helper watches for up to 90 seconds. Confirm the calendar replaces the checkerboard. Once verified, use a USB wall adapter. Repeat setup over USB to change networks or replace the token.

The firmware requests `http://192.168.0.3:18743/api/display.bin` with a bearer token. Use only on a trusted LAN because HTTP exposes the token and calendar to network observers. HTTP 200 carries 48,000 raw bytes (Pillow mode 1, top row first, MSB first, white bits set). The ESP32 waits five minutes after a full frame and retries after 30 seconds otherwise.

## Partial refresh and screen care

The first calendar frame after boot uses a full refresh. The next five frames use the GxEPD2 T7 differential waveform, followed by another full refresh to clear residual images. At the default interval this gives roughly one full refresh every 30 minutes. The server still sends the complete bitmap. The panel controller compares it with its previous frame, so no server upgrade is required.

The ESP32 switches off panel drive between partial updates and retains the controller's image memory. It hibernates the controller after the fifth partial. The checkerboard test always uses a full refresh. The next calendar frame after a test or probe also starts a new cycle.

Expect less flashing. There is no established lifespan gain. [Waveshare's 7.5-inch manual](https://www.waveshare.com/wiki/7.5inch_e-Paper_HAT_Manual) distinguishes older and newer V2 panels and recommends regular full refreshes. If text fades or old content remains visible, reduce `maxPartials` in [main.cpp](src/main.cpp) or set it to `0` for full refresh only, then rebuild and upload. Keep the normal refresh interval and avoid repeated manual tests.

At 115200 baud, look for `_Update_Full` and `_Update_Part` followed by `_PowerOff`. Keep the serial monitor open through at least two scheduled frames because opening a serial connection may reset the ESP32.

## Troubleshooting

| Symptom | Check |
|---|---|
| No COM port | Try a data cable, verify the CP210x driver and rerun the port listing. |
| BUSY timeout at power-on, update and power-off | Disconnect USB. Check the nine-pin cable, especially PWR, RST, BUSY and ground. Switching from individual 40-pin jumpers to the original cable fixed this on the tested board. |
| BUSY rises after reset but screen stays blank | Check DIN, CLK, CS, DC, ribbon seating and the panel revision. The probe alone cannot confirm SPI communication. |
| Waiting for Wi-Fi | Check the exact 2.4 GHz network name and password. Rerun setup to correct them. |
| HTTP 204 | The server has no new frame due. Wait for the next poll. |
| HTTP 403 | Verify the token and that the device IP belongs to HOUSE_NET. |
| HTTP 400 or connection failure | Check the firmware address, server host setting, port, container logs and LAN access from the Wi-Fi network. |
