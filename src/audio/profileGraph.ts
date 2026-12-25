import type { Profile } from './profiles';

/** Build the shared EQ → convolution → drive chain used by live and offline audio. */
export function connectProfileChain(
  context: BaseAudioContext,
  input: AudioNode,
  profile: Profile,
): AudioNode[] {
  const nodes: AudioNode[] = [input];
  let tail: AudioNode = input;

  for (const spec of profile.filters) {
    const filter = context.createBiquadFilter();
    filter.type = spec.type;
    filter.frequency.value = spec.frequency;
    if (spec.gain !== undefined) filter.gain.value = spec.gain;
    if (spec.q !== undefined) filter.Q.value = spec.q;
    tail.connect(filter);
    tail = filter;
    nodes.push(filter);
  }

  if (profile.impulseResponse) {
    const convolver = context.createConvolver();
    convolver.normalize = false;
    convolver.buffer = profile.impulseResponse;
    tail.connect(convolver);
    tail = convolver;
    nodes.push(convolver);
  }

  if (profile.drive) {
    const shaper = context.createWaveShaper();
    shaper.curve = new Float32Array(buildDriveCurve(profile.drive));
    tail.connect(shaper);
    tail = shaper;
    nodes.push(shaper);
  }

  return nodes;
}

export function buildDriveCurve(drive: number): Float32Array {
  const curve = new Float32Array(2048);
  const amount = 1 + drive * 12;
  const normalization = Math.tanh(amount);
  for (let i = 0; i < curve.length; i += 1) {
    const x = (i * 2) / (curve.length - 1) - 1;
    curve[i] = Math.tanh(x * amount) / normalization;
  }
  return curve;
}
