import unittest
from unittest.mock import Mock, patch
import radio_test as rt


class RadioTest(unittest.TestCase):
    @patch("radio_test.time.sleep")
    @patch("builtins.input", return_value="DA")
    @patch("radio_test.connect_master")
    @patch("sys.argv", ["radio_test.py", "fake"])
    def test_direct_readback(self, connect, confirm, sleep):
        master = connect.return_value
        master.myInfo.my_node_num = 42
        master.metadata = None
        node = master.localNode
        radio = node.localConfig.lora = rt.LORA(use_preset=True, hop_limit=3)

        def send(request, wantResponse, onResponse):
            if wantResponse:
                self.assertEqual(request.get_config_request, 5)
                reply = rt.admin_pb2.AdminMessage()
                reply.get_config_response.lora.CopyFrom(radio)
                onResponse({"decoded": {"portnum": "ADMIN_APP", "payload": reply.SerializeToString()}})
            else:
                radio.CopyFrom(request.set_config.lora)
                onResponse({"decoded": {"routing": {}}})

        node._sendAdmin.side_effect = send
        rt.main()
        self.assertEqual(node._sendAdmin.call_count, 4)
        self.assertEqual((radio.region, radio.modem_preset, radio.hop_limit), (3, 4, 3))

    def test_rejected(self):
        node = Mock()
        node._sendAdmin.side_effect = lambda *a, **k: k["onResponse"](
            {"decoded": {"routing": {"errorReason": "NOT_AUTHORIZED"}}})
        with self.assertRaisesRegex(ValueError, "NOT_AUTHORIZED"):
            rt.read(node, "test")
