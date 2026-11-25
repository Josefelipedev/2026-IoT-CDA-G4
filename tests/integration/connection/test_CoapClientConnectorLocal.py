"""Exercise the client against an in-process CoAP server over real UDP."""
import asyncio
import socket
import threading
import unittest
from unittest.mock import Mock, patch

from aiocoap import Context, Message, CONTENT, CHANGED, CREATED, DELETED, NON, CON
from aiocoap.resource import Site, ObservableResource, WKCResource

from programmingtheiot.cda.connection.CoapClientConnector import CoapClientConnector
from programmingtheiot.common.ResourceNameEnum import ResourceNameEnum as Resources
from programmingtheiot.data.ActuatorData import ActuatorData
from programmingtheiot.data.DataUtil import DataUtil


class TestResource(ObservableResource):
    def __init__(self):
        super().__init__()
        self.payload = b""
        self.received = []

    async def render_get(self, request):
        self.received.append(request)
        return Message(code=CONTENT, payload=self.payload)

    async def render_put(self, request):
        self.received.append(request)
        self.payload = request.payload
        self.updated_state()
        return Message(code=CHANGED)

    async def render_post(self, request):
        self.received.append(request)
        self.payload = request.payload
        return Message(code=CREATED)

    async def render_delete(self, request):
        self.received.append(request)
        self.payload = b""
        return Message(code=DELETED)


class SlowResource(TestResource):
    async def render_get(self, request):
        await asyncio.sleep(2)
        return Message(code=CONTENT)


class CoapClientConnectorLocalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loop = asyncio.new_event_loop()
        cls.thread = threading.Thread(target=cls.loop.run_forever, daemon=True)
        cls.thread.start()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.runAsync(cls.startServer())

    @classmethod
    def runAsync(cls, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, cls.loop).result(timeout=5)

    @classmethod
    async def startServer(cls):
        cls.site = Site()
        cls.telemetry = TestResource()
        cls.actuator = TestResource()
        cls.site.add_resource(Resources.CDA_SENSOR_MSG_RESOURCE.value.split("/"), cls.telemetry)
        cls.site.add_resource(Resources.CDA_ACTUATOR_CMD_RESOURCE.value.split("/"), cls.actuator)
        cls.site.add_resource(["slow"], SlowResource())
        cls.site.add_resource([".well-known", "core"], WKCResource(cls.site.get_resources_as_linkheader))
        cls.server = await Context.create_server_context(
            cls.site, bind=("127.0.0.1", cls.port), transports=["udp6"])

    @classmethod
    def tearDownClass(cls):
        cls.runAsync(cls.server.shutdown())
        cls.loop.call_soon_threadsafe(cls.loop.stop)
        cls.thread.join(timeout=5)
        cls.loop.close()

    def setUp(self):
        config = Mock()
        config.getProperty.return_value = "127.0.0.1"
        config.getInteger.return_value = self.port
        with patch("programmingtheiot.cda.connection.CoapClientConnector.ConfigUtil", return_value=config):
            self.client = CoapClientConnector()
        self.addCleanup(self.client.close)
        self.telemetry.received.clear()
        self.actuator.payload = b""

    def testDiscovery(self):
        self.assertTrue(self.client.sendDiscoveryRequest())
        self.assertIn("/" + Resources.CDA_SENSOR_MSG_RESOURCE.value, self.client.discoveredResources)

    def testCrudConAndNon(self):
        for confirmed in (False, True):
            with self.subTest(confirmed=confirmed):
                args = dict(resource=Resources.CDA_SENSOR_MSG_RESOURCE, enableCON=confirmed)
                self.assertTrue(self.client.sendPutRequest(payload='{"value": 23}', **args))
                self.assertTrue(self.client.sendGetRequest(**args))
                self.assertEqual(self.client.lastResponse.payload, b'{"value": 23}')
                self.assertTrue(self.client.sendPostRequest(payload='{"name": "ação"}', **args))
                self.assertTrue(self.client.sendGetRequest(**args))
                self.assertEqual(self.client.lastResponse.payload.decode(), '{"name": "ação"}')
                self.assertTrue(self.client.sendDeleteRequest(**args))
                self.assertEqual(self.telemetry.received[-1].mtype, CON if confirmed else NON)

    def testMissingInvalidAndTimedOutRequests(self):
        self.assertFalse(self.client.sendGetRequest())
        self.assertFalse(self.client.sendPutRequest(resource=Resources.CDA_SENSOR_MSG_RESOURCE))
        self.assertFalse(self.client.sendGetRequest(name="missing"))
        self.assertEqual(str(self.client.lastResponse.code), "4.04 Not Found")
        self.assertFalse(self.client.sendGetRequest(name="slow", timeout=0.1))
        self.assertFalse(self.client.sendGetRequest(name="slow", timeout=0))
        # A timed-out exchange must not prevent later requests from completing.
        self.assertTrue(self.client.sendDiscoveryRequest())
        self.assertFalse(self.client.startObserver(name="missing"))
        self.assertEqual(self.client.observeRequests, {})

    def testGetActuatorCommand(self):
        listener = Mock()
        data = ActuatorData()
        data.setValue(19.5)
        self.actuator.payload = DataUtil().actuatorDataToJson(data).encode()
        self.assertTrue(self.client.setDataMessageListener(listener))
        self.assertFalse(self.client.setDataMessageListener(None))
        self.assertTrue(self.client.sendGetRequest(Resources.CDA_ACTUATOR_CMD_RESOURCE))
        self.assertEqual(listener.handleActuatorCommandMessage.call_args.args[0].getValue(), 19.5)
        listener.reset_mock()
        self.actuator.payload = b"invalid JSON"
        self.assertTrue(self.client.sendGetRequest(Resources.CDA_ACTUATOR_CMD_RESOURCE))
        listener.handleActuatorCommandMessage.assert_not_called()

    def testObserveDeliveryCancellationAndConcurrentPut(self):
        delivered = threading.Event()
        listener = Mock()
        # A callback may synchronously send upstream without blocking the loop.
        def handle(data):
            self.assertTrue(self.client.sendPutRequest(Resources.CDA_SENSOR_MSG_RESOURCE, payload='{}'))
            delivered.set()
        listener.handleActuatorCommandMessage.side_effect = handle
        self.client.setDataMessageListener(listener)
        resource = Resources.CDA_ACTUATOR_CMD_RESOURCE
        self.assertTrue(self.client.startObserver(resource, ttl=0))
        self.assertFalse(self.client.startObserver(resource))
        data = ActuatorData()
        data.setValue(21)
        self.assertTrue(self.client.sendPutRequest(resource, payload=DataUtil().actuatorDataToJson(data)))
        self.assertTrue(delivered.wait(3))
        self.assertTrue(self.client.stopObserver(resource))
        self.assertFalse(self.client.stopObserver(resource))
        listener.reset_mock()
        self.assertTrue(self.client.sendPutRequest(resource, payload=DataUtil().actuatorDataToJson(data)))
        threading.Event().wait(0.2)
        listener.handleActuatorCommandMessage.assert_not_called()

    def testObserverTtlAndClose(self):
        resource = Resources.CDA_ACTUATOR_CMD_RESOURCE
        self.assertTrue(self.client.startObserver(resource, ttl=0.1))
        threading.Event().wait(0.3)
        self.assertFalse(self.client.stopObserver(resource))
        self.assertTrue(self.client.startObserver(resource, ttl=0))
        self.client.close()
        self.assertFalse(self.client._loopThread.is_alive())
        self.assertFalse(self.client.sendGetRequest(resource))
        self.assertFalse(self.client.startObserver(resource))
