import type { Profile } from './profiles';
import { connectProfileChain } from './profileGraph';

const MAX_OFFLINE_SECONDS = 360;

export async function renderProfileOffline(
  source: AudioBuffer,
  profile: Profile,
): Promise<AudioBuffer> {
  if (source.numberOfChannels > 2) {
    throw new Error('Level matching currently supports mono or stereo audio.');
  }
  if (source.duration > MAX_OFFLINE_SECONDS) {
    throw new Error('Level matching is limited to six-minute tracks to protect browser memory.');
  }

  const channels = profile.mono ? 1 : source.numberOfChannels;
  const offline = new OfflineAudioContext(channels, source.length, source.sampleRate);
  const player = offline.createBufferSource();
  player.buffer = source;
  const input = offline.createGain();
  if (profile.mono) {
    input.channelCount = 1;
    input.channelCountMode = 'explicit';
  }
  player.connect(input);
  const nodes = connectProfileChain(offline, input, profile);
  nodes[nodes.length - 1].connect(offline.destination);
  player.start(0);
  return offline.startRendering();
}
