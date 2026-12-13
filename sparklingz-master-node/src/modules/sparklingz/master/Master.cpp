#include "configuration.h"
#ifdef SEEED_XIAO_S3
#include "../common/App.h"
namespace sz {
struct Node {
  U applied, missed, lastGen, lastReport, id, fw, seen, success, received,
      duplicates, packets, missing, join;
  B key[32];
  Config cfg;
  W mv;
  B battery;
  bool joined, individual;
};
struct Plan {
  U report, expected, got, entries;
  Identity ids[28];
};
static Node nodes[32];
static Plan plans[32];
static Duty masterDuty;
static U utc, base, commission;
static U now() { return utc ? utc + mono() - base : 0; }
static int findNode(U id) {
  for (int i = 0; i < 32; i++)
    if (nodes[i].id == id)
      return i;
  return -1;
}
static void keyName(int i, char *k) { snprintf(k, 12, "node%d", i); }
static bool saveNode(int i, const Node &v) {
  char k[12];
  keyName(i, k);
  if (nvs.putBytes(k, &v, sizeof v) != sizeof v)
    return false;
  nodes[i] = v;
  return true;
}
struct Row {
  U node, gen, packet, time;
  Sample sample;
  int rssi;
  float snr;
};
static void pathFor(char *path, U node, U gen, U id) {
  snprintf(path, 32, "/szj%08x%08x%08x", node, gen, id);
}
// Keep compact sample receipts after the host has taken custody.
struct Exported {
  U stamp;
  B bits[32];
};
static bool exported(U node, U gen, U sample, bool mark) {
  char path[32];
  pathFor(path, node, gen, sample / 256);
  path[3] = 'h';
  Exported set{};
  if (LittleFS.exists(path) && !readFile(path, set))
    return false;
  B &v = set.bits[(sample % 256) / 8];
  B mask = 1U << (sample % 8);
  if (v & mask)
    return true;
  if (!mark)
    return false;
  v |= mask;
  set.stamp = now();
  const char *pending = "/sz.update";
  if (LittleFS.exists(pending) && !LittleFS.remove(pending))
    return false;
  return commit(pending, set) && LittleFS.rename(pending, path) &&
         readFile(path, set) && (v & mask);
}
static bool store(Node &v, Packet &p, const meshtastic_MeshPacket &mp) {
  for (int i = 0; i < p.size; i++) {
    auto &s = p.samples[i];
    if (exported(v.id, p.gen, s.id, false)) {
      v.duplicates++;
      continue;
    }
    char path[32];
    pathFor(path, v.id, p.gen, s.id);
    Row row{v.id, p.gen, p.id, now(), s, mp.rx_rssi, mp.rx_snr}, prior{};
    if (LittleFS.exists(path)) {
      if (!readFile(path, prior) ||
          (prior.packet & 0x0fffffff) != (p.id & 0x0fffffff))
        return false;
      Frame a, b;
      a.write(prior.sample);
      b.write(s);
      if (memcmp(a.data, b.data, width))
        return false;
      v.duplicates++;
      continue;
    }
    if (LittleFS.totalBytes() < LittleFS.usedBytes() + 32768 ||
        !commit(path, row))
      return false;
    v.received++;
  }
  v.mv = p.samples[p.size - 1].mv;
  v.battery = p.samples[p.size - 1].battery;
  return true;
}
static void reply(Node &v, Identity id, bool accepted) {
  Frame f;
  f.begin(accepted ? BROADCAST_ACK_CONFIG : ACK_CONFIG);
  f.put(utc ? 7 : 3, 1);
  id.write(f);
  f.put(v.lastGen);
  f.put(accepted ? ALL_RECEIVED : NONE_RECEIVED, 1);
  f.put(accepted, 1);
  f.writeConfig(v.cfg);
  if (utc)
    f.put(now());
  linker->send(f, v.id, v.key, accepted);
}
ProcessMessage Link::handleReceived(const meshtastic_MeshPacket &mp) {
  int i = findNode(mp.from);
  if (i < 0 || !armed || mp.to != me())
    return ProcessMessage::CONTINUE;
  auto &v = nodes[i];
  auto &plan = plans[i];
  Frame f;
  auto &b = mp.decoded.payload;
  if (!f.open(b.bytes, b.size, v.key, v.id, me()))
    return ProcessMessage::STOP;
  Type type = Type(f.data[1]);
  if (type == JOIN_REQUEST) {
    f.get();
    f.get();
    U id = f.get(), fw = f.get(), caps = f.get(1), capacity = f.get(2),
      battery = f.get(1), nonce = f.get();
    if (!f.done() || !nonce || nonce == v.join || !utc || id != v.id ||
        caps != 7 || capacity < 180 || battery > 100 ||
        (!v.joined && mono() >= commission))
      return ProcessMessage::STOP;
    Node fresh = v;
    fresh.fw = fw;
    fresh.battery = battery;
    fresh.seen = now();
    fresh.joined = true;
    fresh.join = nonce;
    if (!saveNode(i, fresh))
      return ProcessMessage::STOP;
    Frame a;
    a.begin(JOIN_ACCEPT);
    a.put(id);
    a.put(nonce);
    Config cfg = v.cfg;
    cfg.utc = now();
    a.writeConfig(cfg);
    send(a, id, v.key);
  } else if (v.joined && type == REPORT_MANIFEST) {
    Identity id;
    id.read(f);
    U generation = f.get();
    U index = f.get(2), count = f.get(2), fresh = f.get(2), old = f.get(2);
    if (f.done() && id.node == v.id && id.report && id.gen && id.batch &&
        id.packet && index < count && count <= 28 && fresh + old == count) {
      if (!generation || generation < v.lastGen ||
          (generation == v.lastGen && id.report < v.lastReport))
        return ProcessMessage::STOP;
      if (generation != v.lastGen || id.report != v.lastReport) {
        Node next = v;
        next.lastGen = generation;
        next.lastReport = id.report;
        if (!saveNode(i, next))
          return ProcessMessage::STOP;
        plan = Plan{};
        plan.report = id.report;
        plan.expected = count;
      }
      if (plan.report == id.report && count == plan.expected &&
          (!(plan.entries & (1U << index)) || plan.ids[index].matches(id))) {
        plan.ids[index] = id;
        plan.entries |= 1U << index;
      }
    }
  } else if (v.joined &&
             (type == STATUS || type == CONFIG_REQUEST ||
              type == LOW_BATTERY_ALERT || type == CONFIG_APPLIED)) {
    U gen = f.get(), r = f.get(), ver = f.get(), missed = f.get(),
      mv = f.get(2), pct = f.get(1);
    if (f.done() && gen == v.lastGen && r && r == plan.report && pct <= 100 &&
        ver <= v.cfg.version) {
      v.missed = missed;
      v.applied = ver;
      v.mv = mv;
      v.battery = pct;
      v.seen = now();
      if (type == CONFIG_REQUEST && utc) {
        Frame a;
        a.begin(TIME_SYNC);
        a.put(gen);
        a.put(r);
        a.put(now());
        send(a, v.id, v.key);
      }
    }
  } else if (v.joined && type == SENSOR_DATA) {
    Packet p{};
    if (!p.decode(f))
      return ProcessMessage::STOP;
    for (U j = 0; j < plan.expected; j++) {
      Identity id{v.id, p.gen, plan.report, p.batch, p.id};
      if (!(plan.entries & (1U << j)) || !plan.ids[j].matches(id))
        continue;
      v.seen = now();
      bool ok = store(v, p, mp);
      if (ok && !(plan.got & (1U << j))) {
        v.packets++;
        plan.got |= 1U << j;
      }
      reply(v, id, ok);
      break;
    }
  } else if (v.joined && type == REPORT_END) {
    U report = f.get(), generation = f.get(), count = f.get(2);
    if (f.done() && generation == v.lastGen && report &&
        report == plan.report && count == plan.expected) {
      v.missing = count - __builtin_popcount(plan.got);
      if (!v.missing)
        v.success = now();
      saveNode(i, v);
      plan = Plan{};
    }
  }
  return ProcessMessage::STOP;
}
static bool number(U &v) {
  char *s = strtok(nullptr, " ");
  if (!s || !isdigit(*s))
    return false;
  char *end;
  uint64_t x = strtoull(s, &end, 10);
  if (*end || x > UINT32_MAX)
    return false;
  v = x;
  return true;
}
// Reserve one ACK per data packet plus time/control margin at the configured
// preset.
static bool fits(int index, const Node &candidate) {
  auto radio = RadioLibInterface::instance;
  if (!radio)
    return false;
  U ackTime = radio->getPacketTime(U(125)) + 2,
    dataTime = radio->getPacketTime(U(230)) + 2;
  uint64_t load = 0;
  for (int j = 0; j < 32; j++) {
    const Node &n = j == index ? candidate : nodes[j];
    if (!n.id)
      continue;
    const auto &c = n.cfg;
    if (!c.valid())
      return false;
    U samples = (c.report + c.sample - 1) / c.sample,
      packets = (samples + per - 1) / per;
    if ((packets * 2 + 2) * max(U(700), dataTime + 200) + 2000 > c.slot * 1000)
      return false;
    load +=
        uint64_t(packets + 1) * ackTime * ((3600 + c.report - 1) / c.report);
  }
  return load <= 180000;
}
static bool handle(char *op) {
  U id = 0, g = 0, s = 0;
  if (!strcmp(op, "GET_PROTOCOL_VERSION")) {
    Serial.println("@SZ VERSION 1");
    return true;
  }
  if (!strcmp(op, "GET_MASTER_STATUS")) {
    Serial.printf("@SZ STATUS %u %u %u %u %u\n", me(), now(), armed,
                  LittleFS.usedBytes(), LittleFS.totalBytes());
    return true;
  }
  if (!strcmp(op, "GET_DUTY_CYCLE")) {
    Serial.printf("@SZ AVAILABLE %u\n", remaining());
    return true;
  }
  if (!strcmp(op, "SET_MASTER_TIME")) {
    if (!number(id) || id < 1700000000 || id > 4102444800U)
      return false;
    utc = id;
    base = mono();
    return true;
  }
  if (!strcmp(op, "ENABLE_COMMISSIONING")) {
    commission = mono() + 4500;
    return true;
  }
  if (!strcmp(op, "DISABLE_COMMISSIONING")) {
    commission = 0;
    return true;
  }
  if (!strcmp(op, "PROVISION")) {
    Secret v{};
    if (armed || !parseKey(strtok(nullptr, " "), v.channel))
      return false;
    return nvs.putBytes("identity", &v, sizeof v) == sizeof v;
  }
  if (!strcmp(op, "GET_PENDING_SAMPLES")) {
    auto dir = LittleFS.open("/");
    if (!dir)
      return false;
    while (auto file = dir.openNextFile()) {
      if (strncmp(file.name(), "szj", 3))
        continue;
      char name[32];
      snprintf(name, sizeof name, "/%s", file.name());
      file.close();
      Row r{};
      if (!readFile(name, r))
        return false;
      auto &v = r.sample;
      Serial.printf("@SZ SAMPLE %u %u %u %u %u %u %d %u %u %u %d %.2f %u\n",
                    r.node, r.gen, v.id, v.time, v.cap, v.res, v.temp, v.mv,
                    v.battery, v.flags, r.rssi, r.snr, r.time);
    }
    return true;
  }
  if (!strcmp(op, "ACK_HOST_STORAGE")) {
    if (!number(id) || !number(g) || !number(s))
      return false;
    char path[32];
    pathFor(path, id, g, s);
    Row row{};
    return readFile(path, row) && row.node == id && row.gen == g &&
           row.sample.id == s && exported(id, g, s, true) &&
           LittleFS.remove(path);
  }
  if (!strcmp(op, "GET_NODES")) {
    for (auto &v : nodes)
      if (v.id)
        Serial.printf("@SZ NODE %u %u %u %u %u %u %u %u %u %u %u %u\n", v.id,
                      v.joined, v.fw, v.seen, v.success, v.received,
                      v.duplicates, v.packets, v.missing, v.mv, v.battery,
                      v.cfg.version);
    return true;
  }
  bool global = !strcmp(op, "SET_GLOBAL_CONFIG");
  if (!global && (!number(id) || !id || id == me()))
    return false;
  int i = findNode(id);
  if (!strcmp(op, "ADD_NODE")) {
    if (i >= 0 || !armed || mono() >= commission)
      return false;
    i = findNode(0);
    if (i < 0)
      return false;
    Node v{};
    v.id = id;
    v.cfg.offset = 5 + 25 * i;
    if (!parseKey(strtok(nullptr, " "), v.key) ||
        !memcmp(v.key, secret.channel, 32))
      return false;
    for (auto &entry : nodes)
      if (entry.id && !memcmp(entry.key, v.key, 32))
        return false;
    return fits(i, v) && saveNode(i, v);
  }
  if (i < 0 && !global)
    return false;
  if (!strcmp(op, "GET_NODE_CONFIG")) {
    auto &v = nodes[i].cfg;
    Serial.printf("@SZ CONFIG %u %u %u %u %u %u %u %u %u %u %u %u\n", id,
                  v.version, v.epoch, v.sample, v.start, v.report, v.offset,
                  v.slot, v.window, v.low, v.critical, v.duty);
    return true;
  }
  if (global || !strcmp(op, "SET_NODE_CONFIG")) {
    U low, mv, duty, window;
    if (!number(s) || !number(g) || !number(window) || !number(low) ||
        !number(mv) || !number(duty) || window < 60 || window > 300 ||
        low > 100 || mv > 4200 || duty > 50 || g < 900 || g % 900)
      return false;
    for (int j = 0; j < 32; j++) {
      auto v = nodes[j];
      if (!v.id || (global ? v.individual : i != j))
        continue;
      auto &c = v.cfg;
      c.version++;
      c.sample = s;
      c.report = g;
      c.window = window;
      c.low = low;
      c.critical = mv;
      c.duty = duty;
      v.individual = !global;
      if (!c.valid() || (g + s - 1) / s > 90 || !fits(j, v) || !saveNode(j, v))
        return false;
    }
    return true;
  }
  return false;
}
static void command(char *line) {
  char *op = strtok(line, " ");
  Serial.println(op && handle(op) ? "@SZ OK" : "@SZ ERROR");
}
static void boot() {
  budget = &masterDuty;
  budget->reset(mono());
  if (!nvs.begin("sparkling", false)) {
    armed = false;
    LOG_ERROR("[SPARKLINGZ][BOOT] NVS OPEN FAILED; radio TX disabled");
    return;
  }
  armed = loadSecret();
  LOG_INFO("[SPARKLINGZ][BOOT] NVS OK");
  for (int i = 0; i < 32; i++) {
    char k[12];
    keyName(i, k);
    if (nvs.getBytesLength(k) == sizeof(Node))
      nvs.getBytes(k, &nodes[i], sizeof(Node));
  }
}
} // namespace sz
void szBoot() { sz::boot(); }
void szTick() {
  sz::usb();
  portENTER_CRITICAL(&sz::mux);
  for (auto &t : sz::tx)
    if (t.state >= 4 || (t.state == 1 && sz::mono() - t.queued > 90))
      t.state = 0;
  portEXIT_CRITICAL(&sz::mux);
}
#endif
