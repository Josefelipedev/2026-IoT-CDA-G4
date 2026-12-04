#####
# 
# This class is part of the Programming the Internet of Things
# project, and is available via the MIT License, which can be
# found in the LICENSE file at the top level of this repository.
# 
# You may find it more helpful to your design to adjust the
# functionality, constants and interfaces (if there are any)
# provided within in order to meet the needs of your specific
# Programming the Internet of Things project.
# 

import logging
import os
import ssl

import paho.mqtt.client as mqttClient

import programmingtheiot.common.ConfigConst as ConfigConst

from programmingtheiot.common.ConfigUtil import ConfigUtil
from programmingtheiot.common.IDataMessageListener import IDataMessageListener
from programmingtheiot.common.ResourceNameEnum import ResourceNameEnum

from programmingtheiot.data.DataUtil import DataUtil

from programmingtheiot.cda.connection.IPubSubClient import IPubSubClient

class MqttClientConnector(IPubSubClient):
	"""
	Shell representation of class for student implementation.
	
	"""

	def __init__(self, clientID: str = None):
		"""
		Default constructor. This will set remote broker information and client connection
		information based on the default configuration file contents.
		
		@param clientID Defaults to None. Can be set by caller. If this is used, it's
		critically important that a unique, non-conflicting name be used so to avoid
		causing the MQTT broker to disconnect any client using the same name. With
		auto-reconnect enabled, this can cause a race condition where each client with
		the same clientID continuously attempts to re-connect, causing the broker to
		disconnect the previous instance.
		"""
		super().__init__()

		self.config = ConfigUtil()
		self.dataMsgListener = None
		self.mqttClient = None

		self.host = \
			self.config.getProperty( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.HOST_KEY, ConfigConst.DEFAULT_HOST)

		self.port = \
			self.config.getInteger( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.PORT_KEY, ConfigConst.DEFAULT_MQTT_PORT)

		self.keepAlive = \
			self.config.getInteger( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.KEEP_ALIVE_KEY, ConfigConst.DEFAULT_KEEP_ALIVE)

		self.defaultQos = \
			self.config.getInteger( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.DEFAULT_QOS_KEY, ConfigConst.DEFAULT_QOS)

		# TLS: when enabled, connect on the secure port and validate the broker's
		# certificate with the CA certificate in 'certFile'
		self.enableCrypt = \
			self.config.getBoolean( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.ENABLE_CRYPT_KEY)

		self.pemFileName = \
			self.config.getProperty( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.CERT_FILE_KEY)

		self.securePort = \
			self.config.getInteger( \
				ConfigConst.MQTT_GATEWAY_SERVICE, ConfigConst.SECURE_PORT_KEY, ConfigConst.DEFAULT_MQTT_SECURE_PORT)

		# The client ID is optional: without one, the broker assigns a unique ID, so several
		# clients (e.g. the CDA and a test) can run at once. A caller that needs a stable
		# identity, such as DeviceDataManager, passes one, and it must be unique: the broker
		# drops the older of two clients with the same ID.
		self.clientID = clientID

		logging.info('\tMQTT Client ID:   ' + (self.clientID if self.clientID else '(assigned by broker)'))
		logging.info('\tMQTT Broker Host: ' + self.host)
		logging.info('\tMQTT Broker Port: ' + str(self.port))
		logging.info('\tMQTT Keep Alive:  ' + str(self.keepAlive))
		logging.info('\tMQTT TLS Enabled: ' + str(self.enableCrypt))
		

	def connectClient(self) -> bool:
		if not self.mqttClient:
			# a persistent session (clean_session = False) only makes sense with a stable
			# client ID; without one, MQTT 3.1.1 requires a clean session
			self.mqttClient = mqttClient.Client(
				callback_api_version = mqttClient.CallbackAPIVersion.VERSION2,
				client_id = self.clientID if self.clientID else '',
				clean_session = not self.clientID)

			self.mqttClient.on_connect = self.onConnect
			self.mqttClient.on_disconnect = self.onDisconnect
			self.mqttClient.on_message = self.onMessage
			self.mqttClient.on_publish = self.onPublish
			self.mqttClient.on_subscribe = self.onSubscribe

			# TLS is set once per client instance: paho refuses a second tls_set()
			if self.enableCrypt:
				self._initSecureConnection()

		if not self.mqttClient.is_connected():
			logging.info('MQTT client connecting to broker at host: %s, port: %s', self.host, str(self.port))

			# handle connect; a broker that is down or unreachable raises an OSError
			# (ssl.SSLError, e.g. a certificate that fails validation, is an OSError too)
			try:
				self.mqttClient.connect(self.host, self.port, self.keepAlive)
			except OSError as e:
				logging.error('MQTT client failed to connect to broker at host: %s. %s', self.host, e)

				return False

			self.mqttClient.loop_start()

			return True
		else:
			logging.warning('MQTT client is already connected. Ignoring connect request.')

			return False

	def _initSecureConnection(self):
		"""
		Enables TLS on the client with the CA certificate in 'certFile' and switches
		to the secure port. If the certificate is missing or invalid, the client
		falls back to a plain (unencrypted) connection on the default port.
		"""
		try:
			if not self.pemFileName or not os.path.isfile(self.pemFileName):
				raise FileNotFoundError('CA certificate file not found: ' + str(self.pemFileName))

			logging.info('MQTT client enabling TLS with CA certificate: ' + self.pemFileName)

			self.mqttClient.tls_set(ca_certs = self.pemFileName, tls_version = ssl.PROTOCOL_TLS_CLIENT)

			self.port = self.securePort

			logging.info('MQTT client TLS enabled. Using secure port: ' + str(self.port))
		except (OSError, ValueError, ssl.SSLError) as e:
			self.enableCrypt = False

			logging.warning('Failed to enable TLS for MQTT client. Using plain connection on port %s. %s', str(self.port), e)

	def disconnectClient(self) -> bool:
		if not self.mqttClient:
			logging.warning('MQTT client not yet initialized. Ignoring.')

			return False

		# don't gate on is_connected(), which stays False until the broker's
		# CONNACK arrives; disconnect() still sends DISCONNECT on an open socket,
		# and returns an error only when there is no connection to close
		#
		# disconnect first so the DISCONNECT packet is sent, then stop the loop
		rc = self.mqttClient.disconnect()
		self.mqttClient.loop_stop()

		if rc != mqttClient.MQTT_ERR_SUCCESS:
			logging.warning('MQTT client already disconnected. Ignoring.')

			return False

		logging.info('Disconnected MQTT client from broker: ' + self.host)

		return True




	def onConnect(self, client, userdata, flags, reason_code, properties):
		logging.info('[Callback] Connected to MQTT broker. Result code: ' + str(reason_code) + ', user data: ' + str(userdata) + ', client: ' + str(client))

		if reason_code.is_failure:
			logging.warning('MQTT broker refused the connection. Not subscribing to actuator commands.')
			return

		# subscribe here (not after connectClient() returns): the CONNACK has arrived,
		# and a reconnect after a dropped connection subscribes again automatically
		actuatorCmdTopic = ResourceNameEnum.CDA_ACTUATOR_CMD_RESOURCE.value

		self.mqttClient.message_callback_add(sub = actuatorCmdTopic, callback = self.onActuatorCommandMessage)
		self.mqttClient.subscribe(topic = actuatorCmdTopic, qos = self.defaultQos)

		logging.info('Subscribed to actuator command topic: %s (QoS %s)', actuatorCmdTopic, str(self.defaultQos))

	def onDisconnect(self, client, userdata, flags, reason_code, properties):
		if reason_code.is_failure:
			logging.warning('MQTT client disconnected unexpectedly from broker. Reason: %s', reason_code)
		else:
			logging.info('MQTT client disconnected from broker: ' + str(client))

	def onMessage(self, client, userdata, msg):
		payload = msg.payload.decode('utf-8') if msg.payload else None

		if payload:
			logging.info('MQTT message received with payload: ' + payload)
		else:
			logging.info('MQTT message received with no payload: ' + str(msg))

	def onPublish(self, client, userdata, mid, reason_code, properties):
		logging.info('[Callback] Published MQTT message. ID: ' + str(mid) + ', user data: ' + str(userdata) + ', client: ' + str(client))

	def onSubscribe(self, client, userdata, mid, reason_code_list, properties):
		logging.info('[Callback] Subscribed MQTT topic. ID: ' + str(mid) + ', granted QoS: ' + str(reason_code_list) + ', user data: ' + str(userdata) + ', client: ' + str(client))
	
	def onActuatorCommandMessage(self, client, userdata, msg):
		"""
		Callback for messages on the actuator command topic: converts the JSON
		payload to ActuatorData and passes it to the data message listener.
		
		@param client The client reference context.
		@param userdata The user reference context.
		@param msg The message context, including the embedded payload.
		"""
		logging.info('[Callback] Actuator command message received on topic: ' + msg.topic)

		if not msg.payload:
			logging.warning('Actuator command message has no payload. Ignoring.')
			return

		# an exception raised here would stop the paho network loop thread
		try:
			jsonData = msg.payload.decode('utf-8')
			actuatorData = DataUtil().jsonToActuatorData(jsonData)
		except Exception as e:
			logging.warning('Failed to convert actuator command message to ActuatorData. Ignoring. %s', e)
			return

		if self.dataMsgListener:
			self.dataMsgListener.handleActuatorCommandMessage(actuatorData)
		else:
			logging.warning('No data message listener set. Dropping actuator command: ' + str(actuatorData))
	
	def publishMessage(self, resource: ResourceNameEnum = None, msg: str = None, qos: int = ConfigConst.DEFAULT_QOS) -> bool:
		# check validity of resource (topic)
		if not resource:
			logging.warning('No topic specified. Cannot publish message.')
			return False

		# check validity of message
		if not msg:
			logging.warning('No message specified. Cannot publish message to topic: ' + resource.value)
			return False

		# check validity of QoS - set to default if necessary
		if qos < 0 or qos > 2:
			qos = ConfigConst.DEFAULT_QOS

		if not self.mqttClient:
			logging.warning('MQTT client not yet initialized. Cannot publish message to topic: ' + resource.value)
			return False

		# publish without waiting for completion: the network loop finishes the QoS
		# handshake in the background, so publishes don't block incoming actuator
		# commands; onPublish() logs each completed publish
		msgInfo = self.mqttClient.publish(topic = resource.value, payload = msg, qos = qos)

		if msgInfo.rc != mqttClient.MQTT_ERR_SUCCESS:
			logging.warning('Failed to publish message to topic: %s. %s', resource.value, mqttClient.error_string(msgInfo.rc))
			return False

		return True
	
	def subscribeToTopic(self, resource: ResourceNameEnum = None, callback = None, qos: int = ConfigConst.DEFAULT_QOS) -> bool:
		# check validity of resource (topic)
		if not resource:
			logging.warning('No topic specified. Cannot subscribe.')
			return False

		# check validity of QoS - set to default if necessary
		if qos < 0 or qos > 2:
			qos = ConfigConst.DEFAULT_QOS

		if not self.mqttClient:
			logging.warning('MQTT client not yet initialized. Cannot subscribe to topic: ' + resource.value)
			return False

		# subscribe to topic
		logging.info('Subscribing to topic %s', resource.value)
		rc, mid = self.mqttClient.subscribe(resource.value, qos)

		if rc != mqttClient.MQTT_ERR_SUCCESS:
			logging.warning('Failed to subscribe to topic: %s. %s', resource.value, mqttClient.error_string(rc))
			return False

		return True
		
	def unsubscribeFromTopic(self, resource: ResourceNameEnum = None) -> bool:
		# check validity of resource (topic)
		if not resource:
			logging.warning('No topic specified. Cannot unsubscribe.')
			return False

		if not self.mqttClient:
			logging.warning('MQTT client not yet initialized. Cannot unsubscribe from topic: ' + resource.value)
			return False

		logging.info('Unsubscribing from topic %s', resource.value)
		rc, mid = self.mqttClient.unsubscribe(resource.value)

		if rc != mqttClient.MQTT_ERR_SUCCESS:
			logging.warning('Failed to unsubscribe from topic: %s. %s', resource.value, mqttClient.error_string(rc))
			return False

		return True

	def setDataMessageListener(self, listener: IDataMessageListener = None) -> bool:
		if listener:
			self.dataMsgListener = listener

			return True

		return False
