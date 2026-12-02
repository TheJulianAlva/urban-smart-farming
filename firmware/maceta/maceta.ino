/*
  MACETA INTELIGENTE - ESP32 con Wi-Fi + MQTT (HiveMQ Cloud)

  Sensores: humedad de suelo capacitivo v1.2, DHT11 (KY-015), TEMT6000, LDR 5537
  Actuador: bomba sumergible vía módulo relé (canal 1)

  Flujo:
    - Publica cada INTERVALO_PUBLICACION_MS en  usf/telemetria/<MAC>
        {"moisture": %, "temperature": °C, "light": %}
    - Escucha comandos en  usf/commands/<MAC>
        {"actuator_type":"pump","action":"on|off","duration_seconds":N|null}
    - El backend decide cuándo regar; el ESP32 solo obedece, con tope de seguridad.

  Librerías (Gestor de librerías):
    - "PubSubClient" de Nick O'Leary
    - "DHT sensor library" de Adafruit
    - "Adafruit Unified Sensor"
  Placa: "ESP32 Dev Module"

  Antes de compilar: copia secrets.example.h a secrets.h y rellénalo.
*/

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <DHT.h>
#include "secrets.h"

// ---------------- PINES ----------------
// Con Wi-Fi activo el ADC2 (GPIO 0,2,4,12-15,25-27) NO funciona: todo analógico va en ADC1.
#define PIN_SUELO  34   // salida analógica sensor capacitivo (ADC1, solo entrada)
#define PIN_TEMT   35   // TEMT6000 (ADC1, solo entrada)
#define PIN_LDR    33   // LDR con divisor (3.3V - LDR - pin - 10k - GND) (ADC1)
#define PIN_DHT    4    // DHT11 (digital, no usa ADC)
#define PIN_RELE   17   // IN1 del módulo de relé

#define DHTTYPE DHT11
DHT dht(PIN_DHT, DHTTYPE);

// ---------------- CALIBRACIÓN (valores raw ADC 0-4095) ----------------
// Valores PROVISIONALES: mide con el monitor serie y ajústalos.
//  Suelo: SECO = sensor al aire, MOJADO = sensor sumergido en agua (el capacitivo es inverso).
//  Luz:   OSCURO = TEMT6000 tapado, PLENA = bajo la luz máxima que quieras contar como 100 %.
const int SUELO_SECO   = 3600;
const int SUELO_MOJADO = 1500;
const int LUZ_OSCURO   = 0;
const int LUZ_PLENA    = 3000;

// ---------------- BOMBA ----------------
const bool RELE_ACTIVO_EN_LOW = true;                  // la mayoría de módulos: activo en LOW
const unsigned long BOMBA_MAX_MS = 30000UL;            // tope de seguridad por encendido
const unsigned long BOMBA_DEFECTO_MS = 10000UL;        // si el comando no trae duración

// ---------------- RED ----------------
const unsigned long INTERVALO_PUBLICACION_MS = 15000UL;
const unsigned long REINTENTO_RED_MS = 5000UL;

WiFiClientSecure netClient;
PubSubClient mqtt(netClient);

String mac;
String topicTelemetria;
String topicComandos;

unsigned long ultimaPublicacion = 0;
unsigned long ultimoReintento = 0;
bool bombaEncendida = false;
unsigned long bombaApagarEn = 0;

// ---------------- BOMBA ----------------
void bombaOn(unsigned long duracionMs) {
  if (duracionMs == 0 || duracionMs > BOMBA_MAX_MS) duracionMs = BOMBA_MAX_MS;
  digitalWrite(PIN_RELE, RELE_ACTIVO_EN_LOW ? LOW : HIGH);
  bombaEncendida = true;
  bombaApagarEn = millis() + duracionMs;
  Serial.printf(">> Bomba ON (%lu ms)\n", duracionMs);
}

void bombaOff() {
  digitalWrite(PIN_RELE, RELE_ACTIVO_EN_LOW ? HIGH : LOW);
  if (bombaEncendida) Serial.println(">> Bomba OFF");
  bombaEncendida = false;
}

// ---------------- SENSORES ----------------
int leerAnalogico(int pin, int muestras = 10) {
  long suma = 0;
  for (int i = 0; i < muestras; i++) {
    suma += analogRead(pin);
    delay(5);
  }
  return suma / muestras;
}

float aPorcentaje(int raw, int en0, int en100) {
  float p = (float)(raw - en0) * 100.0f / (float)(en100 - en0);
  return constrain(p, 0.0f, 100.0f);
}

// ---------------- COMANDOS ----------------
// Busca "clave" en el JSON y devuelve el texto que sigue a los dos puntos
// (tolera los espacios que genera json.dumps de Python). Devuelve "" si no existe.
String valorJson(const String& json, const char* clave) {
  String buscada = String("\"") + clave + "\"";
  int i = json.indexOf(buscada);
  if (i < 0) return "";
  i = json.indexOf(':', i + buscada.length());
  if (i < 0) return "";
  i++;
  while (i < (int)json.length() && (json[i] == ' ' || json[i] == '"')) i++;
  int fin = i;
  while (fin < (int)json.length() && json[fin] != '"' && json[fin] != ',' && json[fin] != '}' && json[fin] != ' ') fin++;
  return json.substring(i, fin);
}

