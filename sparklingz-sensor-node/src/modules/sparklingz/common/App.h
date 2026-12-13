#pragma once
#include "FSCommon.h"
#include "State.h"
#include "configuration.h"
#include "mesh/Channels.h"
#include "mesh/MeshRadio.h"
#include "mesh/MeshService.h"
#include "mesh/NodeDB.h"
#include "mesh/RadioLibInterface.h"
#include "mesh/SinglePortModule.h"
#include "modules/RoutingModule.h"
#include "modules/StatusLEDModule.h"
#include <Preferences.h>
#include <soc/esp32s3/rtc.h>
namespace sz {
static_assert(meshtastic_PortNum_PRIVATE_APP == 256, "private port mismatch");
static_assert(sizeof(meshtastic_Data_payload_t::bytes) >= limit,
              "protobuf payload too small");
static_assert(limit + 6 + MESHTASTIC_HEADER_LENGTH + MESHTASTIC_PKC_OVERHEAD <=
                  MAX_LORA_PAYLOAD_LEN,
              "LoRa payload");

inline U mono() { return esp_rtc_get_time_us() / 1000000ULL; }
inline U randomId() {
  U v = esp_random();
  return v ? v : 1;
}
inline U me() { return nodeDB->getNodeNum(); }
struct Secret {
  B channel[32];
  B key[32];
  U peer;
};
static Preferences nvs;
static Secret secret{};
static bool armed = false;
static bool textOnly = false;
static U deadline = 0;
static Duty *budget;
static U target = 50;
struct Tx {
  U mesh, queued;
  volatile B state;
};
static Tx tx[64];
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static U remaining() {
  portENTER_CRITICAL(&mux);
  U val = budget->available(mono(), target);
  portEXIT_CRITICAL(&mux);
  return val;
}
static Tx *findTx(U id) {
  for (auto &t : tx)
    if (t.mesh == id && id)
      return &t;
  return nullptr;
}
static bool reserve(U id, U ms) {
  portENTER_CRITICAL(&mux);
  auto t = findTx(id);
  bool ok = armed && t && t->state == 1 &&
            (!textOnly || ms <= 2000) &&
            (!deadline || mono() + 1 + (ms + 999) / 1000 < deadline) &&
            budget->take(mono(), ms, target);
  if (t && t->state == 1)
    t->state = ok ? 2 : 5;
  portEXIT_CRITICAL(&mux);
  return ok;
}
static void notify(U id, B state) {
  portENTER_CRITICAL(&mux);
  auto t = findTx(id);
  if (t)
    t->state = state;
  portEXIT_CRITICAL(&mux);
}
class Link : public SinglePortModule {
public:
  Link() : SinglePortModule("sparklingz", meshtastic_PortNum_PRIVATE_APP) {}
  Tx *send(Frame &f, U dest, const B *key, bool broadcast = false) {
    if (!armed || !f.seal(key, me(), dest))
      return nullptr;
    auto p = allocDataPacket();
    if (!p)
      return nullptr;
    return enqueue(p, broadcast ? 0xffffffff : dest, f.data, f.n);
  }
  Tx *text(const char *line) {
    if (!armed || strlen(line) > limit)
      return nullptr;
    auto p = allocDataPacket();
    if (!p)
      return nullptr;
    p->decoded.portnum = meshtastic_PortNum_TEXT_MESSAGE_APP;
    return enqueue(p, 0xffffffff, reinterpret_cast<const B *>(line), strlen(line));
  }
  Tx *enqueue(meshtastic_MeshPacket *p, U dest, const B *data, size_t size) {
    p->to = dest;
    p->channel = channels.getPrimaryIndex();
    p->want_ack = false;
    p->hop_limit = 0;
    p->decoded.payload.size = size;
    memcpy(p->decoded.payload.bytes, data, size);
    Tx *slot = nullptr;
    portENTER_CRITICAL(&mux);
    for (auto &t : tx)
      if (!t.state) {
        t.mesh = p->id;
        t.queued = mono();
        t.state = 1;
        slot = &t;
        break;
      }
    portEXIT_CRITICAL(&mux);
    if (!slot) {
      packetPool.release(p);
      return nullptr;
    }
    service->sendToMesh(p);
    return slot;
  }
  ProcessMessage handleReceived(const meshtastic_MeshPacket &mp) override;
};
static Link *linker;
inline bool parseKey(const char *s, B *out) {
  if (!s || strlen(s) != 64)
    return false;
  int bits = 0;
  for (int i = 0; i < 32; i++) {
    if (!isxdigit(s[2 * i]) || !isxdigit(s[2 * i + 1]))
      return false;
    char b[3] = {s[i * 2], s[i * 2 + 1], 0};
    out[i] = strtoul(b, nullptr, 16);
    bits |= out[i];
  }
  return bits;
}
static bool loadSecret() {
  return nvs.getBytesLength("identity") == sizeof(secret) &&
         nvs.getBytes("identity", &secret, sizeof secret) == sizeof secret;
}
static void setupNetwork() {
  config.lora.region = meshtastic_Config_LoRaConfig_RegionCode_EU_868;
  config.lora.use_preset = true;
  config.lora.modem_preset =
      meshtastic_Config_LoRaConfig_ModemPreset_MEDIUM_FAST;
  config.lora.override_duty_cycle = false;
  config.lora.tx_enabled = armed;
  config.lora.hop_limit = 0;
  config.lora.channel_num = 0;
  config.lora.override_frequency = 0;
  config.power.is_power_saving = false;
  config.bluetooth.enabled = false;
  config.network.wifi_enabled = false;
  if (armed) {
    auto &ch = channels.getByIndex(channels.getPrimaryIndex());
    ch.settings.psk.size = 32;
    memcpy(ch.settings.psk.bytes, secret.channel, 32);
    strcpy(ch.settings.name, "Sparklingz");
    channels.onConfigChanged();
  }
  initRegion();
}
template <class T> bool readFile(const char *name, T &v) {
  auto file = LittleFS.open(name, "r");
  U sum = 0;
  return file && file.size() == sizeof(v) + 4 &&
         file.read((B *)&v, sizeof v) == sizeof v &&
         file.read((B *)&sum, 4) == 4 && sum == crc(&v, sizeof v);
}
template <class T> bool commit(const char *name, const T &v) {
  if (LittleFS.exists(name))
    return false;
  const char *temp = "/sz.tmp";
  auto file = LittleFS.open(temp, "w");
  if (!file)
    return false;
  U sum = crc(&v, sizeof v);
  bool ok = file.write((const B *)&v, sizeof v) == sizeof v &&
            file.write((B *)&sum, 4) == 4;
  file.flush();
  file.close();
  T copy{};
  return ok && readFile(temp, copy) && !memcmp(&copy, &v, sizeof v) &&
         LittleFS.rename(temp, name) && readFile(name, copy) &&
         !memcmp(&copy, &v, sizeof v);
}
static void command(char *line);
static void usb() {
  static char line[256];
  static size_t n;
  static bool excess;
  for (int i = 0; i < 256 && Serial.available(); i++) {
    char ch = Serial.read();
    if (ch == '\n') {
      line[n] = 0;
      if (!excess && n && line[0] == '!')
        command(line + 1);
      memset(line, 0, sizeof line);
      n = 0;
      excess = false;
    } else if (ch != '\r') {
      if (n < sizeof line - 1 && ch)
        line[n++] = ch;
      else
        excess = true;
    }
  }
}
} // namespace sz
bool szReserve(uint32_t id, uint32_t ms) { return sz::reserve(id, ms); }
void szNotify(uint32_t id, uint8_t state) { sz::notify(id, state); }
void szNetwork() { sz::setupNetwork(); }
void szModule() {
  statusLEDModule = new StatusLEDModule();
  sz::linker = new sz::Link();
  routingModule = new RoutingModule();
}
