import { describe, it, expect } from 'vitest';
import { scoreTone, toSparkArray } from '../../components/relationship/RelationshipCards';

describe('scoreTone', () => {
  it('returns positive at or above 70', () => {
    expect(scoreTone(70)).toBe('positive');
    expect(scoreTone(82)).toBe('positive');
    expect(scoreTone(100)).toBe('positive');
  });
  it('returns warning in [40, 70)', () => {
    expect(scoreTone(40)).toBe('warning');
    expect(scoreTone(55)).toBe('warning');
    expect(scoreTone(69.9)).toBe('warning');
  });
  it('returns critical below 40', () => {
    expect(scoreTone(39)).toBe('critical');
    expect(scoreTone(0)).toBe('critical');
  });
});

describe('toSparkArray', () => {
  it('passes through a numeric array', () => {
    expect(toSparkArray([1, 2, 3])).toEqual([1, 2, 3]);
  });
  it('coerces numeric strings inside an array', () => {
    expect(toSparkArray(['1', '2.5'] as unknown)).toEqual([1, 2.5]);
  });
  it('parses a JSON string produced by to_json', () => {
    expect(toSparkArray('[10, 20, 30]')).toEqual([10, 20, 30]);
  });
  it('returns [] for invalid JSON', () => {
    expect(toSparkArray('not json')).toEqual([]);
  });
  it('returns [] for null/undefined/non-array', () => {
    expect(toSparkArray(null)).toEqual([]);
    expect(toSparkArray(undefined)).toEqual([]);
    expect(toSparkArray(42)).toEqual([]);
  });
  it('drops non-finite entries', () => {
    expect(toSparkArray([1, NaN, 3, Infinity])).toEqual([1, 3]);
  });
});
