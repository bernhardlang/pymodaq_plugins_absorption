import numpy as np
from dataclasses import dataclass
from threading import Thread

class MockActuator:

    def __init__(self):
        self._target_value = 0
        self._current_value = 0
    
    def move_at(self, value):
        self._target_value = value
        self._current_value = value

    def get_value(self):
        return self._current_value


class MockShutter(MockActuator):

    pass


@dataclass
class MockSpectrograph:

    integration_time: float = 50
    n_pixels: int = 1024
    readout_noise: int = 4
    dark_level: float = 150
    light_level: float = 32000
    pe_per_lsb: float = 18.3
    adc_bits: int = 16
    wl_from: float = 300
    wl_to: float = 900
    absorption: float = 0.3

    def __post_init__(self):
        self.calculate_base_data()
        self.shutter_open = True
        self.with_sample = True

    def calculate_base_data(self):
        n_pix = self.n_pixels
        self.wavelengths = np.linspace(wl_from, wl_to, n_pix)
        self.pixels = np.linspace(0, n_pix - 1, n_pix)
        self.spectrum = np.exp(-((pixels - n_pix / 2) / (n_pix / 3))**4)
        self.absorption = \
            self.absorption * np.exp(-((pix - n_pix / 4) / (n_pix / 8))**2)

    def simulate_spectrum(self, shutter_open):
        time.sleep(self.integration_time)
        data = np.random.normal(loc=self.dark_level * integration, scale=readout,
                                size=self.n_pixels)
        if shutter_open:
            pe_per_lsb = self.pe_per_lsb
            light = self.spectrum * self.light_level * self.integration_time \
                * self.pe_per_lsb
            data += (data + np.random.poisson(light)) / self.pe_per_lsb
        max_adc = 1 << self.adc_bits
        data = np.where(data < max_adc, np.floor(data), max_adc)

        return data, time.time()


if __name__ == '__main__':
    import matplotlib.pyplot as plt
    spectrograph = MockSpectrograph()

    plt.plot(spectrograph.spectrum)
    plt.legend(['light spectrum'])
    plt.show()

    return
    sig_p, ref_p = spectrograph.calculate_scan(delay=0, polarizer_angle=0,
                                               excitation=True, probe=True)
    plt.plot(sig_p)
    plt.plot(ref_p)
    plt.title('Pumped')
    plt.show()

    sig_0, ref_0 = spectrograph.calculate_scan(delay=0, polarizer_angle=0,
                                         excitation=False, probe=True)
    plt.plot(sig_0)
    plt.plot(ref_0)
    plt.title('Unpumped')
    plt.show()

    sig_s, ref_s = spectrograph.calculate_scan(delay=0, polarizer_angle=0,
                                         excitation=True, probe=False)
    plt.plot(sig_s)
    plt.plot(ref_s)
    plt.title('Scatter')
    plt.show()

    sig_d, ref_d = spectrography.calculate_scan(delay=0, polarizer_angle=0,
                                         excitation=False, probe=False)
    plt.plot(sig_d)
    plt.plot(ref_d)
    plt.title('Dark')
    plt.show()

    sig_p = sig_p - sig_d.astype(float)
    sig_0 = sig_0 - sig_d.astype(float)
    ref_p = ref_p - ref_d.astype(float)
    ref_0 = ref_0 - ref_d.astype(float)
    plt.plot(sig_p)
    plt.plot(sig_0)
    plt.show()
    
    ta = -np.log10((sig_p * ref_0) / (sig_0 * ref_p))
    plt.plot(ta)
    plt.title('TA')
    plt.show()
