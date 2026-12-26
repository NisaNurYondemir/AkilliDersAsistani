import { longDate } from '../lib/dates';
import { tints } from '../lib/theme';
import type { StudyPlan } from '../lib/types';
import { Icon } from './icon';
import { Card, IconButton, T, styles } from './ui';

/** Çalışılmayan günlerin dağıtıldığını haber verir; ders sayfasında da görünür. */
export function PlanNotice({ notice, onClose }: { notice: NonNullable<StudyPlan['notice']>; onClose: () => void }) {
  const n = notice.days.length;
  return (
    <Card tint="mavi" style={[styles.row, { alignItems: 'flex-start' }]}>
      <Icon name="calendar" color={tints.mavi.ink} />
      <T s={14} style={{ flex: 1 }}>
        {n === 1 ? `${longDate(notice.days[0])} günü çalışılmadı.` : `${n} gün çalışılmadı.`} {notice.topics} konu kalan günlere dağıtıldı, planın güncel.
      </T>
      <IconButton icon="close" label="Anladım" onPress={onClose} />
    </Card>
  );
}
