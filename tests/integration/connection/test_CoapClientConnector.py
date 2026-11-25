#####
# 
# This class is part of the Programming the Internet of Things
# project, and is available via the MIT License, which can be
# found in the LICENSE file at the top level of this repository.
# 
# Copyright (c) 2020 - 2025 by Andrew D. King
# 

import logging
import os
import unittest

from time import sleep

import programmingtheiot.common.ConfigConst as ConfigConst

from programmingtheiot.common.ConfigUtil import ConfigUtil
from programmingtheiot.common.DefaultDataMessageListener import DefaultDataMessageListener
from programmingtheiot.common.ResourceNameEnum import ResourceNameEnum

from programmingtheiot.cda.connection.CoapClientConnector import CoapClientConnector

from programmingtheiot.data.DataUtil import DataUtil
from programmingtheiot.data.SensorData import SensorData

@unittest.skipUnless(os.environ.get("IOT_GDA_INTEGRATION") == "1", "Start the Lab 8 GDA and set IOT_GDA_INTEGRATION=1")
class CoapClientConnectorTest(unittest.TestCase):
	"""
	This test case class contains very basic integration tests for
	CoapClientConnector using a separately running CoAP server.
	
	It should not be considered complete,
	but serve as a starting point for the student implementing
	additional functionality within their Programming the IoT
	environment.
	
	NOTE: This is different from CoapServerAdapterTest in that it depends
	upon an external CoAP server (e.g., the GDA's CoAP server).
	"""
	
	@classmethod
	def setUpClass(self):
		logging.basicConfig(format = '%(asctime)s:%(module)s:%(levelname)s:%(message)s', level = logging.INFO)
		logging.info("Testing CoapClientConnector class...")
		
		self.dataMsgListener = DefaultDataMessageListener()
		
		self.pollRate = ConfigUtil().getInteger(ConfigConst.CONSTRAINED_DEVICE, ConfigConst.POLL_CYCLES_KEY, ConfigConst.DEFAULT_POLL_CYCLES)
		
		self.coapClient = CoapClientConnector(dataMsgListener = self.dataMsgListener)
		
	@classmethod
	def tearDownClass(self):
		self.coapClient.close()
	
	def setUp(self):
		pass

	def tearDown(self):
		pass

	def testConnectAndDiscover(self):
		"""
		Verify Connect and Discover
		"""
		self.assertTrue(self.coapClient.sendDiscoveryRequest(timeout = 5))
		
		self.assertIn("/" + ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE.value, self.coapClient.discoveredResources)

	def testGetActuatorCommandCon(self):
		"""
		Verify CON GET
		"""
		self.assertTrue(self.coapClient.sendGetRequest( \
			resource = ResourceNameEnum.CDA_ACTUATOR_CMD_RESOURCE, enableCON = True, timeout = 5))
		
	def testGetActuatorCommandNon(self):
		"""
		Verify CON GET
		"""
		self.assertTrue(self.coapClient.sendGetRequest( \
			resource = ResourceNameEnum.CDA_ACTUATOR_CMD_RESOURCE, enableCON = False, timeout = 5))
		
	def testDeleteSensorMessageCon(self):
		"""
		Verify CON DELETE
		"""
		self.assertFalse(self.coapClient.sendDeleteRequest( \
			resource = ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE, enableCON = True, timeout = 5))
		self.assertEqual(str(self.coapClient.lastResponse.code), "4.05 Method Not Allowed")
	
	def testDeleteSensorMessageNon(self):
		"""
		Verify NON DELETE
		"""
		self.assertFalse(self.coapClient.sendDeleteRequest( \
			resource = ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE, enableCON = False, timeout = 5))
		self.assertEqual(str(self.coapClient.lastResponse.code), "4.05 Method Not Allowed")

	def testPostSensorMessageCon(self):
		"""
		Verify CON POST
		"""
		data = SensorData()
		jsonData = DataUtil().sensorDataToJson(data = data)
		
		self.assertFalse(self.coapClient.sendPostRequest( \
			resource = ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE, enableCON = True, payload = jsonData, timeout = 5))
		self.assertEqual(str(self.coapClient.lastResponse.code), "4.05 Method Not Allowed")
	
	def testPostSensorMessageNon(self):
		"""
		Verify NON POST
		"""
		data = SensorData()
		jsonData = DataUtil().sensorDataToJson(data = data)
		
		self.assertFalse(self.coapClient.sendPostRequest( \
			resource = ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE, enableCON = False, payload = jsonData, timeout = 5))
		self.assertEqual(str(self.coapClient.lastResponse.code), "4.05 Method Not Allowed")
	
	def testPutSensorMessageCon(self):
		"""
		Verify CON PUT
		"""
		data = SensorData()
		jsonData = DataUtil().sensorDataToJson(data = data)
		
		self.assertTrue(self.coapClient.sendPutRequest( \
			resource = ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE, enableCON = True, payload = jsonData, timeout = 5))
	
	def testPutSensorMessageNon(self):
		"""
		Verify NON PUT
		"""
		data = SensorData()
		jsonData = DataUtil().sensorDataToJson(data = data)
		
		self.assertTrue(self.coapClient.sendPutRequest( \
			resource = ResourceNameEnum.CDA_SENSOR_MSG_RESOURCE, enableCON = False, payload = jsonData, timeout = 5))

	def testActuatorCommandObserve(self):
		"""
		Verify Observe
		"""
		self._startObserver()
		sleep(0.2)
		self._stopObserver()
		
	def _startObserver(self):
		self.assertTrue(self.coapClient.startObserver(resource = ResourceNameEnum.CDA_ACTUATOR_CMD_RESOURCE))

	def _stopObserver(self):
		self.assertTrue(self.coapClient.stopObserver(resource = ResourceNameEnum.CDA_ACTUATOR_CMD_RESOURCE))

if __name__ == "__main__":
	unittest.main()
