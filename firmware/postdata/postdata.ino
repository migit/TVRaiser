#include <WiFi.h>
#include <HTTPClient.h>
#include "secrets.h"

constexpr int BUTTON_PIN = 32;
constexpr unsigned long DEBOUNCE_MS = 250;
constexpr unsigned long BASE_BACKOFF_MS = 2000;
constexpr unsigned long MAX_BACKOFF_MS = 300000;

unsigned long lastButtonMs = 0;
unsigned long nextRetryAtMs = 0;
uint8_t consecutiveFailures = 0;

bool connectWiFi(unsigned long timeoutMs = 15000) {
  if (WiFi.status() == WL_CONNECTED) return true;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - start) < timeoutMs) {
    delay(250);
  }
  return WiFi.status() == WL_CONNECTED;
}

unsigned long computeBackoffMs(uint8_t failures) {
  uint8_t shift = failures > 6 ? 6 : failures;
  unsigned long delayMs = BASE_BACKOFF_MS << shift;
  if (delayMs > MAX_BACKOFF_MS) delayMs = MAX_BACKOFF_MS;
  return delayMs + random(0, (delayMs / 4) + 1);
}

bool postReading(float tempC, int levelPct) {
  if (!connectWiFi()) {
    Serial.println("[net] Wi-Fi not connected");
    return false;
  }

  HTTPClient http;
  http.setTimeout(5000);
  http.setConnectTimeout(4000);

  if (!http.begin(POST_URL)) {
    Serial.println("[http] begin() failed");
    return false;
  }

  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", DEVICE_TOKEN);

  String payload = String("{\"device_id\":\"") + DEVICE_ID +
                   "\",\"temp\":" + String(tempC, 1) +
                   ",\"level\":" + String(levelPct) + "}";

  int code = http.POST(payload);
  String body = http.getString();
  http.end();

  Serial.printf("[http] POST -> %d (%s)\n", code, body.c_str());

  if (code >= 200 && code < 300) {
    consecutiveFailures = 0;
    nextRetryAtMs = 0;
    return true;
  }

  if (code == 400 || code == 401 || code == 403 || code == 422) {
    nextRetryAtMs = millis() + 30000;
    return false;
  }

  consecutiveFailures++;
  unsigned long waitMs = computeBackoffMs(consecutiveFailures);
  nextRetryAtMs = millis() + waitMs;
  Serial.printf("[retry] Backing off %lu ms\n", waitMs);
  return false;
}

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  randomSeed(esp_random());
  connectWiFi();
}

void loop() {
  bool pressed = (digitalRead(BUTTON_PIN) == LOW);
  unsigned long now = millis();

  if (pressed && (now - lastButtonMs) > DEBOUNCE_MS) {
    lastButtonMs = now;
    if (now < nextRetryAtMs) return;

    // Replace with real sensor reads (e.g., DS18B20 / ADC).
    postReading(74.5, 88);
  }
}
