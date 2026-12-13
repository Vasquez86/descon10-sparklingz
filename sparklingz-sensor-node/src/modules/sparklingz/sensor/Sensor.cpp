#include "configuration.h"
#ifdef SEEED_XIAO_S3
#include "../common/App.h"
#include "../common/UsbHost.h"
#include "Board.h"
namespace sz {
RTC_NOINIT_ATTR static uint32_t memory[(sizeof(Retained) + 3) / 4];
static Retained &rtc = *reinterpret_cast<Retained *>(memory);
struct Pending {
  U boot, first, utc;
  Packet p;
};
struct Item {
  Packet p;
  char path[30];
  U age;
  Tx *tx;
  bool ack;
};
static Item items[28];
static U total, freshCount, report, beginAt, joinToken, waitUntil, pace, step;
static bool registered, done, detailsSent, serviceMode, forcedService;
static U resetChallenge;
static bool monitorMode;
static Tx *monitorTx;
static constexpr char monitorName[] = "SZ-SENZOR-01";
static U now() { return rtc.utc(mono()); }
static U freshGen() {
  U old = nvs.getUInt("gen", 0);
  if (old == UINT32_MAX || !nvs.putUInt("gen", old + 1))
    return 0;
  return old + 1;
}
static void sleepNow() {
  // A connected computer must not lose its service port during a sleep decision.
  if (forcedService || usbHostPresent()) {
    serviceMode = true;
    armed = false;
    config.lora.tx_enabled = false;
    // Timer wakes can still have retained radio GPIO holds; release before
    // proceeding with SPI/radio initialization in the service boot path.
    gpio_deep_sleep_hold_dis();
    gpio_hold_dis(GPIO_NUM_41);
    gpio_hold_dis(GPIO_NUM_42);
    return;
  }
  off();
  auto radio = RadioLibInterface::instance;
  if (radio) {
    if (!radio->canSleep())
      return;
    radio->RadioInterface::disable();
  }
  for (int pin : {41, 42}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, HIGH);
    gpio_hold_en(gpio_num_t(pin));
  }
  gpio_deep_sleep_hold_en();
  rtc.save();
  U t = now(), wake = rtc.nextSample;
  if (registered && rtc.nextReport && rtc.nextReport < wake)
    wake = rtc.nextReport;
  esp_sleep_enable_timer_wakeup(uint64_t(wake > t ? wake - t : 1) * 1000000);
  esp_deep_sleep_start();
}
static void sample() {
  U t = now();
  auto s = measure(rtc.clockBase ? t : 0, rtc.clockBase);
  if (!(s.flags & 8) && s.battery < rtc.cfg.low)
    s.flags |= 16;
  rtc.inhibit = batteryBlocksRadio(s, rtc.cfg.critical);
  // Live text feed retains the latest six measurements only. The normal
  // acknowledged path continues to use its own packet/backlog policy.
  if (monitorMode && rtc.count() == 6) {
    static_assert(per >= 6, "six samples per text report");
    auto &p = rtc.packets[0];
    memmove(p.samples, p.samples + 1, 5 * sizeof(Sample));
    memmove(p.captured, p.captured + 1, 5 * sizeof(p.captured[0]));
    --p.size;
  }
  rtc.append(s, mono());
  rtc.nextSample = next(t, rtc.cfg.epoch, rtc.cfg.sample * (rtc.low ? 2 : 1));
}
static void reschedule() {
  auto &v = rtc.cfg;
  rtc.nextSample = next(now(), v.epoch, v.sample * (rtc.low ? 2 : 1));
  rtc.nextReport =
      next(now(), v.start + v.offset, v.report * (rtc.low ? 2 : 1));
}
static void apply(Config v, bool join) {
  if (!v.valid() || (!join && v.version <= rtc.cfg.version))
    return;
  v.utc = 0;
  if (nvs.putBytes("cfg", &v, sizeof v) != sizeof v)
    return;
  rtc.cfg = v;
  rtc.applied = true;
  target = v.duty;
  registered = true;
  rtc.backoff = 0;
  reschedule();
}
static void sync(U t) {
  if (t >= 1700000000 && t < 4102444800U) {
    rtc.clockBase = t;
    rtc.clockMono = mono();
    reschedule();
  }
}
static void pauseUsbTx() {
  armed = false;
  config.lora.tx_enabled = false;
  if (usbHostPresent()) Serial.println("[USB] Config changed. RESET to apply");
}
static void command(char *line) {
  if (!strncmp(line, "MONITOR ", 8)) {
    B key[32];
    if (parseKey(line + 8, key) && nvs.putBytes("monitor", key, 32) == 32) {
      pauseUsbTx();
      Serial.printf("@SZ MONITOR %s !%08x\n", monitorName, unsigned(me()));
    }
    return;
  }
  if (!strcmp(line, "REGISTRATION")) {
    Serial.printf("@SZ REGISTERED %u PEER %u VERSION %u\n", registered,
                  secret.peer, rtc.cfg.version);
    return;
  }
  if (!strcmp(line, "RESET_CHALLENGE")) {
    resetChallenge = randomId();
    Serial.printf("@SZ CHALLENGE %u\n", resetChallenge);
    return;
  }
  if (!strncmp(line, "RESET_CONFIRM ", 14) && resetChallenge &&
      !digitalRead(USER_BUTTON)) {
    char *end;
    U answer = strtoul(line + 14, &end, 10);
    bool match = answer == resetChallenge && !*end;
    resetChallenge = 0;
    if (match) {
      nvs.remove("cfg");
      nvs.remove("identity");
      nvs.remove("monitor");
      nvs.remove("gain");
      registered = false;
      pauseUsbTx();
      Serial.println("@SZ UNPAIRED");
    }
    return;
  }
  if (!strncmp(line, "CALIBRATE ", 10)) {
    if constexpr (!hasDivider) {
      Serial.println("@SZ BATTERY_DISABLED");
      return;
    }
    char *end;
    U ref = strtoul(line + 10, &end, 10);
    if (*end || ref < 3000 || ref > 4200)
      return;
    auto reading = measure(0, false);
    if (reading.flags & 8)
      return;
    U gain = uint64_t(batteryGain) * ref / reading.mv;
    if (gain >= 900000 && gain <= 1100000 && nvs.putUInt("gain", gain)) {
      batteryGain = gain;
      Serial.printf("@SZ GAIN %u\n", gain);
    }
    return;
  }
  if (!strcmp(line, "MEASURE")) {
    auto s = measure(now(), rtc.clockBase);
    Serial.printf("[SPARKLINGZ][SENSOR] @SZ MEASURE %u %u %d %u %u %u %ld\n",
                  s.cap, s.res, s.temp, s.mv, s.battery, s.flags,
                  s.res < 4095 ? 10000L * s.res / (4095 - s.res) : -1L);
    return;
  }
  if (!strcmp(line, "DUTY")) {
    Serial.print("[SPARKLINGZ][DUTY] ");
    for (auto x : rtc.duty.bins)
      Serial.printf("%u ", x);
    Serial.println();
    return;
  }
  if (!strcmp(line, "BACKLOG")) {
    auto dir = LittleFS.open("/");
    while (auto file = dir.openNextFile())
      if (!strncmp(file.name(), "szb", 3))
        Serial.printf("@SZ %s\n", file.name());
    return;
  }
  if (!strcmp(line, "REPORT") && !monitorMode && registered && loadSecret() &&
      remaining() >= 2000) {
    rtc.urgent = true;
    rtc.nextSample = now();
    sleepNow();
    return;
  }
  if (!strcmp(line, "STATUS")) {
    Serial.printf("@SZ %u %u %u %u\n", me(), rtc.count(), rtc.missed,
                  remaining());
    return;
  }
  char *op = strtok(line, " ");
  if (!op || strcmp(op, "PROVISION"))
    return;
  char *id = strtok(nullptr, " ");
  Secret v{};
  if (!id)
    return;
  v.peer = strtoul(id, nullptr, 10);
  if (v.peer && v.peer != me() && parseKey(strtok(nullptr, " "), v.channel) &&
      parseKey(strtok(nullptr, " "), v.key) && memcmp(v.key, v.channel, 32) &&
      nvs.putBytes("identity", &v, sizeof v) == sizeof v) {
    nvs.remove("cfg");
    nvs.remove("monitor");
    pauseUsbTx();
    Serial.println("@SZ OK");
  }
}
static void collect() {
  rtc.freeze();
  // Keep room for both manifest and data in the bounded transmit slot.
  U room = min(U(28), max(U(1), (rtc.cfg.slot - 3) * 10 / 16));
  total = freshCount = min(room, U(rtc.used));
  for (U i = 0; i < total; i++)
    items[i].p = rtc.packets[i];
  auto dir = LittleFS.open("/");
  if (!dir)
    return;
  while (auto file = dir.openNextFile()) {
    if (strncmp(file.name(), "szb", 3))
      continue;
    char path[30];
    snprintf(path, sizeof path, "/%s", file.name());
    file.close();
    Pending b{};
    if (!readFile(path, b))
      continue;
    if (!b.p.size || b.p.size > per)
      continue;
    U ageAtCommit;
    if (b.boot == rtc.generation)
      ageAtCommit = mono() - b.first;
    else if (!rtc.clockBase && mono() < 86400)
      continue; // Wait for trusted UTC after reset.
    else if (!b.utc || !rtc.clockBase || now() < b.utc)
      ageAtCommit = 86400;
    else
      ageAtCommit = now() - b.utc;
    U cut = 0;
    while (cut < b.p.size &&
           uint64_t(ageAtCommit) + U(b.first - b.p.captured[cut]) >= 86400)
      ++cut;
    if (cut == b.p.size) {
      LittleFS.remove(path);
      continue;
    }
    // Preserve the original record until durable confirmation. Recompute this
    // same suffix on every retry. The top four ID bits encode the cut length.
    U age = ageAtCommit + U(b.first - b.p.captured[cut]);
    if (cut) {
      b.p.id |= cut << 28;
      b.p.size -= cut;
      for (int j = 0; j < b.p.size; j++) {
        b.p.samples[j] = b.p.samples[j + cut];
        b.p.captured[j] = b.p.captured[j + cut];
      }
    }
    U at = freshCount;
    while (at < total && items[at].age >= age)
      at++;
    if (at >= room)
      continue;
    if (total < room)
      ++total;
    for (U j = total - 1; j > at; --j)
      items[j] = items[j - 1];
    auto &it = items[at];
    it = Item{};
    it.age = age;
    it.p = b.p;
    strcpy(it.path, path);
  }
}
static void finish() {
  U kept = 0;
  for (U i = 0; i < total; i++) {
    auto &it = items[i];
    bool sent = it.tx && (it.tx->state == 3 || it.tx->state == 4);
    if (*it.path) {
      if (sent && it.ack)
        LittleFS.remove(it.path);
      continue;
    }
    bool stored = false;
    if (sent && !it.ack) {
      char path[30];
      snprintf(path, sizeof path, "/szb%08x%08x", it.p.gen, it.p.id);
      Pending b{rtc.generation, mono(), rtc.clockBase ? now() : 0, it.p};
      stored = commit(path, b);
    }
    if (settle(sent, it.ack, stored) == Destination::Rtc)
      rtc.packets[kept++] = it.p;
  }
  if (total) {
    for (U i = freshCount; i < rtc.used; i++)
      rtc.packets[kept++] = rtc.packets[i];
    rtc.used = kept;
  }
  done = true;
}
ProcessMessage Link::handleReceived(const meshtastic_MeshPacket &mp) {
  auto &b = mp.decoded.payload;
  Frame f;
  if (monitorMode || !armed || done || mono() >= waitUntil || mp.from != secret.peer ||
      (mp.to != me() && mp.to != 0xffffffff) ||
      !f.open(b.bytes, b.size, secret.key, mp.from, me()))
    return ProcessMessage::CONTINUE;
  Type type = Type(f.data[1]);
  if (type == TIME_SYNC && registered && report) {
    U g = f.get(), r = f.get(), t = f.get();
    if (f.done() && g == rtc.generation && r == report && t > rtc.clockBase)
      sync(t);
    return ProcessMessage::STOP;
  }
  if (type == JOIN_ACCEPT && !registered && joinToken) {
    U node = f.get(), nonce = f.get();
    auto v = f.readConfig();
    if (f.done() && node == me() && nonce == joinToken) {
      apply(v, true);
      if (registered) {
        sync(v.utc);
        done = true;
      }
    }
  }
  if ((type == ACK_CONFIG || type == BROADCAST_ACK_CONFIG) && registered) {
    B mask = f.get(1);
    Receipt a{};
    a.who.read(f);
    if (f.get() != rtc.generation)
      return ProcessMessage::STOP;
    if (mask & 1) {
      a.status = f.get(1);
      a.bits = f.get(1);
    }
    Config v;
    if (mask & 2) {
      v = f.readConfig();
      if (!v.valid() && f.pos == f.n - ((mask & 4) ? 4 : 0)) {
        f.ok = true;
        mask &= ~2;
      }
    }
    U utc = mask & 4 ? f.get() : 0;
    if (!f.done() || mask > 7 || !mask ||
        ((mask & 1) && (a.status > NONE_RECEIVED || a.bits > 1)))
      return ProcessMessage::STOP;
    for (U i = 0; i < total; i++) {
      auto &it = items[i];
      auto &p = it.p;
      Identity id{me(), p.gen, report, p.batch, p.id};
      if (!a.who.matches(id) || !it.tx || it.tx->state < 3 || it.tx->state > 4)
        continue;
      if (it.ack)
        continue;
      if ((mask & 1) && a.confirms(id))
        it.ack = true;
      if (mask & 2)
        apply(v, false);
      if ((mask & 4) && utc > rtc.clockBase)
        sync(utc);
    }
  }
  return ProcessMessage::STOP;
}
// In text mode at most one bounded packet is admitted per minute.
// A cold restart always starts a fresh full minute before the first TX.
static void monitorSchedule(bool cold) {
  const U start = cold ? mono() : rtc.cfg.start;
  rtc.cfg = Config{};
  rtc.cfg.start = rtc.cfg.epoch = start;
  if (cold) {
    rtc.nextSample = start + rtc.cfg.sample;
    rtc.nextReport = start + rtc.cfg.report;
    rtc.duty.unlock = rtc.nextReport;
  }
}
static void boot() {
  off();
  pinMode(USER_BUTTON, INPUT_PULLUP);
  forcedService = !digitalRead(USER_BUTTON);
  serviceMode = forcedService;
  // Allow enumeration on reset without delaying timer wakes.
  if (!serviceMode && esp_sleep_get_wakeup_cause() != ESP_SLEEP_WAKEUP_TIMER) {
    delay(20); // Let the USB bus status settle before choosing service mode.
    const uint32_t start = millis();
    while (!usbHostPresent() && millis() - start < 8000) delay(20);
    serviceMode = usbHostPresent();
  }
  if (!nvs.begin("sparkling", false)) {
    // Preserve any valid retained samples; do not attempt to provision or TX.
    if (!rtc.valid()) {
      rtc = Retained{};
      rtc.magic = 0x535a0001;
      rtc.duty.reset(mono());
    }
    budget = &rtc.duty;
    armed = false;
    registered = false;
    forcedService = serviceMode = true;
    gpio_deep_sleep_hold_dis();
    gpio_hold_dis(GPIO_NUM_41);
    gpio_hold_dis(GPIO_NUM_42);
    LOG_ERROR("[SPARKLINGZ][BOOT] NVS OPEN FAILED; service only");
    return;
  }
  if (usbHostPresent())
    Serial.println("[SPARKLINGZ][BOOT] NVS OK");
  if constexpr (hasDivider) batteryGain = nvs.getUInt("gain", 1000000);
  const bool cold = esp_sleep_get_wakeup_cause() != ESP_SLEEP_WAKEUP_TIMER || !rtc.valid();
  if (cold) {
    rtc = Retained{};
    rtc.magic = 0x535a0001;
    rtc.generation = freshGen();
    rtc.duty.reset(mono());
    if (nvs.getBytesLength("cfg") == sizeof(Config))
      nvs.getBytes("cfg", &rtc.cfg, sizeof(Config));
    if (!rtc.cfg.valid()) {
      nvs.remove("cfg");
      rtc.cfg = Config{};
    }
  }
  if constexpr (!hasDivider) {
    rtc.low = false;
    rtc.inhibit = false;
  }
  budget = &rtc.duty;
  target = rtc.cfg.duty;
  registered = nvs.getBytesLength("cfg") == sizeof(Config) && rtc.cfg.valid();
  monitorMode = nvs.getBytesLength("monitor") == 32 &&
                nvs.getBytes("monitor", secret.channel, 32) == 32;
  if (monitorMode) {
    monitorSchedule(cold);
    textOnly = true;
    target = rtc.cfg.duty;
    registered = true; // No application-level JOIN on a vanilla receiver.
  }
  armed = (monitorMode || loadSecret()) && (!serviceMode || (monitorMode && !forcedService)) && rtc.generation;
  if (serviceMode) {
    gpio_deep_sleep_hold_dis();
    gpio_hold_dis(GPIO_NUM_41);
    gpio_hold_dis(GPIO_NUM_42);
    return;
  }
  if (!rtc.generation) {
    rtc.nextSample = now() + 60;
    sleepNow();
    return;
  }

  if (now() >= rtc.nextSample) {
    sample();
  }
  bool due = registered ? (now() >= rtc.nextReport || (!monitorMode && rtc.urgent))
                        : mono() >= rtc.joinAfter;
  if (!rtc.used) {
    if (now() >= rtc.nextReport)
      reschedule();
    sleepNow();
    return;
  }
  auto &p = rtc.packets[rtc.used - 1];
  auto &s = p.samples[p.size - 1];
  if (rtc.inhibit || !armed || !due || remaining() < 2000 ||
      batteryBlocksRadio(s, rtc.cfg.critical)) {
    if (now() >= rtc.nextReport)
      rtc.nextReport =
          next(now(), rtc.cfg.start + rtc.cfg.offset, rtc.cfg.report);
    sleepNow();
    return;
  }
  gpio_deep_sleep_hold_dis();
  gpio_hold_dis(GPIO_NUM_41);
  gpio_hold_dis(GPIO_NUM_42);
  if (registered && !rtc.urgent && rtc.nextReport &&
      now() >= rtc.nextReport + rtc.cfg.slot - 3) {
    reschedule();
    sleepNow();
    return;
  }
  U delaySec = (!registered || rtc.urgent) ? 1 + esp_random() % 5 : 0;
  beginAt = mono() + delaySec;
  deadline = beginAt + rtc.cfg.slot;
  if (registered && !rtc.urgent && rtc.nextReport && now() > rtc.nextReport)
    deadline -= now() - rtc.nextReport;
  waitUntil = deadline + rtc.cfg.window;
  if (registered) {
    report = ++rtc.reportCounter;
    rtc.urgent = false;
    reschedule();
  } else {
    joinToken = randomId();
    rtc.backoff = rtc.backoff ? min(U(3600), rtc.backoff * 2) : 60;
    rtc.joinAfter = mono() + rtc.backoff + esp_random() % rtc.backoff;
  }
}
static void monitorTick();
static void usbMonitorTick() {
  const U t = mono();
  if (monitorTx) {
    // Recycle only after the radio has completed or the slot has expired.
    portENTER_CRITICAL(&mux);
    B state = monitorTx->state;
    bool expired = t >= deadline;
    if (state >= 4 || expired) {
      monitorTx->state = 0;
      monitorTx = nullptr;
    }
    portEXIT_CRITICAL(&mux);
    if (!monitorTx)
      Serial.printf("[TX] #%u %s\n", unsigned(report),
                    state == 4 ? "radio complete" : state == 5 ? "blocked or failed" : "timeout");
  }
  if (now() >= rtc.nextSample) {
    sample();
    const auto &p = rtc.packets[0];
    if (p.size) {
      const auto &s = p.samples[p.size - 1];
      Serial.printf("[SAMPLE] #%u CAP=%u RES=%u TEMP_centi=%d flags=%u lock_s=%u\n",
                    unsigned(s.id), s.cap, s.res, s.temp, s.flags,
                    unsigned(t < rtc.duty.unlock ? rtc.duty.unlock - t : 0));
    }
  }
  if (monitorTx || now() < rtc.nextReport) return;
  rtc.nextReport = next(now(), rtc.cfg.start, rtc.cfg.report);
  if (!rtc.used || rtc.inhibit || remaining() < 2000) {
    Serial.println("[TX] waiting for duty budget, battery or samples");
    return;
  }
  report = ++rtc.reportCounter;
  beginAt = mono();
  deadline = beginAt + rtc.cfg.slot;
  monitorTick();
  Serial.printf("[TX] #%u %s samples=%u\n", unsigned(report),
                monitorTx ? "queued" : "queue failed", unsigned(rtc.count()));
}
static void monitorTick() {
  if (mono() >= deadline || rtc.inhibit ||
      (monitorTx && monitorTx->state >= 4)) {
    sleepNow();
    return;
  }
  if (monitorTx || mono() < beginAt)
    return;
  char line[limit + 1];
  int pos = snprintf(line, sizeof line, "%s #%u", monitorName, unsigned(report));
  const auto &packet = rtc.packets[0];
  for (int i = 0; i < packet.size; ++i) {
    const auto &s = packet.samples[i];
    if (pos < 0 || size_t(pos) >= sizeof line)
      return;
    int n = snprintf(line + pos, sizeof line - pos, " %u,%u,%d,%u",
                     s.cap, s.res, s.temp, s.flags);
    if (n < 0 || size_t(n) >= sizeof line - pos)
      return;
    pos += n;
  }
  monitorTx = linker->text(line);
}
static void tick() {
  if (serviceMode) {
    usb();
    static uint32_t lastHost = millis();
    if (usbHostPresent()) lastHost = millis();
    if (monitorMode && armed && !forcedService) {
      usbMonitorTick();
    } else {
      static uint32_t lastInfo;
      if (millis() - lastInfo >= 10000) {
        lastInfo = millis();
        Serial.printf("[USB] service only monitor=%u forced=%u armed=%u\n",
                      monitorMode, forcedService, armed);
      }
    }
    if (!forcedService && millis() - lastHost > 300000) {
      reschedule();
      sleepNow();
    }
    return;
  }
  if (done) {
    sleepNow();
    return;
  }
  if (now() >= rtc.nextSample)
    sample();
  if (monitorMode) {
    monitorTick();
    return;
  }
  if (rtc.inhibit) {
    deadline = mono();
    finish();
    return;
  }
  if (mono() < beginAt)
    return;
  if (!step && registered && !total)
    collect();
  if (mono() >= waitUntil) {
    finish();
    return;
  }
  if (step > total * 2 && registered) {
    bool all = true;
    for (U i = 0; i < total; i++)
      all &= items[i].ack;
    if (all)
      finish();
    return;
  }
  if (mono() >= deadline || int32_t(millis() - pace) < 0)
    return;
  Frame f;
  if (!registered) {
    if (step)
      return;
    f.begin(JOIN_REQUEST);
    uint64_t mac = ESP.getEfuseMac();
    f.put(mac);
    f.put(mac >> 32);
    f.put(me());
    f.put(0x020717);
    f.put(7, 1);
    f.put(groups * per, 2);
    f.put(rtc.packets[0].samples[0].battery, 1);
    f.put(joinToken);
  } else if (step < total) {
    auto &p = items[step].p;
    f.begin(REPORT_MANIFEST);
    Identity{me(), p.gen, report, p.batch, p.id}.write(f);
    f.put(rtc.generation);
    f.put(step, 2);
    f.put(total, 2);
    f.put(freshCount, 2);
    f.put(total - freshCount, 2);
  } else if (step == total && !detailsSent) {
    f.begin(!rtc.clockBase ? CONFIG_REQUEST
            : rtc.low      ? LOW_BATTERY_ALERT
            : rtc.applied  ? CONFIG_APPLIED
                           : STATUS);
    f.put(rtc.generation);
    f.put(report);
    f.put(rtc.cfg.version);
    f.put(rtc.missed);
    auto &p = rtc.packets[rtc.used - 1];
    auto &latest = p.samples[p.size - 1];
    f.put(latest.mv, 2);
    f.put(latest.battery, 1);
    detailsSent = linker->send(f, secret.peer, secret.key) != nullptr;
    if (detailsSent)
      rtc.applied = false;
    pace = millis() + 700;
    return;
  } else if (step < 2 * total)
    items[step - total].p.encode(f);
  else if (step == 2 * total) {
    f.begin(REPORT_END);
    f.put(report);
    f.put(rtc.generation);
    f.put(total, 2);
  } else
    return;
  auto t = linker->send(f, secret.peer, secret.key);
  if (registered && step >= total && step < total * 2)
    items[step - total].tx = t;
  step++;
  pace = millis() + 700;
}
} // namespace sz
void szBoot() { sz::boot(); }
void szTick() { sz::tick(); }
#endif
