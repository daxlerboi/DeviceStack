import { describe, expect, it } from 'vitest';
import { buildDriveCurve } from './profileGraph';

describe('buildDriveCurve', () => {
  it('returns a finite, symmetric, monotonic curve', () => {
    const curve = buildDriveCurve(0.35);
    expect(curve).toHaveLength(2048);
    expect(Array.from(curve).every(Number.isFinite)).toBe(true);
    expect(curve[0]).toBeCloseTo(-1, 5);
    expect(curve[curve.length - 1]).toBeCloseTo(1, 5);
    for (let i = 1; i < curve.length; i += 1) {
      expect(curve[i]).toBeGreaterThanOrEqual(curve[i - 1]);
    }
    for (let i = 0; i < curve.length; i += 1) {
      expect(curve[i]).toBeCloseTo(-curve[curve.length - 1 - i], 5);
    }
  });

  it('keeps the output bounded for high drive values', () => {
    const curve = buildDriveCurve(1);
    expect(Math.min(...curve)).toBeGreaterThanOrEqual(-1);
    expect(Math.max(...curve)).toBeLessThanOrEqual(1);
  });
});
