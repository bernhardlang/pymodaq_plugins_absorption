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

logger = set_logger(get_module_name(__file__))

main_config = Config()
plugin_config = PluginConfig()

EXTENSION_NAME = 'Absorption'
CLASS_NAME = 'Absorption'

RAW             = 0
WITH_BACKGROUND = 1
ABSORPTION      = 2



# todo: modify the name of this class to reflect its application and change the
# name in the main method at the end of the script
class Absorption(CustomExt):

    # todo: if you wish to create custom Parameter and corresponding widgets. These will be
    # automatically added as children of self.settings. Morevover, the self.settings_tree will
    # render the widgets in a Qtree. If you wish to see it in your app, add is into a Dock
    measurement_modes = { 'Raw': RAW, 'Background Subtracted': WITH_BACKGROUND,
                          'Absorption': ABSORPTION }

    params = [
        {'name': 'back_averaging', 'title': 'Background Averaging',
         'type': 'int', 'min': 1, 'max': 1000, 'value': 100,
         'tip': 'Background Software Averaging'},
        {'name': 'ref_averaging', 'title': 'Reference Averaging',
         'type': 'int', 'min': 1, 'max': 1000, 'value': 100,
         'tip': 'Reference Software Averaging'},
        {'name': 'measurement_mode', 'title': 'Measurement Mode',
         'type': 'list', 'limits': list(measurement_modes.keys()),
         'tip': 'Measurement Mode'},
#    ]
#
#    device_params = [
        {'name': 'integration_time', 'title': 'Integration Time [ms]',
         'type': 'float', 'min': 0.001, 'max': 10000, 'value': 50,
         'tip': 'Integration time in seconds'},
        {'name': 'averaging', 'title': 'Averaging',
         'type': 'int', 'min': 1, 'max': 1000, 'value': 10,
         'tip': 'Software Averaging'},
        {'name': 'pymo_averaging', 'title': 'PyMoDAQ Averaging', 'type': 'int',
         'min': 1, 'max': 1000, 'value': 1, 'tip': 'Use PyMoDAQ Averaging'},
        ]


    # TODO settings

    def __init__(self, parent: gutils.DockArea, dashboard):
        self.detector: DAQ_Viewer = None

        self.have_background = False
        self.have_reference = False
        self.acquiring = False
        super().__init__(parent, dashboard)
        self.setup_ui()
        self.measurement_mode = \
            self.measurement_modes[self.settings['measurement_mode']]

        # keep screen geometry between runs, should be integrated into
        # PyMoDAQ settings. Is anyway kind of messy because Qt and
        # pyqtgraph don't handle the matter very consistently.
        self.settings_entries = [param['name'] for param in self.params]
        self.qt_settings = QSettings("chiphy", EXTENSION_NAME)
        self.read_settings(self.qt_settings)

        # PyMoDAQ way of doing?
        self.adjust_actions()

    def do_things_after_preset_set(self, preset_name: str):
        self.modules_manager.actuators_all = \
            self.dashboard.modules_manager.actuators_all
        self.modules_manager.detectors_all = \
            self.dashboard.modules_manager.detectors_all

        self.detector = \
            self.modules_manager.get_mod_from_name('Spectrometer',
                                                   ModuleType.Detector)
        self.detector.grab_done_signal.connect(self.take_data)
        # ok here?
        self.x_axis = Axis(label='Wavelength', units='nm',
                           data=self.detector.controller.wavelengths, index=0)

    def take_data(self, dte: DataToExport):
        self.raw_data_viewer.show_data(dte.get_data_from_dim(DataDim.Data1D)[0])

    def take_background(self):
        self.configurator.entry = 'background'
        self.configurator.execute_entry()
        if self.configurator.entry_applied:
            self.detector.snap()

    def setup_docks(self):
        # left column: essential parameters at top, small plots for dark and
        # reference signals
        # main area for current data
        self.create_dashboard_toolbar()

        # top left, essential parameters
        self.docks['settings'] = Dock('Application Settings')
        self.dockarea.addDock(self.docks['settings'])
        self.docks['settings'].addWidget(self.settings_tree)

        # main area with spectrum plot
        self.spectrum_label = DockLabel("Raw Data")
        spectrum_dock = Dock('Data', label=self.spectrum_label)
        self.docks['spectrum'] = \
            self.dockarea.addDock(spectrum_dock, "right",
                                  self.docks['settings'])
        spectrum_widget = QWidget()
        self.spectrum_viewer = Viewer1D(spectrum_widget)
        self.spectrum_viewer.toolbar.hide()
        spectrum_dock.addWidget(spectrum_widget)

        # plot for raw spectrum data and reference 
        raw_data_dock = Dock('Raw Data')
        self.docks['raw-data'] = \
            self.dockarea.addDock(raw_data_dock, "bottom",
                                  self.docks['settings'])
        raw_data_widget = QWidget()
        self.raw_data_viewer = Viewer1D(raw_data_widget)
        self.raw_data_viewer.toolbar.hide()

        raw_data_dock.addWidget(raw_data_widget)

        # plot for background 
        background_dock = Dock('Background')
        self.docks['background'] = \
            self.dockarea.addDock(background_dock, "bottom",
                                  self.docks['raw-data'])
        background_widget = QWidget()
        self.background_viewer = Viewer1D(background_widget)
        background_dock.addWidget(background_widget)
        self.background_viewer.toolbar.hide()


    def setup_actions(self):
        self.add_action('acquire', 'Acquire', 'run2',
                        "Acquire", checkable=False, toolbar=self.toolbar)
        self.add_action('stop', 'Stop', 'stop2',
                        "Stop", checkable=False, toolbar=self.toolbar)
        self.add_action('background', 'Take Background', 'brightness_3',
                        "Take Background", checkable=False, toolbar=self.toolbar)
        self.add_action('reference', 'Take Reference', 'lightbulb',
                        "Take Reference", checkable=False, toolbar=self.toolbar)
        self.add_action('save', 'Save', 'SaveAs', "Save current data",
                        checkable=False, toolbar=self.toolbar)        
        self.add_action('show', 'Show/hide', 'read2', "Show Hide DAQViewer",
                        checkable=True, toolbar=self.toolbar)
        self._actions["stop"].setEnabled(False)

    def connect_things(self):
        #self.quit_action.triggered.connect(self.mainwindow.close)
        # self.connect_action('save', self.save_current_data)
        self.connect_action('show', self.show_detector)
        self.connect_action('acquire', self.start_acquiring)
        self.connect_action('stop', self.stop_acquiring)
        self.connect_action('background', self.take_background)
        self.connect_action('reference', self.take_reference)
        pass


    def setup_menu(self, menubar: QtWidgets.QMenuBar = None):
        file_menu = self.mainwindow.menuBar().addMenu('File')
        self.affect_to('save', file_menu)

        file_menu.addSeparator()
        #self.quit_action = file_menu.addAction("Quit", QKeySequence('Ctrl+Q'))

    def value_changed(self, param):
        if param.name() == "integration_time":
            self.detector.settings.child('detector_settings',
                                         'integration_time') \
                                  .setValue(param.value())
            # background and reference should be measurement with the same i.t.
            if self.measurement_mode in [WITH_BACKGROUND, ABSORPTION]:
                self.detector.stop()
            self.have_background = False
            self.have_reference = False
            self.adjust_actions()

        if param.name() == "averaging":
            self.average = param.value()
        if param.name() == "pymo_averaging":
            self.detector.settings.child('main_settings', 'Naverage') \
                                         .setValue(param.value())
        elif param.name() == "back_averaging":
            self.background_average = param.value()
        elif param.name() == "measurement_mode":
            self.measurement_mode = self.measurement_modes[param.value()]

        if hasattr(self, 'measurement_mode'):
            self.adjust_operation()
            self.adjust_actions()

    def quit_fun(self):
        self.write_settings(self.qt_settings)

    def read_settings(self, qt_settings):
        geometry = self.qt_settings.value("geometry", QtCore.QByteArray())
        self.mainwindow.restoreGeometry(geometry)
        state = self.qt_settings.value("dockarea", None)
        if state is not None:
            try:
                self.dockarea.restoreState(state)
            except: # pyqtgraph's state restoring is not very fail safe
                # erease inconsistent settings in case pyqtgraph trips
                self.qt_settings.setValue("dockarea", None)

        # Retrieve spacing of first column in case the user has made it fully
        # visible in a previous run of the program.
        header = self.qt_settings.value("settings-header-0", None)
        if header is not None:
            self._settings_tree.widget.header().resizeSection(0, int(header))

        for name in self.settings_entries:
            value = qt_settings.value(name, None)
            if value is not None:
                self.settings[name] = value
        
    def write_settings(self, qt_settings):
        qt_settings.setValue("geometry", self.mainwindow.saveGeometry())
        qt_settings.setValue("dockarea", self.dockarea.saveState())
        qt_settings.setValue("settings-header-0",
                             self._settings_tree.widget.header().sectionSize(0))
        for name in self.settings_entries:
            qt_settings.setValue(name, self.settings[name])
        
    def show_detector(self, status):
        self.daq_viewer_area.setVisible(status)

    def adjust_operation(self):
        """Stop acquisition if background / reference is missing but needed"""
        if self.measurement_mode < WITH_BACKGROUND:
            dock_title = "Raw Data"
        else:
            dock_title = "Absorption" if self.measurement_mode == ABSORPTION \
                else "Background Subtracted Data"
            if not self.have_background:
                self.detector.stop()
            elif self.measurement_mode == ABSORPTION and not self.have_reference:
                self.detector.stop()

        self.spectrum_label.setText(dock_title)

    def adjust_actions(self):
        """Disable actions which need other actions to be performed first.
        A reference can only be taken when a background has been measured.
        Acquisition in absorption mode needs a reference (and therefore also
        a background).
        """
        if self.measurement_mode == RAW:
            self._actions["acquire"].setEnabled(True)
            self._actions["background"].setEnabled(False)
            self._actions["reference"].setEnabled(False)
        if self.measurement_mode == WITH_BACKGROUND:
            self._actions["acquire"].setEnabled(self.have_background)
            self._actions["background"].setEnabled(True)
            self._actions["reference"].setEnabled(False)
        if self.measurement_mode == ABSORPTION:
            self._actions["acquire"].setEnabled(self.have_reference)
            self._actions["background"].setEnabled(True)
            self._actions["reference"].setEnabled(self.have_background)

    def average_data(self, sum_data, squares_data, samples):
        mean = sum_data / samples
        error = np.sqrt((samples * squares_data - sum_data**2)
                        / (samples**2 * (samples - 1)))
        return mean, error

    def accumulate_data(self, data, n_samples):
        if n_samples:
            self.sum_data += data
            self.squares_data += data**2
        else:
            self.sum_data = data
            self.squares_data = data**2
        return n_samples + 1

    def take_data(self, data: DataToExport):
        self.n_samples = self.accumulate_data(data[0][0], self.n_samples)
        if self.n_samples <= self.n_average:
            return

        self.mean_raw, self.error_raw = \
            self.average_data(self.sum_data, self.squares_data, self.n_samples)
        self.n_samples = 0

        if self.measurement_mode == RAW:
            self.show_data(self.mean_raw, self.error_raw, 'raw')
            return

        self.mean_signal = self.mean_raw - self.background
        self.error_signal = np.sqrt(self.error_raw**2 + self.error_background**2)
        if self.measurement_mode == WITH_BACKGROUND:
            self.show_data(self.mean_signal, self.error_signal, 'signal',
                           self.mean_raw)
        else: # self.measurement_mode == ABSORPTION:
            valid_mask = \
                np.logical_and(self.mean_signal > 0, self.reference_valid_mask)
            self.absorption = \
                np.where(valid_mask,
                         -np.log10(self.mean_signal / self.reference), 0)
            self.error_absorption = \
                1 / np.log(10) \
                * np.sqrt((self.error_raw / self.mean_signal)**2
                          + ((self.error_reference + self.error_background)
                             / self.reference)**2
                          + (1 / self.mean_signal - 1 / self.reference)**2
                            * self.error_background)

            self.show_data(self.absorption, self.error_absorption, 'absorption',
                           self.mean_raw, self.reference)

    def show_data(self, mean, error, name, raw=None, reference=None):
        dfp = DataFromPlugins(name=name, data=[mean, error], dim='Data1D',
                              labels=[name, 'error'], axes=[self.x_axis])
        self.spectrum_viewer.show_data(dfp)
        if raw is not None:
            data = [raw]
            labels = ['raw signal']
            if reference is not None:
                data.append(reference)
                labels.append('reference')
            dfp = DataFromPlugins(name='raw', data=data, dim='Data1D',
                                  labels=labels, axes=[self.x_axis])
            self.raw_data_viewer.show_data(dfp)

    def start_acquiring(self):
        """Start acquisition"""

        self.docks['settings'].setEnabled(False)
        self._actions["acquire"].setEnabled(False)
        self._actions["stop"].setEnabled(True)
        self.acquiring = True
        self.n_average = self.settings.child('averaging').value()
        self.n_samples = 0
        self.detector.grab()

    def stop_acquiring(self):
        self.docks['settings'].setEnabled(True)
        self._actions["acquire"].setEnabled(True)
        self._actions["stop"].setEnabled(False)
        self.acquiring = False
        self.detector.stop_grab()

    def take_background(self):
        """Grab one background spectrum."""

        if hasattr(self.detector.controller, "set_shutter_value"):
            self.detector.controller.set_shutter_value('dark', 0)

        self.n_back = self.settings.child('back_averaging').value()
        for i in range(0, self.n_back):
            background,timestamp = self.detector.controller.grab_spectrum()
            self.accumulate_data(background, i)
        self.background, self.error_background = \
            self.average_data(self.sum_data, self.squares_data, self.n_back)
        self.have_background = True
        self.adjust_actions()
