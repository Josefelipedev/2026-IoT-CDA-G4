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

from apscheduler.schedulers.background import BackgroundScheduler

import programmingtheiot.common.ConfigConst as ConfigConst

from programmingtheiot.common.ConfigUtil import ConfigUtil
from programmingtheiot.common.IDataMessageListener import IDataMessageListener

from programmingtheiot.cda.system.SystemCpuUtilTask import SystemCpuUtilTask
from programmingtheiot.cda.system.SystemMemUtilTask import SystemMemUtilTask

from programmingtheiot.data.SystemPerformanceData import SystemPerformanceData

class SystemPerformanceManager(object):
    """
    Shell representation of class for student implementation.
    """

    def __init__(self):
        configUtil = ConfigUtil()

        self.pollRate = configUtil.getInteger(
            section=ConfigConst.CONSTRAINED_DEVICE,
            key=ConfigConst.POLL_CYCLES_KEY,
            defaultVal=ConfigConst.DEFAULT_POLL_CYCLES
        )

        self.locationID = configUtil.getProperty(
            section=ConfigConst.CONSTRAINED_DEVICE,
            key=ConfigConst.DEVICE_LOCATION_ID_KEY,
            defaultVal=ConfigConst.NOT_SET
        )

        if self.pollRate <= 0:
            self.pollRate = ConfigConst.DEFAULT_POLL_CYCLES

        self.dataMsgListener = None

        self.cpuUtilTask = SystemCpuUtilTask()
        self.memUtilTask = SystemMemUtilTask()

        self.scheduler = BackgroundScheduler()
        self.scheduler.add_job(
            self.handleTelemetry,
            'interval',
             id= self.scheduler.get_job("sys_perf_" + self.scheduler.get_job().__annotations__.get("id")),
            seconds=self.pollRate,
            max_instances=2,
            coalesce=True,
            misfire_grace_time=15
        )

    def handleTelemetry(self):
        cpuUtilPct = self.cpuUtilTask.getTelemetryValue()
        memUtilPct = self.memUtilTask.getTelemetryValue()

        logging.debug(
            'CPU utilization is %s percent, and memory utilization is %s percent.',
            str(cpuUtilPct),
            str(memUtilPct)
        )

    def setDataMessageListener(self, listener: IDataMessageListener) -> bool:
        if listener is not None and isinstance(listener, IDataMessageListener):
            self.dataMsgListener = listener
            return True

        self.dataMsgListener = None
        return False

    def startManager(self):
        logging.info("Started SystemPerformanceManager.")
        if not self.scheduler.running:
            self.scheduler.start()

    def stopManager(self):
        logging.info("Stopped SystemPerformanceManager.")
        if self.scheduler.running:
            self.scheduler.shutdown()
    def setPollRate(self, pollRote:int) :
        if (pollRote.is_integer  == False  and self.pollRate != 0 ):
            return
        
         pollRote = configUtil.getInteger(
                    section=ConfigConst.CONSTRAINED_DEVICE,
                    key=ConfigConst.POLL_CYCLES_KEY,
                    defaultVal=ConfigConst.DEFAULT_POLL_CYCLES
                )