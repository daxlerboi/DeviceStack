import type { Profile } from './profiles';
import { connectProfileChain } from './profileGraph';

type Route = { input: GainNode; output: GainNode; nodes: AudioNode[] };

export class PlaybackEngine {
  context: AudioContext;
  buffer: AudioBuffer | null = null;
  source: AudioBufferSourceNode | null = null;
  routes = new Map<string, Route>();
  trims = new Map<string, number>();
  master: GainNode;
  activeId = 'studio';
  startedAt = 0;
  offset = 0;
  playing = false;
  loopStart = 0;
  loopEnd = 0;
  repeat = false;
  currentProfile: Profile | null = null;
  sourceGain: GainNode | null = null;
  sourceBuffer: AudioBuffer | null = null;

  constructor() {
    this.context = new AudioContext();
    this.master = this.context.createGain();
    this.master.gain.value = 0.82;
    this.master.connect(this.context.destination);
  }

  load(buffer: AudioBuffer) {
    this.stop();
    for (const route of this.routes.values()) {
      route.input.disconnect();
      route.output.disconnect();
      for (const node of route.nodes) node.disconnect();
    }
    this.buffer = buffer;
    this.currentProfile = null;
    this.offset = 0;
    this.loopStart = 0;
    this.loopEnd = buffer.duration;
    this.routes.clear();
    this.trims.clear();
    this.activeId = 'studio';
  }

  private route(profile: Profile): Route {
    const existing = this.routes.get(profile.id);
    if (existing) return existing;

    const input = this.context.createGain();
    if (profile.mono) {
      input.channelCount = 1;
      input.channelCountMode = 'explicit';
    }
    const output = this.context.createGain();
    output.gain.value =
      profile.id === this.activeId
        ? Math.pow(10, (this.trims.get(profile.id) ?? 0) / 20)
        : 0;
    const nodes = connectProfileChain(this.context, input, profile);
    nodes[nodes.length - 1].connect(output);
    output.connect(this.master);

    const route = { input, output, nodes };
    this.routes.set(profile.id, route);
    return route;
  }

  private createSource(fadeIn = false) {
    if (!this.buffer) return;
    const playbackBuffer = this.currentProfile?.renderedBuffer ?? this.buffer;
    const source = this.context.createBufferSource();
    const gain = this.context.createGain();
    source.buffer = playbackBuffer;
    source.loop = this.repeat;
    source.loopStart = this.loopStart;
    source.loopEnd = Math.min(this.loopEnd || playbackBuffer.duration, playbackBuffer.duration);
    gain.gain.value = fadeIn ? 0 : 1;
    source.connect(gain);
    for (const route of this.routes.values()) gain.connect(route.input);

    this.source = source;
    this.sourceGain = gain;
    this.sourceBuffer = playbackBuffer;
    source.onended = () => {
      if (this.source === source && !this.repeat) {
        this.playing = false;
        this.offset = this.buffer?.duration ?? 0;
        this.source = null;
        this.sourceGain = null;
        this.sourceBuffer = null;
      }
    };
    source.start(0, Math.min(this.offset, Math.max(0, playbackBuffer.duration - 0.001)));
    if (fadeIn) gain.gain.setTargetAtTime(1, this.context.currentTime, 0.006);
    this.startedAt = this.context.currentTime;
  }

  async play(profile: Profile) {
    if (!this.buffer) return;
    await this.context.resume();
    this.route(profile);
    this.currentProfile = profile;
    if (!this.playing) {
      this.createSource();
      this.playing = true;
    }
    this.switch(profile);
  }

  pause() {
    if (!this.playing) return;
    this.offset = this.position();
    this.source?.stop();
    this.source?.disconnect();
    this.sourceGain?.disconnect();
    this.source = null;
    this.sourceGain = null;
    this.sourceBuffer = null;
    this.playing = false;
  }

  stop() {
    if (this.source) {
      try { this.source.stop(); } catch { /* already stopped */ }
      this.source.disconnect();
    }
    this.sourceGain?.disconnect();
    this.source = null;
    this.sourceGain = null;
    this.sourceBuffer = null;
    this.playing = false;
    this.offset = 0;
    const now = this.context.currentTime;
    for (const route of this.routes.values()) {
      route.output.gain.cancelAndHoldAtTime(now);
      route.output.gain.setTargetAtTime(0, now, 0.015);
    }
  }

  position() {
    if (!this.buffer) return 0;
    if (!this.playing) return this.offset;
    const length = this.loopEnd - this.loopStart || this.buffer.duration;
    const elapsed = this.offset + this.context.currentTime - this.startedAt;
    return this.repeat
      ? this.loopStart + (((elapsed - this.loopStart) % length) + length) % length
      : Math.min(elapsed, this.buffer.duration);
  }

  switch(profile: Profile) {
    const wasKnown = this.routes.has(profile.id);
    const next = this.route(profile);
    const oldBuffer = this.sourceBuffer;
    const nextBuffer = profile.renderedBuffer ?? this.buffer;
    const switchBuffer = this.playing && oldBuffer !== nextBuffer;
    const switchPosition = switchBuffer ? this.position() : 0;
    const now = this.context.currentTime;
    const duration = 0.025;

    // Hold each route at its actual in-flight automation value before replacing
    // the previous ramp. This avoids jumps when users switch again mid-crossfade.
    for (const [id, route] of this.routes) {
      const parameter = route.output.gain;
      parameter.cancelAndHoldAtTime(now);
      parameter.linearRampToValueAtTime(
        id === profile.id ? Math.pow(10, (this.trims.get(id) ?? 0) / 20) : 0,
        now + duration,
      );
    }

    this.activeId = profile.id;
    const oldSource = this.source;
    const oldGain = this.sourceGain;
    if (switchBuffer) {
      this.offset = switchPosition;
      oldGain?.gain.setTargetAtTime(0, now, 0.006);
      this.currentProfile = profile;
      this.createSource(true);
      if (oldSource) {
        window.setTimeout(() => {
          try {
            oldSource.stop();
            oldSource.disconnect();
            oldGain?.disconnect();
          } catch { /* source may have ended */ }
        }, 35);
      }
    } else {
      this.currentProfile = profile;
      if (this.source && !wasKnown) this.sourceGain?.connect(next.input);
    }
  }

  setProfileTrim(profileId: string, decibels: number) {
    const safe = Math.max(-24, Math.min(12, decibels));
    this.trims.set(profileId, safe);
    const route = this.routes.get(profileId);
    if (route && profileId === this.activeId) {
      const now = this.context.currentTime;
      route.output.gain.cancelAndHoldAtTime(now);
      route.output.gain.setTargetAtTime(Math.pow(10, safe / 20), now, 0.02);
    }
  }

  setRepeat(enabled: boolean) {
    this.repeat = enabled;
    if (this.source) this.source.loop = enabled;
  }

  setLoop(start: number, end: number) {
    if (!this.buffer) return;
    this.loopStart = Math.max(0, Math.min(start, this.buffer.duration));
    this.loopEnd = Math.max(this.loopStart + 0.1, Math.min(end, this.buffer.duration));
    if (this.playing) {
      this.offset = this.position();
      this.source?.stop();
      this.source?.disconnect();
      this.sourceGain?.disconnect();
      this.source = null;
      this.sourceGain = null;
      this.createSource();
    }
  }

  dispose() {
    this.stop();
    void this.context.close();
  }
}
