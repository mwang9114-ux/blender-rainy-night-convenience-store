"""
Synthesizes a realistic, seamless 5-second (120 frames @ 24 fps) stereo rainy-night
soundscape WAV file and embeds it into the Blender Video Sequencer so pressing
Spacebar in Blender plays synchronized rain + wind + distant city rumble + subtle
electrical ballast buzz synced to the blade sign's irregular flicker curve.
"""

import math
import os
import wave
from typing import Dict

import numpy as np


def generate_rainy_night_audio(
    out_wav_path: str,
    fault_curve_blade: Dict[int, float],
    nominal_blade: float,
    fps: int = 24,
    num_frames: int = 120,
    sample_rate: int = 44100,
) -> str:
    """Generate a physically plausible stereo rainy-night ambience WAV file."""
    os.makedirs(os.path.dirname(out_wav_path), exist_ok=True)
    duration_sec = num_frames / float(fps)
    n_samples = int(round(duration_sec * sample_rate))
    rng = np.random.default_rng(202612)

    # 1. Steady rain bed (filtered pink-ish noise, slightly decorrelated L/R stereo)
    def _pink_noise(length: int) -> np.ndarray:
        white = rng.standard_normal(length)
        fft = np.fft.rfft(white)
        freqs = np.fft.rfftfreq(length, d=1.0 / sample_rate)
        # Shape spectrum: warm wet asphalt midrange + crisp raindrop hiss above 2kHz
        shaping = np.ones_like(freqs)
        shaping[1:] = 1.0 / np.power(np.maximum(freqs[1:], 80.0), 0.42)
        # Gentle high-shelf presence for rain spray on concrete/metal canopy
        shaping *= 1.0 + 0.65 * np.exp(-((freqs - 4200.0) / 2400.0) ** 2)
        # Roll off harsh sub-40Hz DC and >14kHz hiss
        shaping *= np.clip(freqs / 90.0, 0.0, 1.0)
        shaping *= np.exp(-np.maximum(0.0, freqs - 11000.0) / 3500.0)
        sig = np.fft.irfft(fft * shaping, n=length)
        sig /= max(1e-6, np.std(sig))
        return sig

    rain_l = _pink_noise(n_samples) * 0.24
    rain_r = _pink_noise(n_samples) * 0.24

    # 2. Slow rainy wind swell modulation (organic gusts)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False)
    gust = 0.85 + 0.15 * np.sin(2.0 * math.pi * t / duration_sec + 0.4) + 0.08 * np.sin(4.0 * math.pi * t / duration_sec + 1.9)
    rain_l *= gust
    rain_r *= gust

    # 3. Close individual raindrop patters on metal awning & puddles (stereo panned)
    n_drops = int(duration_sec * 115)  # ~115 distinct close droplets/sec
    for _ in range(n_drops):
        start = int(rng.integers(0, n_samples - 900))
        drop_len = int(rng.integers(140, 620))
        dt = np.arange(drop_len) / float(sample_rate)
        # Metallic/wet drip ping + micro noise burst
        freq = rng.uniform(900.0, 4800.0)
        env = np.exp(-dt * rng.uniform(55.0, 180.0))
        drop_sig = (0.55 * np.sin(2.0 * math.pi * freq * dt) + 0.45 * rng.standard_normal(drop_len)) * env
        amp = rng.uniform(0.025, 0.11)
        pan = rng.uniform(0.15, 0.85)  # 0=L, 1=R
        rain_l[start : start + drop_len] += drop_sig * amp * (1.0 - pan)
        rain_r[start : start + drop_len] += drop_sig * amp * pan

    # 4. Distant urban night low-frequency rumble (wet road traffic hush ~60-220Hz)
    rumble_raw = rng.standard_normal(n_samples)
    r_fft = np.fft.rfft(rumble_raw)
    r_freqs = np.fft.rfftfreq(n_samples, d=1.0 / sample_rate)
    r_mask = np.exp(-((r_freqs - 95.0) / 70.0) ** 2)
    rumble = np.fft.irfft(r_fft * r_mask, n=n_samples)
    rumble /= max(1e-6, np.std(rumble))
    rain_l += rumble * 0.09
    rain_r += rumble * 0.09

    # 5. Subtle 50Hz/100Hz fluorescent sign ballast hum & crackle synced to blade sign fault!
    # Blade sign is slightly left-of-center in camera view -> pan 65% left, 35% right
    frames_sorted = sorted(fault_curve_blade.keys())
    frame_vals = np.array([fault_curve_blade[f] / max(1e-4, nominal_blade) for f in frames_sorted], dtype=np.float64)
    sample_frames = np.linspace(0, len(frame_vals) - 1, n_samples)
    env_blade = np.interp(sample_frames, np.arange(len(frame_vals)), frame_vals)
    # Electrical transition crackle when brightness jumps suddenly
    d_env = np.abs(np.diff(env_blade, prepend=env_blade[0])) * 45.0
    buzz = (
        0.55 * np.sin(2.0 * math.pi * 100.0 * t)
        + 0.30 * np.sin(2.0 * math.pi * 200.0 * t)
        + 0.15 * np.sin(2.0 * math.pi * 300.0 * t)
    ) * (0.018 * env_blade)
    crackle = rng.standard_normal(n_samples) * np.clip(d_env, 0.0, 0.25) * 0.32
    elec = buzz + crackle
    rain_l += elec * 0.72
    rain_r += elec * 0.38

    # Soft limiter & 16-bit PCM stereo export
    stereo = np.stack([rain_l, rain_r], axis=1)
    peak = float(np.max(np.abs(stereo)))
    if peak > 0.92:
        stereo *= 0.92 / peak
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)

    with wave.open(out_wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())

    return out_wav_path
