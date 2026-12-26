import Svg, { Path } from 'react-native-svg';

/** 24x24 çizgi simgeler. */
const PATHS = {
  back: 'M15 18l-6-6 6-6',
  next: 'M9 18l6-6-6-6',
  down: 'M6 9l6 6 6-6',
  close: 'M18 6L6 18M6 6l12 12',
  check: 'M20 6L9 17l-5-5',
  minus: 'M5 12h14',
  plus: 'M12 5v14M5 12h14',
  upload: 'M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 001 1h14a1 1 0 001-1v-3',
  file: 'M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8zM14 3v5h5M9 13h6M9 17h4',
  chat: 'M21 12a8 8 0 01-8 8H4l2-3a8 8 0 1115-5z',
  send: 'M5 12h14M13 6l6 6-6 6',
  quiz: 'M9 11l2 2 4-4M5 3h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2z',
  cards: 'M8 7h11a2 2 0 012 2v9a2 2 0 01-2 2H8a2 2 0 01-2-2V9a2 2 0 012-2zM3 15V6a3 3 0 013-3h10',
  pen: 'M12 20h9M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4z',
  book: 'M12 6c-2-1.5-5-2-9-2v14c4 0 7 .5 9 2 2-1.5 5-2 9-2V4c-4 0-7 .5-9 2zM12 6v14',
  map: 'M12 8a3 3 0 100-6 3 3 0 000 6zM5 22a3 3 0 100-6 3 3 0 000 6zM19 22a3 3 0 100-6 3 3 0 000 6zM10.5 7.5L6.5 16.5M13.5 7.5l4 9',
  calendar: 'M5 5h14a2 2 0 012 2v12a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2zM3 10h18M8 3v4M16 3v4',
  flame: 'M12 3c1 4 6 6 6 11a6 6 0 01-12 0c0-2 1-3.500 2-4.500 0 2 1 3 2 3 0-4 0-7 2-9.500z',
  chart: 'M5 20v-7M12 20V5M19 20v-10',
  trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
  refresh: 'M20 11A8 8 0 006 6.500L4 9M4 4v5h5M4 13a8 8 0 0014 4.500l2-2.500M20 20v-5h-5',
  spark: 'M12 3l2 6.500L20 12l-6 2.500L12 21l-2-6.500L4 12l6-2.500z',
  move: 'M5 12h14M15 8l4 4-4 4M5 5v14',
  bell: 'M18 9a6 6 0 10-12 0c0 6-2 7-2 7h16s-2-1-2-7M10 20a2 2 0 004 0',
  flag: 'M5 21V4M5 4h12l-2 4 2 4H5',
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18, color = '#6A56A3', width = 2 }: { name: IconName; size?: number; color?: string; width?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path d={PATHS[name]} stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}
