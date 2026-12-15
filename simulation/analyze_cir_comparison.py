
import numpy as np

FILE = "simulation/outputs/los_nlos_cir_comparison.npz"
C = 299_792_458.0

data = np.load(FILE)

def analyze(label, amplitudes, delays):
    amplitudes = np.asarray(amplitudes, dtype=np.float64)
    delays = np.asarray(delays, dtype=np.float64)

    power = amplitudes ** 2
    weights = power / np.sum(power)

    mean_delay = np.sum(weights * delays)
    rms_delay_spread = np.sqrt(
        np.sum(weights * (delays - mean_delay) ** 2)
    )

    strongest = np.max(amplitudes)
    first_arrival = np.min(delays)

    print(f"\n{label}")
    print("-" * 45)
    print(f"Valid paths:          {len(amplitudes)}")
    print(f"First arrival:        {first_arrival * 1e9:.3f} ns")
    print(f"Strongest amplitude:  {strongest:.6e}")
    print(f"Mean excess delay:    {(mean_delay-first_arrival)*1e9:.3f} ns")
    print(f"RMS delay spread:     {rms_delay_spread*1e9:.3f} ns")
    print(f"Maximum delay:        {np.max(delays)*1e9:.3f} ns")

    return strongest, first_arrival, rms_delay_spread

print("=" * 55)
print("AETHERSENSE - CHANNEL METRIC ANALYSIS")
print("=" * 55)

los = analyze(
    "LoS CHANNEL",
    data["los_amplitudes"],
    data["los_delays"]
)

nlos = analyze(
    "NLoS CHANNEL",
    data["nlos_amplitudes"],
    data["nlos_delays"]
)

amplitude_ratio_db = 20 * np.log10(nlos[0] / los[0])

los_distance = np.linalg.norm(
    data["tx_position"] - data["los_rx_position"]
)

nlos_distance = np.linalg.norm(
    data["tx_position"] - data["nlos_rx_position"]
)

print("\nCOMPARISON")
print("-" * 45)
print(f"Carrier frequency:          {data['frequency_hz']/1e9:.2f} GHz")
print(f"LoS geometric distance:     {los_distance:.3f} m")
print(f"NLoS geometric distance:    {nlos_distance:.3f} m")
print(f"Strongest amplitude ratio:  {amplitude_ratio_db:.3f} dB")
print(f"First-arrival difference:   {(nlos[1]-los[1])*1e9:.3f} ns")

print("\nAnalysis completed.")
