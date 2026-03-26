import numpy as np
from qtpy import QtWidgets, QtCore
from qtpy.QtWidgets import QMainWindow, QWidget, QApplication, QProgressBar, \
    QFileDialog, QSplashScreen
from pyqtgraph.dockarea import DockLabel

from pymodaq_data import DataToExport, DataDim
from pymodaq_gui import utils as gutils
from pymodaq_utils.config import Config, ConfigError
from pymodaq_utils.logger import set_logger, get_module_name
from pymodaq.utils.config import get_set_preset_path
from pymodaq_gui.utils.dock import DockArea, Dock
from pymodaq_gui.plotting.data_viewers.viewer1D import Viewer1D
from pymodaq.extensions.custom_ext import CustomExt
from pymodaq.utils.managers.modules.utils import ModuleType
from pymodaq.control_modules.daq_viewer import DAQ_Viewer
from pymodaq.utils.data import DataFromPlugins, Axis
#from pymodaq.utils.data import DataToExport

from qtpy.QtCore import QByteArray, QSettings, QTimer

from pymodaq_plugins_absorption.utils import Config as PluginConfig
from pymodaq_plugins_absorption.daq_move_plugins.daq_move_AcquisitionMode \
    import acquisition_modes, ACQUIRE_SPECTRUM, ACQUIRE_BACKGROUND, \
    ACQUIRE_REFERENCE

from pymodaq_gui.state_machine.statemachine import StateMachine
from pymodaq_gui.state_machine.factory import StateMachineFactory

from pymodaq_plugins_absorption.extensions.absorption import Absorption
import yaml

logger = set_logger(get_module_name(__file__))

main_config = Config()
plugin_config = PluginConfig()

EXTENSION_NAME = 'SequencerAbsorption'
CLASS_NAME = 'SequencerAbsorption'

class SequencerAbsorption(Absorption):

    acquisition_done = Signal()
    devices_ready = Signal()
    next_step = Signal()
    scan_done = Signal()
    gui_ack = Signal()
    abort = Signal()

    def __init__(self, parent: gutils.DockArea, dashboard):
        super().__init__(parent, dashboard)

    def setup_actions(self):
        self.add_action('acquire', 'Acquire', 'run2',
                        "Acquire", checkable=False, toolbar=self.toolbar)
        self.add_action('stop', 'Stop', 'stop2',
                        "Stop", checkable=False, toolbar=self.toolbar)
        self.add_action('save', 'Save', 'SaveAs', "Save current data",
                        checkable=False, toolbar=self.toolbar)        
        self.add_action('show', 'Show/hide', 'read2', "Show Hide DAQViewer",
                        checkable=True, toolbar=self.toolbar)
        self._actions["stop"].setEnabled(False)

    def connect_things(self):
        self.connect_action('acquire', self.start_acquiring)
        self.connect_action('stop', self.stop_acquiring)

    def adjust_operation(self):
        pass

    def adjust_actions(self):
        """Disable actions which need other actions to be performed first.
        A reference can only be taken when a background has been measured.
        Acquisition in absorption mode needs a reference (and therefore also
        a background).
        """
        pass

    def state_entered(self, state: str):
        self.detector.stop_grab()
        self.n_samples = 0
        if state == 'dark':
            self.acquisition_state = ACQUIRE_DARK
        elif state == 'reference':
            self.acquisition_state = ACQUIRE_REFERENCE
        elif state == 'prepare-main-loop':
            self.acquisition_state = ACQUIRE_SPECTRUM
        elif state == 'acquisition':
            pass
        elif state == 'loop':
            QTimer.singleShot(1000, self.next_step.emit)
            return
        elif state == 'error':
            # message box -> self.error_cause
            # self.gui_ack.emit()
            return
        elif state == 'finish':
            pass
        self.configurator.entry = state
        self.configurator.execute_entry()
        if self.configurator.entry_applied:
            self.detector.grab()

    def start_acquiring(self):
        with open('absorption.yml', 'rt') as yaml_file:
            yaml_data = yaml.load(yaml_file, Loader=yaml.SafeLoader)
        self.state_machine = StateMachineFactory.from_yaml(yaml_data)
        self.state_machine.state_entered.connect(self.state_entered)
        events = {
            'acquisition-done': self.acquisition_done,
            'devices_ready':    self.devices_ready,
            'next_step':        self.next_step,
            'scan_done':        self.scan_done,
            'gui_ack':          self.gui_ack,
            'abort':            self.abort,
        }
        for name,signal in events.items():
            signal.connect(lambda: self.state_machine.take_event(name))
        self.state_machine.start()

    def start_spectrum(self):
        self.docks['settings'].setEnabled(False)
        self._actions["acquire"].setEnabled(False)
        self._actions["stop"].setEnabled(True)
        self.acquiring = True
        self.n_samples = 0
        self.detector.controller.with_sample = True
        self.configurator.entry = 'spectrum'
        self.configurator.execute_entry()
        if self.configurator.entry_applied:
            self.detector.grab()

    def stop_acquiring(self):
        self.docks['settings'].setEnabled(True)
        self._actions["acquire"].setEnabled(True)
        self._actions["stop"].setEnabled(False)
        self.acquiring = False
        self.detector.stop_grab()
        self.abort.emit()

    def error(self, cause):
        self.error_cause = cause
        self.error.emit()


def main():
    import sys
    from pymodaq_gui.qt_utils import mkQApp
    from pymodaq.dashboard import create_load_dashboard
    from pymodaq.utils.gui_utils.loader_utils import create_extension
    #from qtpy.QtCore import pyqtRemoveInputHook
    app = mkQApp(EXTENSION_NAME)

    win, dashboard = create_load_dashboard()
    win.mainwindow.setVisible(False)

    win_ext, scan = create_extension(dashboard, Absorption)
    win_ext.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()

