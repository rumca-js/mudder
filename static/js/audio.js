/**
 * Zero-asset Web Audio API synthesizer for Mudder sound effects.
 */
export class AudioEngine {
  constructor() {
    this.ctx = null;
    this.enabled = true;
  }

  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
  }

  #ensureContext() {
    if (!this.enabled) return null;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) this.ctx = new AudioCtx();
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  #tone({ freq, endFreq = freq, duration = 0.08, type = "sine", gain = 0.12, delay = 0 }) {
    const ctx = this.#ensureContext();
    if (!ctx) return;

    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const vol = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    if (endFreq !== freq) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), now + duration);
    }
    vol.gain.setValueAtTime(gain, now);
    vol.gain.exponentialRampToValueAtTime(0.001, now + duration);
    osc.connect(vol);
    vol.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration);
  }

  play(soundName) {
    if (!this.enabled || !soundName) return;

    if (soundName.endsWith(".mp3") || soundName.endsWith(".ogg") || soundName.endsWith(".wav")) {
      const audio = new Audio(`/audio/${soundName}`);
      audio.volume = 0.4;
      audio.play().catch(() => {});
      return;
    }

    switch (soundName) {
      case "step":
        this.#tone({ freq: 140, endFreq: 90, duration: 0.05, type: "triangle", gain: 0.07 });
        break;
      case "hit":
        this.#tone({ freq: 190, endFreq: 60, duration: 0.12, type: "sawtooth", gain: 0.16 });
        break;
      case "hurt":
        this.#tone({ freq: 150, endFreq: 55, duration: 0.16, type: "sawtooth", gain: 0.18 });
        break;
      case "pickup":
        this.#tone({ freq: 440, endFreq: 660, duration: 0.09, type: "sine", gain: 0.1 });
        break;
      case "potion":
        this.#tone({ freq: 520, endFreq: 880, duration: 0.16, type: "sine", gain: 0.11 });
        this.#tone({ freq: 660, endFreq: 1040, duration: 0.16, type: "triangle", gain: 0.08, delay: 0.05 });
        break;
      case "dialog":
        this.#tone({ freq: 340, endFreq: 420, duration: 0.07, type: "sine", gain: 0.07 });
        break;
      case "say":
        this.#tone({ freq: 380, endFreq: 420, duration: 0.06, type: "sine", gain: 0.06 });
        break;
      case "shout":
        this.#tone({ freq: 300, endFreq: 420, duration: 0.2, type: "sawtooth", gain: 0.1 });
        break;
      case "error":
        this.#tone({ freq: 220, endFreq: 140, duration: 0.12, type: "square", gain: 0.08 });
        break;
      case "ui":
      default:
        this.#tone({ freq: 440, endFreq: 520, duration: 0.05, type: "sine", gain: 0.06 });
        break;
    }
  }
}
