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

import asyncio
import logging
import socket
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError

from aiocoap import Context, Message, Reliable, Unreliable, GET, PUT, POST, DELETE
import link_header

import programmingtheiot.common.ConfigConst as ConfigConst
from programmingtheiot.common.ConfigUtil import ConfigUtil
from programmingtheiot.common.ResourceNameEnum import ResourceNameEnum
from programmingtheiot.common.IDataMessageListener import IDataMessageListener
from programmingtheiot.cda.connection.IRequestResponseClient import IRequestResponseClient
from programmingtheiot.data.DataUtil import DataUtil


class CoapClientConnector(IRequestResponseClient):
    """CoAP client with a background event loop for requests and observations."""

    def __init__(self, dataMsgListener: IDataMessageListener = None):
        self.config = ConfigUtil()
        self.dataMsgListener = dataMsgListener
        self.host = self.config.getProperty(
            ConfigConst.COAP_GATEWAY_SERVICE, ConfigConst.HOST_KEY, ConfigConst.DEFAULT_HOST)
        self.port = self.config.getInteger(
            ConfigConst.COAP_GATEWAY_SERVICE, ConfigConst.PORT_KEY, ConfigConst.DEFAULT_COAP_PORT)
        self.host = socket.gethostbyname(self.host)
        self.uriPath = f"coap://{self.host}:{self.port}/"
        self.coapClient = None
        self.lastResponse = None
        self.discoveredResources = []
        self.observeRequests = {}
        self.observeTasks = {}
        self._closed = False
        self._eventLoop = asyncio.new_event_loop()
        self._loopThread = threading.Thread(target=self._runEventLoop, daemon=True)
        self._loopThread.start()
        try:
            self._run(self._initClient())
        except Exception:
            self._eventLoop.call_soon_threadsafe(self._eventLoop.stop)
            self._loopThread.join()
            raise

    def sendDiscoveryRequest(self, timeout=IRequestResponseClient.DEFAULT_TIMEOUT) -> bool:
        return self._send(GET, name=".well-known/core", enableCON=True, timeout=timeout)

    def sendGetRequest(self, resource=None, name=None, enableCON=False,
                       timeout=IRequestResponseClient.DEFAULT_TIMEOUT) -> bool:
        return self._send(GET, resource, name, enableCON, timeout=timeout)

    def sendPutRequest(self, resource=None, name=None, enableCON=False, payload=None,
                       timeout=IRequestResponseClient.DEFAULT_TIMEOUT) -> bool:
        return self._send(PUT, resource, name, enableCON, payload, timeout)

    def sendPostRequest(self, resource=None, name=None, enableCON=False, payload=None,
                        timeout=IRequestResponseClient.DEFAULT_TIMEOUT) -> bool:
        return self._send(POST, resource, name, enableCON, payload, timeout)

    def sendDeleteRequest(self, resource=None, name=None, enableCON=False,
                          timeout=IRequestResponseClient.DEFAULT_TIMEOUT) -> bool:
        return self._send(DELETE, resource, name, enableCON, timeout=timeout)

    def setDataMessageListener(self, listener: IDataMessageListener = None) -> bool:
        if listener is None:
            return False
        self.dataMsgListener = listener
        return True

    def startObserver(self, resource=None, name=None,
                      ttl=IRequestResponseClient.DEFAULT_TTL) -> bool:
        path = self._createResourcePath(resource, name)
        if not path or self._closed:
            return False
        try:
            return self._run(self._startObserver(path, ttl))
        except Exception as exc:
            logging.warning("Could not observe %s: %s", path, exc)
            return False

    def stopObserver(self, resource=None, name=None,
                     timeout=IRequestResponseClient.DEFAULT_TIMEOUT) -> bool:
        path = self._createResourcePath(resource, name)
        if not path or self._closed or timeout <= 0:
            return False
        try:
            return self._run(self._stopObserver(path), timeout)
        except Exception as exc:
            logging.warning("Could not stop observing %s: %s", path, exc)
            return False

    def close(self):
        """Cancel observations and release the UDP endpoint and background loop."""
        if self._closed:
            return
        try:
            self._run(self._shutdown())
        finally:
            self._closed = True
            self._eventLoop.call_soon_threadsafe(self._eventLoop.stop)
            self._loopThread.join(timeout=IRequestResponseClient.DEFAULT_TIMEOUT + 1)

    def _runEventLoop(self):
        asyncio.set_event_loop(self._eventLoop)
        try:
            self._eventLoop.run_forever()
        finally:
            self._eventLoop.run_until_complete(self._eventLoop.shutdown_asyncgens())
            self._eventLoop.run_until_complete(self._eventLoop.shutdown_default_executor())
            self._eventLoop.close()

    def _run(self, coroutine, timeout=IRequestResponseClient.DEFAULT_TIMEOUT):
        future = asyncio.run_coroutine_threadsafe(coroutine, self._eventLoop)
        try:
            return future.result(timeout=timeout + 1)
        except FutureTimeoutError:
            future.cancel()
            raise

    async def _initClient(self):
        self.coapClient = await Context.create_client_context(transports=["udp6"])

    def _createResourcePath(self, resource=None, name=None):
        parts = []
        if resource is not None:
            if not isinstance(resource, ResourceNameEnum):
                return ""
            parts.append(resource.value.strip("/"))
        if name:
            parts.append(name.strip("/"))
        return "/".join(part for part in parts if part)

    def _send(self, code, resource=None, name=None, enableCON=False, payload=None,
              timeout=IRequestResponseClient.DEFAULT_TIMEOUT):
        path = self._createResourcePath(resource, name)
        if self._closed or not path or timeout <= 0:
            return False
        if code in (PUT, POST) and payload is None:
            return False
        try:
            return self._run(self._request(code, path, enableCON, payload, timeout), timeout)
        except Exception as exc:
            logging.warning("CoAP %s failed for %s: %s", code, path, exc)
            return False

    async def _request(self, code, path, enableCON, payload, timeout):
        message = Message(code=code, uri=self.uriPath + path,
                          transport_tuning=Reliable if enableCON else Unreliable)
        if payload is not None:
            message.payload = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
            message.opt.content_format = 50  # application/json
        request = self.coapClient.request(message)
        try:
            response = await asyncio.wait_for(request.response, timeout)
        finally:
            # Cancelling the response also stops retransmission after a timeout.
            if not request.response.done():
                request.response.cancel()
        self.lastResponse = response
        if not response.code.is_successful():
            logging.warning("CoAP %s %s returned %s", code, path, response.code)
            return False
        if code == GET:
            if path == ".well-known/core":
                self._onDiscoveryResponse(response)
            else:
                await self._onGetResponse(response, path)
        else:
            handler = {PUT: self._onPutResponse, POST: self._onPostResponse,
                       DELETE: self._onDeleteResponse}[code]
            handler(response)
        return True

    def _onPutResponse(self, response):
        logging.info("CoAP PUT response: %s", response.code)

    def _onPostResponse(self, response):
        logging.info("CoAP POST response: %s", response.code)

    def _onDeleteResponse(self, response):
        logging.info("CoAP DELETE response: %s", response.code)

    def _onDiscoveryResponse(self, response):
        links = link_header.parse(response.payload.decode("utf-8"))
        self.discoveredResources = [link.href for link in links.links]
        logging.info("Discovered CoAP resources: %s", self.discoveredResources)

    async def _onGetResponse(self, response, resourcePath):
        actuatorPath = ResourceNameEnum.CDA_ACTUATOR_CMD_RESOURCE.value
        if not response.payload or not (resourcePath == actuatorPath or
                                       resourcePath.startswith(actuatorPath + "/")):
            return
        try:
            data = DataUtil().jsonToActuatorData(response.payload)
        except (ValueError, TypeError, AttributeError, UnicodeError) as exc:
            logging.warning("Invalid actuator command JSON: %s", exc)
            return
        if self.dataMsgListener is not None:
            # Listener code may send a synchronous upstream response. Keep it off
            # the event loop so those requests can finish while OBSERVE runs.
            await asyncio.to_thread(self.dataMsgListener.handleActuatorCommandMessage, data)

    async def _startObserver(self, path, ttl):
        if path in self.observeRequests:
            return False
        request = self.coapClient.request(
            Message(code=GET, uri=self.uriPath + path, transport_tuning=Reliable, observe=0))
        self.observeRequests[path] = request
        try:
            response = await asyncio.wait_for(request.response, self.DEFAULT_TIMEOUT)
            if not response.code.is_successful() or response.opt.observe is None:
                self._cancelObservation(request)
                self.observeRequests.pop(path, None)
                return False
            self.observeTasks[path] = asyncio.create_task(self._observe(path, request, response, ttl))
            return True
        except BaseException:
            self._cancelObservation(request)
            self.observeRequests.pop(path, None)
            raise

    async def _observe(self, path, request, response, ttl):
        try:
            async with asyncio.timeout(ttl if ttl > 0 else None):
                await self._onGetResponse(response, path)
                async for notification in request.observation:
                    if not notification.code.is_successful():
                        break
                    await self._onGetResponse(notification, path)
        except (asyncio.CancelledError, TimeoutError):
            pass
        except Exception as exc:
            logging.warning("Observation ended for %s: %s", path, exc)
        finally:
            self._cancelObservation(request)
            self.observeRequests.pop(path, None)
            self.observeTasks.pop(path, None)

    @staticmethod
    def _cancelObservation(request):
        if not request.observation.cancelled:
            request.observation.cancel()
        if not request.response.done():
            request.response.cancel()

    async def _stopObserver(self, path):
        request = self.observeRequests.get(path)
        if request is None:
            return False
        self._cancelObservation(request)
        task = self.observeTasks.get(path)
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.observeRequests.pop(path, None)
        self.observeTasks.pop(path, None)
        return True

    async def _shutdown(self):
        for path in list(self.observeRequests):
            await self._stopObserver(path)
        await self.coapClient.shutdown()
