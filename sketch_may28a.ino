#include <WiFi.h>
#include <WebServer.h>
#include <esp32cam.h>

// WiFi credentials
const char* WIFI_SSID = "Offline 2.4";
const char* WIFI_PASS = "seedhemaut101";

// HTTP server on port 80
WebServer server(80);

// Camera resolution presets
auto loRes = esp32cam::Resolution::find(320, 240);
auto midRes = esp32cam::Resolution::find(640, 480);
auto hiRes = esp32cam::Resolution::find(800, 600);

// JPEG streaming handler
void serveJpg() {
  auto frame = esp32cam::capture();
  if (!frame) {
    Serial.println("❌ CAMERA CAPTURE FAIL");
    server.send(503, "text/plain", "Camera capture failed");
    return;
  }

  Serial.printf("✅ CAPTURE OK: %dx%d, %d bytes\n", frame->getWidth(), frame->getHeight(), frame->size());

  WiFiClient client = server.client();
  server.sendHeader("Cache-Control", "no-cache");
  server.sendHeader("Content-Type", "image/jpeg");
  server.sendHeader("Content-Length", String(frame->size()));
  server.send(200);
  client.write(frame->data(), frame->size());
}

// Resolution handlers
void handleJpgLo() {
  if (!esp32cam::Camera.changeResolution(loRes)) {
    Serial.println("⚠️ Failed to switch to LO RES");
  }
  serveJpg();
}

void handleJpgMid() {
  if (!esp32cam::Camera.changeResolution(midRes)) {
    Serial.println("⚠️ Failed to switch to MID RES");
  }
  serveJpg();
}

void handleJpgHi() {
  if (!esp32cam::Camera.changeResolution(hiRes)) {
    Serial.println("⚠️ Failed to switch to HI RES");
  }
  serveJpg();
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n🔄 Booting ESP32-CAM...");

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("🔌 Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n✅ WiFi connected");
  Serial.print("📶 IP Address: ");
  Serial.println(WiFi.localIP());

  // Camera configuration
  esp32cam::Config cfg;
  cfg.setPins(esp32cam::pins::AiThinker);  // Make sure you're using the correct board!
  cfg.setResolution(loRes);
  cfg.setBufferCount(2);
  cfg.setJpeg(85);  // Higher quality than 80

  if (!esp32cam::Camera.begin(cfg)) {
    Serial.println("❌ CAMERA INIT FAIL — restarting in 5 seconds...");
    delay(5000);
    ESP.restart();
  }

  Serial.println("✅ CAMERA INIT SUCCESS");

  // HTTP route handlers
  server.on("/", []() {
    server.send(200, "text/html", "<h1>ESP32-CAM</h1><ul><li><a href='/jpg240'>320x240</a></li><li><a href='/jpg480'>640x480</a></li><li><a href='/jpg600'>800x600</a></li></ul>");
  });
  server.on("/jpg", handleJpgLo);
  server.on("/jpg240", handleJpgLo);
  server.on("/jpg480", handleJpgMid);
  server.on("/jpg600", handleJpgHi);

  server.begin();
  Serial.println("🌐 HTTP server started");
}

void loop() {
  server.handleClient();
}