# temp, move this to take data, recover wl from plugin data
        dfp = DataFromPlugins(name='Spectrograph',
                              data=[self.background, self.error_background],
                              dim='Data1D', labels=['background', 'error'],
                              axes=[self.x_axis])
        self.spectrum_viewer.show_data(dfp)
        self.background_viewer.show_data(dfp)
        if hasattr(self.detector.controller, "set_shutter_value"):
            self.detector.controller.set_shutter_value('dark', 1200)

    def take_reference(self):
        """Grab one reference spectrum."""

        self.detector.controller.with_sample = False

        self.n_ref = self.settings.child('ref_averaging').value()

        for i in range(0, self.n_back):
            reference,timestamp = self.detector.controller.grab_spectrum()
            self.accumulate_data(reference, i)
        self.reference, self.error_reference = \
            self.average_data(self.sum_data, self.squares_data, self.n_ref)
        self.reference -= self.background

        self.reference_valid_mask = self.reference > 0
        self.have_reference = True
        self.adjust_actions()
        dfp = DataFromPlugins(name='Spectrograph',
                              data=[self.reference, self.error_reference],
                              dim='Data1D', labels=['reference', 'error'],
                              axes=[self.x_axis])
        self.spectrum_viewer.show_data(dfp)
        dfp = DataFromPlugins(name='Spectrograph',
                              data=[self.reference, self.error_reference],
                              dim='Data1D', labels=['reference', 'error'],
                              axes=[self.x_axis])
        self.raw_data_viewer.show_data(dfp)

        self.detector.controller.with_sample = True

    def save_current_data(self):
        """Save dat currently displayed on the main plot."""
        directory = self.qt_settings.value('data-dir', None)
        if directory is None:
            directory = "."
        result = QFileDialog.getSaveFileName(caption="Save Data", dir=directory,
                                             filter="*.csv")
        if result is None or not len(result[0]):
            return

        self.qt_settings.setValue('data-dir', path.dirname(result[0]))

        wavelengths = self.detector.controller.wavelengths
        with open(result[0], "wt") as csv_file:
            writer = csv.writer(csv_file, delimiter=self.delimiter,
                                quotechar='|', quoting=csv.QUOTE_MINIMAL)
            if self.measurement_mode == RAW or not self.have_background:
                writer.writerow(['wavelength', 'raw data', 'error'])
                for i,wl in enumerate(wavelengths):
                    writer.writerow(['%.1f' % wl, '%.3f' % self.mean_raw[i],
                                    '%.3f' % self.error_raw[i]])
                return

            if self.measurement_mode == WITH_BACKGROUND \
               or not self.have_reference:
                writer.writerow(['wavelength', 'raw data', 'error raw',
                                 'background', 'error background',
                                 'background subtracted', 'error'])
                for i,wl in enumerate(wavelengths):
                    writer.writerow(['%.1f' % wl, '%.3f' % self.mean_raw[i],
                                     '%.1f' % self.error_raw[i],
                                     '%.1f' % self.background[i],
                                     '%.1f' % self.error_background[i],
                                     '%.1f' % self.mean_signal[i],
                                     '%.1f' % self.error_signal[i]])
                return

            # self.measurement_mode == ABSORPTION
            writer.writerow(['wavelength', 'raw data', 'error raw', 'background',
                             'error background', 'reference', 'error reference',
                             'absorption', 'error'])
            for i,wl in enumerate(wavelengths):
                writer.writerow(['%.1f' % wl, '%.3f' % self.mean_raw[i],
                                 '%.3f' % self.error_raw[i],
                                 '%.3f' % self.background[i],
                                 '%.3f' % self.error_background[i],
                                 '%.3f' % self.reference[i],
                                 '%.3f' % self.error_reference[i],
                                 '%.6f' % self.absorption[i],
                                 '%.6f' % self.error_absorption[i]])

def main():
    import sys
    from pymodaq_gui.qt_utils import mkQApp
    from pymodaq.dashboard import create_load_dashboard
    from pymodaq.utils.gui_utils.loader_utils import create_extension
    app = mkQApp(EXTENSION_NAME)

    win, dashboard = create_load_dashboard()
    win.mainwindow.setVisible(False)

    win_ext, scan = create_extension(dashboard, Absorption)
    win_ext.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()

