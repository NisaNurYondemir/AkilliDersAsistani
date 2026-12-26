import type { Level, PlanKind } from './types';

/** Çok açık pastel zeminler; üzerindeki yazı aynı rengin okunur koyu tonu. */
export const tints = {
  mavi: { bg: '#EDF4FE', line: '#D3E3F9', fill: '#A9C8F0', ink: '#41679C' },
  yesil: { bg: '#EAF7F0', line: '#CDEADB', fill: '#A3D8BD', ink: '#36735A' },
  pembe: { bg: '#FDEFF4', line: '#F8D7E3', fill: '#F2B5CB', ink: '#A04F72' },
  mor: { bg: '#F3EFFC', line: '#E0D7F6', fill: '#C6B6EE', ink: '#6A56A3' },
  kirmizi: { bg: '#FDEEEC', line: '#F8D3CE', fill: '#F0AFA6', ink: '#A8483C' },
} as const;
export type Tint = keyof typeof tints;

export const colors = {
  bg: '#FBFAFE',
  card: '#FFFFFF',
  text: '#3B4058',
  muted: '#6B7191',
  border: '#ECE9F5',
  primary: '#6A56A3',
  danger: '#A8483C',
  success: '#36735A',
};

export const font = { n: 'Nunito_500Medium', m: 'Nunito_700Bold', b: 'Nunito_800ExtraBold' } as const;

export const levelTint: Record<Level, Tint> = { zayif: 'pembe', orta: 'mor', iyi: 'yesil' };
export const kindTint: Record<PlanKind, Tint | null> = { calisma: 'mavi', test: 'pembe', tekrar: 'mor', bos: null };
const ORDER: Tint[] = ['mor', 'yesil', 'pembe', 'mavi'];
export const tintAt = (i: number): Tint => ORDER[i % ORDER.length];
