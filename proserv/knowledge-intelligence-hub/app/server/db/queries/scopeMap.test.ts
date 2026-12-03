/* Locks the SF-vocab → engine-node mapping used by the scope input builder. */
import { expect, test } from 'vitest';
import { toRegion, toPractice, toIndustry } from './scope';

test('region mapping: SF vocab + taxonomy long name → engine nodes', () => {
  expect(toRegion('EMEA')).toBe('Europe');
  expect(toRegion('Europe')).toBe('Europe');
  expect(toRegion('Eastern Europe, Middle East & Africa (EEMA)')).toBe('EEMA');
  expect(toRegion('EEMA')).toBe('EEMA');
  expect(toRegion('North America')).toBe('North America');
  expect(toRegion('APAC')).toBe('APAC');
  expect(toRegion('Greater China')).toBe('Greater China');
  expect(toRegion('Latin America')).toBe('Latin America');
  expect(toRegion(null)).toBeUndefined();
  expect(toRegion('Nowhere')).toBeUndefined();
});

test('practice mapping: short SF labels → engine practice names', () => {
  expect(toPractice('Strategy')).toBe('Corporate Strategy');
  expect(toPractice('Corporate Strategy')).toBe('Corporate Strategy');
  expect(toPractice('M&A / Corporate Finance')).toBe('M&A / Corporate Finance');
  expect(toPractice('Deal Advisory')).toBe('M&A / Corporate Finance');
  expect(toPractice('Operations')).toBe('Operations');
  expect(toPractice('Risk')).toBe('Risk & Compliance');
  expect(toPractice('ESG')).toBe('Sustainability / ESG');
});

test('industry mapping: exact names pass through', () => {
  expect(toIndustry('Consumer Goods & Retail')).toBe('Consumer Goods & Retail');
  expect(toIndustry('Financial Services')).toBe('Financial Services');
  expect(toIndustry('')).toBeUndefined();
});