void onMensaje(char* topic, byte* payload, unsigned int length) {
  String json;
  json.reserve(length);
  for (unsigned int i = 0; i < length; i++) json += (char)payload[i];
  Serial.printf("<< %s: %s\n", topic, json.c_str());

  String actuador = valorJson(json, "actuator_type");
  String accion = valorJson(json, "action");
  String duracion = valorJson(json, "duration_seconds");   // "null" si no hay

  if (actuador != "pump") return;   // esta maceta no tiene LED ni otros actuadores

  if (accion == "on") {
    long seg = (duracion == "null" || duracion == "") ? 0 : duracion.toInt();
    bombaOn(seg > 0 ? (unsigned long)seg * 1000UL : BOMBA_DEFECTO_MS);
  } else if (accion == "off") {
    bombaOff();
  }
}

// ---------------- RED ----------------
void conectarWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Conectando a Wi-Fi '%s'...\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
}

bool conectarMqtt() {
  if (mqtt.connected()) return true;
  String clientId = "maceta-" + mac;
  clientId.replace(":", "");
  Serial.print("Conectando a MQTT... ");
  if (mqtt.connect(clientId.c_str(), MQTT_USER, MQTT_PASS)) {
    Serial.println("OK");
    mqtt.subscribe(topicComandos.c_str(), 1);
    return true;
  }
  Serial.printf("falló (rc=%d)\n", mqtt.state());
  return false;
}

// Mantiene la conexión sin bloquear el loop. Sin red => bomba apagada.
void mantenerRed() {
  bool wifiOk = WiFi.status() == WL_CONNECTED;
  bool mqttOk = wifiOk && mqtt.connected();

  if (!mqttOk) {
    if (bombaEncendida) {
      Serial.println("!! Sin conexión: apagando bomba por seguridad");
      bombaOff();
    }
    unsigned long ahora = millis();
    if (ahora - ultimoReintento >= REINTENTO_RED_MS) {
      ultimoReintento = ahora;
      if (!wifiOk) conectarWifi();
      else conectarMqtt();
    }
  }
}

// ---------------- TELEMETRÍA ----------------
void publicarTelemetria() {
  int rawSuelo = leerAnalogico(PIN_SUELO);
  int rawTemt = leerAnalogico(PIN_TEMT);
  int rawLdr = leerAnalogico(PIN_LDR);
  float temp = dht.readTemperature();

  float humedad = aPorcentaje(rawSuelo, SUELO_SECO, SUELO_MOJADO);
  float luz = aPorcentaje(rawTemt, LUZ_OSCURO, LUZ_PLENA);

  Serial.println("--------------------------------");
  Serial.printf("Suelo raw: %d -> %.0f %%\n", rawSuelo, humedad);
  Serial.printf("TEMT6000 raw: %d -> %.0f %%   (LDR raw: %d)\n", rawTemt, luz, rawLdr);
  Serial.printf("Bomba: %s\n", bombaEncendida ? "ENCENDIDA" : "apagada");

  if (isnan(temp)) {
    Serial.println("DHT11: error de lectura, no se publica este ciclo");
    return;
  }
  Serial.printf("Temperatura: %.1f C\n", temp);

  if (!mqtt.connected()) return;
  char payload[96];
  snprintf(payload, sizeof(payload),
           "{\"moisture\":%.1f,\"temperature\":%.1f,\"light\":%.1f}", humedad, temp, luz);
  bool ok = mqtt.publish(topicTelemetria.c_str(), payload);
  Serial.printf(">> %s %s (%s)\n", topicTelemetria.c_str(), payload, ok ? "enviado" : "ERROR");
}

// ---------------- ARDUINO ----------------
void setup() {
  Serial.begin(115200);

  pinMode(PIN_RELE, OUTPUT);
  bombaOff();                         // bomba apagada al iniciar

  analogReadResolution(12);           // 0 - 4095
  analogSetAttenuation(ADC_11db);     // rango ~0 - 3.3 V
  dht.begin();

  WiFi.mode(WIFI_STA);                // necesario para que macAddress() devuelva la MAC real
  mac = WiFi.macAddress();            // formato AA:BB:CC:DD:EE:FF (el que usa la tabla Device)
  topicTelemetria = "usf/telemetria/" + mac;
  topicComandos = "usf/commands/" + mac;
  Serial.println("Maceta inteligente iniciada");
  Serial.printf("MAC (usar como mac_address en Device): %s\n", mac.c_str());

  // TODO producción: validar el certificado con netClient.setCACert(<ISRG Root X1>)
  netClient.setInsecure();
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMensaje);

  conectarWifi();
}

void loop() {
  mantenerRed();
  if (mqtt.connected()) mqtt.loop();

  // Fin del tiempo de riego
  if (bombaEncendida && (long)(millis() - bombaApagarEn) >= 0) bombaOff();

  unsigned long ahora = millis();
  if (ahora - ultimaPublicacion >= INTERVALO_PUBLICACION_MS) {
    ultimaPublicacion = ahora;
    publicarTelemetria();
  }
}
