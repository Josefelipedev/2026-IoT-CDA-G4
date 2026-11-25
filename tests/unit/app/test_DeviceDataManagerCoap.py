"""Check that data callbacks reach the configured CoAP client."""
import unittest
from unittest.mock import Mock, patch

from programmingtheiot.cda.app.DeviceDataManager import DeviceDataManager
from programmingtheiot.common.ResourceNameEnum import ResourceNameEnum as Resources
from programmingtheiot.common import ConfigConst
from programmingtheiot.data.SensorData import SensorData
from programmingtheiot.data.SystemPerformanceData import SystemPerformanceData
from programmingtheiot.data.DataUtil import DataUtil


class DeviceDataManagerCoapTest(unittest.TestCase):
    def makeManager(self, enabled=True):
        config = Mock()
        config.getBoolean.side_effect = lambda *args, **kw: (
            kw.get('key', args[1] if len(args) > 1 else None) == ConfigConst.ENABLE_COAP_CLIENT_KEY and enabled)
        with patch('programmingtheiot.cda.app.DeviceDataManager.ConfigUtil', return_value=config), \
             patch('programmingtheiot.cda.app.DeviceDataManager.ActuatorAdapterManager'), \
             patch('programmingtheiot.cda.app.DeviceDataManager.CoapClientConnector') as connector:
            manager = DeviceDataManager()
        return manager, connector

    def testClientConfigurationAndLifecycle(self):
        manager, connector = self.makeManager()
        connector.assert_called_once_with(dataMsgListener=manager)
        client = manager.coapClient
        manager.startManager()
        client.startObserver.assert_called_once_with(resource=Resources.CDA_ACTUATOR_CMD_RESOURCE, ttl=0)
        manager.stopManager()
        client.close.assert_called_once_with()
        self.assertIsNone(manager.coapClient)

    def testDisabledClient(self):
        manager, connector = self.makeManager(enabled=False)
        connector.assert_not_called()
        manager.startManager()
        manager.stopManager()
        self.assertIsNone(manager.coapClient)

    def testSensorAndSystemPerformanceAreTransmitted(self):
        manager, _ = self.makeManager()
        sensor = SensorData()
        perf = SystemPerformanceData()
        self.assertTrue(manager.handleSensorMessage(sensor))
        manager.coapClient.sendPutRequest.assert_called_with(
            resource=Resources.CDA_SENSOR_MSG_RESOURCE,
            payload=DataUtil().sensorDataToJson(sensor), enableCON=True)
        self.assertTrue(manager.handleSystemPerformanceMessage(perf))
        manager.coapClient.sendPutRequest.assert_called_with(
            resource=Resources.CDA_SYSTEM_PERF_MSG_RESOURCE,
            payload=DataUtil().systemPerformanceDataToJson(perf), enableCON=True)
        manager.coapClient.reset_mock()
        self.assertFalse(manager.handleSensorMessage(None))
        self.assertFalse(manager.handleSystemPerformanceMessage(None))
        manager.coapClient.sendPutRequest.assert_not_called()
