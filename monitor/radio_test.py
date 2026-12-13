"""Direct local Meshtastic admin diagnostics, without printing keys."""
import argparse
from queue import Queue, Empty
import time

from meshtastic.protobuf import admin_pb2
from meshtastic.mesh_interface import MeshInterface
from veza import LORA, connect_master


def query(node, request, write=False):
    replies = Queue()
    # Meshtastic 2.7.11 dispatches positive routing ACKs to onAckNak by name.
    def onAckNak(packet):
        replies.put(packet)

    node._sendAdmin(request, wantResponse=not write,
                    onResponse=onAckNak if write else lambda packet: replies.put(packet))
    try:
        packet = replies.get(timeout=2 if write else 6)
    except Empty:
        if write:
            print("Bez potvrde upisa pre isteka vremena.")
        return None
    decoded = packet["decoded"]
    error = decoded.get("routing", {}).get("errorReason", "NONE")
    if error != "NONE":
        raise ValueError(f"Master je odbio zahtev ({error}).")
    if write and "routing" in decoded:
        print("Primljen ACK za zahtev.")
    if decoded.get("portnum") != "ADMIN_APP":
        return None
    message = admin_pb2.AdminMessage.FromString(decoded["payload"])
    if message.get_config_response.HasField("lora"):
        return message.get_config_response.lora
    return None


def show(label, radio):
    if radio is None:
        print(label, "— nema odgovora")
        return
    print(label, f"— region={radio.region} preset={radio.modem_preset} use_preset={radio.use_preset} slot={radio.channel_num}")


def read(node, label):
    request = admin_pb2.AdminMessage(get_config_request=admin_pb2.AdminMessage.LORA_CONFIG)
    radio = query(node, request)
    show(label, radio)
    return radio


def report(master):
    print(f"Master !{master.myInfo.my_node_num:08x}", getattr(master.metadata, "firmware_version", "?"))
    show("USB konfiguracija", master.localNode.localConfig.lora)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("port")
    args = parser.parse_args()
    master = connect_master(args.port)
    try:
        report(master)
        identity = master.myInfo.my_node_num
        node = master.localNode
        current = read(node, "Direktno pre upisa")
        if current is None:
            raise ValueError("Nema direktnog odgovora. Ništa nije upisano.")
        request = admin_pb2.AdminMessage()
        target = request.set_config.lora
        target.CopyFrom(current)
        target.region = LORA.EU_868
        target.modem_preset = LORA.MEDIUM_FAST
        target.use_preset = True
        target.channel_num = 0
        target.override_frequency = target.frequency_offset = 0
        target.override_duty_cycle = False
        if target == current:
            print("Direktno očitavanje već odgovara. Preskačem upis.")
            return
        if input("Upisati EU_868 / MEDIUM_FAST samo na ovaj master? Upiši DA > ") != "DA":
            return
        try:
            query(node, request, write=True)
            read(node, "Direktno posle upisa")
        except (OSError, MeshInterface.MeshInterfaceError):
            print("USB veza prekinuta tokom upisa ili restarta.")
    finally:
        try:
            master.close()
        except OSError:
            pass
    time.sleep(12)
    master = connect_master(args.port)
    try:
        report(master)
        if master.myInfo.my_node_num != identity:
            raise ValueError("ID uređaja je promenjen. Proveri port.")
        actual = read(master.localNode, "Direktno po ponovnom povezivanju")
        fields = ("region", "modem_preset", "use_preset", "channel_num",
                  "override_frequency", "frequency_offset", "override_duty_cycle")
        if actual is None or any(getattr(actual, f) != getattr(target, f) for f in fields):
            raise ValueError("Radio profil nije potvrđen.")
        print("Radio profil potvrđen direktnim očitavanjem.")
    finally:
        master.close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, MeshInterface.MeshInterfaceError) as exc:
        raise SystemExit(str(exc))
