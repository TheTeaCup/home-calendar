#include <Arduino.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <SPI.h>
#include <epd/GxEPD2_750_T7.h>

// Waveshare monochrome 7.5 V2. Keep the panel idle until explicitly enabled.
GxEPD2_750_T7 panel(5, 17, 16, 4); // CS, DC, RST, BUSY
constexpr int powerPin = 27;
constexpr size_t frameSize = 800 * 480 / 8;
uint8_t frame[frameSize];
Preferences prefs;
String ssid, password, token;
bool configured = false;
uint32_t nextPoll = 0;

// Keep controller RAM between differential refreshes, with panel drive off.
constexpr uint8_t maxPartials = 5; // Set to zero for full refresh only.
uint8_t partialsLeft = 0;

void showFrame(bool diagnostic = false) {
    bool full = diagnostic || !partialsLeft;
    if (full) {
        pinMode(powerPin, OUTPUT);
        digitalWrite(powerPin, HIGH);
        delay(150);
        SPI.begin(18, -1, 23, 5);
        panel.selectSPI(SPI, SPISettings(1000000, MSBFIRST, SPI_MODE0));
        panel.init(115200, true, 2, false);
        delay(500);
    }
    Serial.println(full ? "Calendar refresh: full" : "Calendar refresh: partial");
    Serial.printf("BUSY before frame: %d\n", digitalRead(4));
    panel.writeImage(frame, 0, 0, 800, 480);
    panel.refresh(!full);
    partialsLeft = diagnostic ? 0 : (full ? maxPartials : partialsLeft - 1);
    if (partialsLeft) panel.powerOff();
    else panel.hibernate();
    Serial.println("Display cycle finished. Check screen and BUSY diagnostics.");
}

void sampleBusy(const char *phase) {
    pinMode(4, INPUT);
    delay(10);
    int plain = digitalRead(4);
    pinMode(4, INPUT_PULLUP);
    delay(10);
    int up = digitalRead(4);
    pinMode(4, INPUT_PULLDOWN);
    delay(10);
    int down = digitalRead(4);
    pinMode(4, INPUT);
    Serial.printf("%s BUSY plain=%d pullup=%d pulldown=%d\n", phase, plain, up, down);
}

void configure() {
    // One USB line, no credential echo. Store all fields together.
    String line = Serial.readStringUntil('\n');
    if (line == "status") {
        Serial.println(configured ? "Calendar configured" : "Calendar waiting for setup");
        return;
    }
    if (line == "probe") {
        partialsLeft = 0;
        sampleBusy("Initial");
        pinMode(powerPin, OUTPUT);
        digitalWrite(powerPin, HIGH);
        delay(150);
        sampleBusy("PWR high");
        pinMode(16, OUTPUT);
        digitalWrite(16, HIGH);
        delay(30);
        digitalWrite(16, LOW);
        delay(2);
        digitalWrite(16, HIGH);
        int high = 0;
        for (int i = 0; i < 500; ++i) {
            high += digitalRead(4);
            delay(1);
        }
        Serial.printf("BUSY high after reset: %d/500\n", high);
        sampleBusy("Reset released");
        pinMode(16, INPUT);
        digitalWrite(powerPin, LOW);
        Serial.println("Probe complete");
        return;
    }
    if (line == "test") {
        for (size_t i = 0; i < frameSize; ++i)
            frame[i] = ((i / 6000 + (i % 100) / 10) % 2) ? 0xff : 0;
        showFrame(true);
        return;
    }
    if (!line.startsWith("set ")) return;
    String data = line.substring(4);
    int a = data.indexOf('\t'), b = data.lastIndexOf('\t');
    if (a < 1 || a > 32 || b - a < 9 || b - a > 64 ||
        data.length() != b + 65 || data.indexOf('\t', a + 1) != b ||
        prefs.putString("config", data) != data.length()) {
        Serial.println("Setup rejected");
        return;
    }
    Serial.println("Setup saved");
    Serial.flush();
    ESP.restart();
}

void setup() {
    Serial.begin(115200);
    Serial.setTimeout(1500);
    prefs.begin("calendar", false);
    String data = prefs.getString("config", "");
    int a = data.indexOf('\t'), b = data.lastIndexOf('\t');
    configured = a > 0 && b > a && data.length() == b + 65;
    Serial.println("Home Calendar ESP32 v1 - 800x480");
    if (!configured) {
        Serial.println("Calendar waiting for setup");
        return;
    }
    ssid = data.substring(0, a);
    password = data.substring(a + 1, b);
    token = data.substring(b + 1);
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(ssid.c_str(), password.c_str());
    nextPoll = millis() + 8000;
}

void loop() {
    if (Serial.available()) configure();
    delay(20);
    if (!configured || int32_t(millis() - nextPoll) < 0) return;
    nextPoll = millis() + 30000;
    if (WiFi.status() != WL_CONNECTED) {
        Serial.println("Waiting for Wi-Fi");
        WiFi.reconnect();
        return;
    }
    WiFiClient client;
    HTTPClient http;
    http.begin(client, "http://192.168.0.3:18743/api/display.bin");
    http.setConnectTimeout(4000);
    http.setTimeout(8000);
    http.addHeader("Authorization", "Bearer " + token);
    int code = http.GET();
    bool complete = code == 200 && http.getSize() == frameSize &&
        http.getStream().readBytes(frame, frameSize) == frameSize;
    http.end();
    if (!complete) {
        Serial.printf("No complete frame (HTTP %d)\n", code);
        return;
    }
    showFrame();
    nextPoll = millis() + 300000;
}
