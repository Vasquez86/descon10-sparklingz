import unittest
from unittest.mock import Mock, patch
from meshtastic.protobuf import channel_pb2, localonly_pb2
import gui
import veza


class MonitorTests(unittest.TestCase):
    def test_partial_setup_repairs_only_lora(self):
        from meshtastic.node import Node
        iface = Mock()
        node = iface.localNode = Node(iface, 123)
        node.ensureSessionKey = Mock()
        node._sendAdmin = Mock()
        node.localConfig = localonly_pb2.LocalConfig()
        node.localConfig.lora.use_preset = True
        node.localConfig.lora.hop_limit = 3
        node.channels = [channel_pb2.Channel(role=1)]
        ch = node.channels[0]
        ch.settings.name = veza.CHANNEL
        ch.settings.psk = bytes(range(32))
        original = ch.SerializeToString()
        self.assertEqual(veza.configure(node), bytes(range(32)))
        self.assertEqual(ch.SerializeToString(), original)
        node._sendAdmin.assert_called_once()
        sent = node._sendAdmin.call_args.args[0].set_config.lora
        self.assertEqual((sent.region, sent.modem_preset, sent.hop_limit), (3, 4, 3))
        veza.configure(node)
        node._sendAdmin.assert_called_once()

    def test_explicit_radio_preserves_channel_flags(self):
        node = Mock()
        node.localConfig = localonly_pb2.LocalConfig()
        node.channels = [channel_pb2.Channel(role=1)]
        ch = node.channels[0]
        ch.settings.name = veza.CHANNEL
        ch.settings.psk = bytes(range(32))
        ch.settings.uplink_enabled = True
        before = ch.SerializeToString()
        self.assertIsNone(veza.configure(node, radio_only=True))
        node.writeChannel.assert_not_called()
        node.beginSettingsTransaction.assert_not_called()
        node.commitSettingsTransaction.assert_not_called()
        node.writeConfig.assert_called_once_with("lora")
        self.assertEqual(ch.SerializeToString(), before)
        self.assertEqual(veza.master_key(node), bytes(range(32)))

    @patch("veza.connect_master")
    def test_radio_without_channel(self, connect):
        node = connect.return_value.localNode
        node.localConfig = localonly_pb2.LocalConfig()
        node.channels = []
        veza.configure(node, radio_only=True)
        node.writeChannel.assert_not_called()
        node.writeConfig.assert_called_once_with("lora")
        veza.read_master("test", radio_only=True)
        with self.assertRaises(ValueError):
            veza.master_key(node)
        node.localConfig.lora.region = 0
        with self.assertRaisesRegex(ValueError, "region = 0"):
            veza.read_master("test", radio_only=True)

    def test_setup(self):
        node = Mock()
        node.localConfig = localonly_pb2.LocalConfig()
        node.channels = [channel_pb2.Channel(role=1)]
        veza.configure(node)
        key = veza.master_key(node)
        self.assertEqual(len(key), 32)
        veza.configure(node)
        self.assertEqual(key, veza.master_key(node))
        node.localConfig.lora.channel_num = 2
        with self.assertRaises(ValueError):
            veza.master_key(node)

    @patch("veza.time.sleep")
    @patch("veza.SerialInterface")
    def test_restart_and_diagnostics(self, connect, sleep):
        master = Mock()
        node = master.localNode
        node.localConfig = localonly_pb2.LocalConfig()
        node.channels = [channel_pb2.Channel(role=1)]
        key = veza.configure(node)
        node.localConfig.lora.channel_num = 3
        sleep.reset_mock()
        connect.side_effect = [veza.MeshInterface.MeshInterfaceError("timeout"), master]
        with self.assertRaisesRegex(ValueError, "channel_num = 3") as error:
            veza.read_master("test")
        self.assertNotIn(key.hex(), str(error.exception))
        self.assertNotIn(repr(key), str(error.exception))
        self.assertEqual(connect.call_count, 2)
        master.close.assert_called_once()
        sleep.assert_called_once()

    def test_pair(self):
        port = Mock()
        port.readline.side_effect = [b"log", b"@SZ 305419896 0 0 0",
                                     b"@SZ MONITOR SZ-SENZOR-01 !12345678"]
        key = bytes(range(32))
        cfg = veza.pair(port, key)
        self.assertEqual(cfg["id"], "!12345678")
        self.assertNotIn(key.hex(), str(cfg))
        port.write.assert_called_with(b"!MONITOR " + key.hex().encode() + b"\n")

    def test_real_meshtastic_decoder(self):
        from queue import Queue
        from meshtastic.mesh_interface import MeshInterface
        from meshtastic.protobuf import mesh_pb2, portnums_pb2

        events = Queue()
        iface = MeshInterface(noProto=True)
        iface.nodesByNum = {}
        iface.nodes = {}
        cfg = dict(id="!12345678", name=veza.NAME)

        def receive(packet, interface):
            if interface is iface:
                events.put(gui.decode(packet, cfg))

        topic = "meshtastic.receive.text"
        gui.pub.subscribe(receive, topic)
        try:
            packet = mesh_pb2.MeshPacket(to=0xffffffff)
            setattr(packet, "from", 0x12345678)
            packet.decoded.portnum = portnums_pb2.TEXT_MESSAGE_APP
            packet.decoded.payload = b"SZ-SENZOR-01 #8 1,2,2500,40"
            iface._handlePacketFromRadio(packet)
            self.assertEqual(events.get(timeout=3)[1], [(1, 2, "25.00", 40)])
        finally:
            gui.pub.unsubscribe(receive, topic)
            iface.close()

    def test_filter(self):
        cfg = dict(id="!12345678", name=veza.NAME)
        line = veza.NAME + " #10" + " 1,200,-125,40" * 5 + " 0,4095,0,47"
        packet = {"from": 0x12345678, "decoded": {"text": line}}
        values, rows = gui.decode(packet, cfg)
        self.assertEqual(values[2], 6)
        self.assertEqual(rows[0][2], "-1.25")
        self.assertEqual(rows[-1][:3], ("—", "—", "—"))
        for change in [{"from": 42}, {"channel": 1}, {"decoded": {}},
                       {"decoded": {"text": line.replace("01", "02")}},
                       {"decoded": {"text": line + " 1,2,3,4"}}]:
            self.assertIsNone(gui.decode(packet | change, cfg))


if __name__ == "__main__":
    unittest.main()
