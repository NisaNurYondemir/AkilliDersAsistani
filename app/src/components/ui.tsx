import { type ReactNode, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  type StyleProp,
  StyleSheet,
  Text,
  type TextProps,
  type TextStyle,
  View,
  type ViewStyle,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Circle } from 'react-native-svg';

import { type Tint, colors, font, tints } from '../lib/theme';
import { Icon, type IconName } from './icon';

/** Uygulamanın tek yazı bileşeni: s = boyut, w = kalınlık, c = renk. */
export function T({ s = 15, w = 'n', c = colors.text, style, ...rest }: TextProps & { s?: number; w?: keyof typeof font; c?: string }) {
  return <Text {...rest} style={[{ fontSize: s, lineHeight: Math.round(s * 1.45), fontFamily: font[w], color: c }, style as StyleProp<TextStyle>]} />;
}

/** Üst çubuklu, kaydırılan normal sayfa. */
export function Page({ children, header, maxWidth = 1080 }: { children: ReactNode; header?: ReactNode; maxWidth?: number }) {
  const inset = useSafeAreaInsets();
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.bg }}
      contentContainerStyle={{ padding: 16, paddingTop: inset.top + 14, paddingBottom: inset.bottom + 32 }}
      keyboardShouldPersistTaps="handled"
    >
      <View style={{ width: '100%', maxWidth, alignSelf: 'center', gap: 14 }}>
        {header}
        {children}
      </View>
    </ScrollView>
  );
}

/** Çalışma ekranı: yan çubuk yok, yalnız kapatma düğmesi, ilerleme çizgisi ve içerik. */
export function Focus({
  title,
  right,
  progress,
  onClose,
  children,
  footer,
  scroll = true,
  maxWidth = 680,
}: {
  title: string;
  right?: ReactNode;
  progress?: number;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  scroll?: boolean;
  maxWidth?: number;
}) {
  const inset = useSafeAreaInsets();
  const inner: ViewStyle = { width: '100%', maxWidth, alignSelf: 'center', gap: 14 };
  return (
    <View style={{ flex: 1, backgroundColor: colors.bg, paddingTop: inset.top }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, paddingHorizontal: 16 }}>
        <IconButton icon="close" label="Kapat" onPress={onClose} />
        <T w="m" numberOfLines={1} style={{ flex: 1 }}>
          {title}
        </T>
        {right}
      </View>
      <View style={{ height: 4, backgroundColor: progress === undefined ? 'transparent' : colors.border }}>
        {progress !== undefined && <View style={{ height: 4, width: `${Math.round(progress * 100)}%`, backgroundColor: tints.mor.fill }} />}
      </View>
      {scroll ? (
        <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 16, paddingBottom: 32 }} keyboardShouldPersistTaps="handled">
          <View style={inner}>{children}</View>
        </ScrollView>
      ) : (
        <View style={{ flex: 1, paddingHorizontal: 16 }}>
          <View style={[inner, { flex: 1 }]}>{children}</View>
        </View>
      )}
      {footer && (
        <View style={{ padding: 12, paddingHorizontal: 16, paddingBottom: inset.bottom + 12 }}>
          <View style={inner}>{footer}</View>
        </View>
      )}
    </View>
  );
}

export function Card({ children, style, tint }: { children: ReactNode; style?: StyleProp<ViewStyle>; tint?: Tint }) {
  return (
    <View style={[styles.card, tint && { backgroundColor: tints[tint].bg, borderColor: tints[tint].line }, style]}>{children}</View>
  );
}

export function Button({
  title,
  onPress,
  disabled,
  busy,
  kind = 'primary',
  icon,
  tint = 'mor',
  small,
  style,
}: {
  title: string;
  onPress: () => void;
  disabled?: boolean;
  busy?: boolean;
  kind?: 'primary' | 'soft' | 'plain';
  icon?: IconName;
  tint?: Tint;
  small?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const t = tints[tint];
  const ink = kind === 'primary' ? '#352A5E' : t.ink;
  const bg = { primary: t.fill, soft: t.bg, plain: 'transparent' }[kind];
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled || busy}
      style={({ pressed }) => [
        styles.button,
        small && { paddingVertical: 7, paddingHorizontal: 12, borderRadius: 10 },
        { backgroundColor: bg, opacity: disabled ? 0.45 : pressed ? 0.75 : 1 },
        style,
      ]}
    >
      {busy ? <ActivityIndicator size="small" color={ink} /> : icon && <Icon name={icon} size={small ? 15 : 18} color={ink} />}
      <T s={small ? 13 : 15} w="m" c={ink} numberOfLines={1} style={{ flexShrink: 1 }}>
        {title}
      </T>
    </Pressable>
  );
}

export function IconButton({ icon, label, onPress, color = colors.muted, disabled }: { icon: IconName; label: string; onPress: () => void; color?: string; disabled?: boolean }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      disabled={disabled}
      hitSlop={6}
      style={({ pressed }) => [styles.iconButton, { opacity: disabled ? 0.35 : pressed ? 0.6 : 1 }]}
    >
      <Icon name={icon} color={color} />
    </Pressable>
  );
}

export function Chip({ label, active, onPress, tint = 'mor' }: { label: string; active: boolean; onPress: () => void; tint?: Tint }) {
  const t = tints[tint];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
      onPress={onPress}
      style={[styles.chip, { borderColor: active ? t.fill : colors.border, backgroundColor: active ? t.bg : colors.card }]}
    >
      <T s={14} w={active ? 'm' : 'n'} c={active ? t.ink : colors.text}>
        {label}
      </T>
    </Pressable>
  );
}

export function Tag({ label, tint }: { label: string; tint: Tint }) {
  return (
    <View style={{ backgroundColor: tints[tint].bg, borderRadius: 999, paddingHorizontal: 9, paddingVertical: 2 }}>
      <T s={12} w="m" c={tints[tint].ink}>
        {label}
      </T>
    </View>
  );
}

/** Başlığına dokununca açılan bölüm. */
export function Accordion({
  title,
  subtitle,
  right,
  left,
  children,
  initial = false,
  bare,
  tint,
}: {
  title: string;
  subtitle?: string;
  tint?: Tint;
  right?: ReactNode;
  left?: ReactNode;
  children: ReactNode;
  initial?: boolean;
  bare?: boolean;
}) {
  const [open, setOpen] = useState(initial);
  return (
    <View style={bare ? undefined : [styles.card, { padding: 0, gap: 0 }, tint && { backgroundColor: tints[tint].bg, borderColor: tints[tint].line }]}>
      <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: left ? 10 : 0 }}>
        {left}
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ expanded: open }}
          onPress={() => setOpen(!open)}
          style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10, padding: bare ? 8 : 14 }}
        >
          <View style={{ flex: 1, minWidth: 0 }}>
            <T w="m" numberOfLines={open ? undefined : 1}>
              {title}
            </T>
            {!!subtitle && (
              <T s={13} c={colors.muted} numberOfLines={open ? undefined : 1}>
                {subtitle}
              </T>
            )}
          </View>
          {right}
          <View style={{ transform: [{ rotate: open ? '180deg' : '0deg' }] }}>
            <Icon name="down" size={16} color={colors.muted} />
          </View>
        </Pressable>
      </View>
      {open && <View style={{ padding: bare ? 8 : 14, paddingTop: 0, gap: 10 }}>{children}</View>}
    </View>
  );
}

export function Checkbox({ state, label, onPress }: { state: 'on' | 'off' | 'some'; label: string; onPress: () => void }) {
  const on = state !== 'off';
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityLabel={label}
      accessibilityState={{ checked: state === 'some' ? 'mixed' : on }}
      onPress={onPress}
      hitSlop={8}
      style={{
        width: 22,
        height: 22,
        borderRadius: 7,
        borderWidth: 1.5,
        borderColor: on ? tints.mor.fill : '#CFCBE0',
        backgroundColor: on ? tints.mor.fill : colors.card,
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {on && <Icon name={state === 'some' ? 'minus' : 'check'} size={14} color="#352A5E" width={3} />}
    </Pressable>
  );
}

/** Etiketli tek seçim satırı. */
export function Choice<V extends string | number>({ label, options, value, onChange, tint = 'mor' }: { label: string; options: { id: V; label: string }[]; value: V; onChange: (v: V) => void; tint?: Tint }) {
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
      <T w="m" style={{ width: 112 }}>
        {label}
      </T>
      <View style={[styles.wrap, { flexShrink: 1 }]}>
        {options.map((o) => (
          <Chip key={o.id} label={o.label} active={value === o.id} onPress={() => onChange(o.id)} tint={tint} />
        ))}
      </View>
    </View>
  );
}

/** Kaynakta olmayan ek bilgi; her yerde aynı etiketle ayrılır. */
export function Extra({ text }: { text?: string }) {
  if (!text) return null;
  return (
    <View style={{ backgroundColor: tints.yesil.bg, borderRadius: 14, padding: 12, gap: 6, alignItems: 'flex-start' }}>
      <Tag tint="yesil" label="Genel bilgi, kaynağında yok" />
      <T style={{ lineHeight: 23 }}>{text}</T>
    </View>
  );
}

/** Artı/eksi düğmeli sayı seçimi. */
export function Stepper({ value, min, max, onChange, unit, label }: { value: number; min: number; max: number; onChange: (n: number) => void; unit: string; label: string }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <IconButton icon="minus" label={`${label}: azalt`} disabled={value <= min} onPress={() => onChange(value - 1)} />
      <T s={17} w="b" style={{ minWidth: 64, textAlign: 'center' }}>
        {value}
        {unit.startsWith('.') ? unit : ` ${unit}`}
      </T>
      <IconButton icon="plus" label={`${label}: artır`} disabled={value >= max} onPress={() => onChange(value + 1)} />
    </View>
  );
}

/** Yüzdeyi gösteren halka; pct null ise henüz veri yoktur. */
export function Ring({ pct, size = 132, label }: { pct: number | null; size?: number; label?: string }) {
  const w = size * 0.1;
  const r = (size - w) / 2;
  const len = 2 * Math.PI * r;
  const tint = pct === null ? tints.mor : pct >= 80 ? tints.yesil : pct >= 60 ? tints.mor : tints.pembe;
  return (
    <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
      <Svg width={size} height={size} style={{ position: 'absolute', transform: [{ rotate: '-90deg' }] }}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={tint.bg} strokeWidth={w} fill="none" />
        {!!pct && (
          <Circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            stroke={tint.fill}
            strokeWidth={w}
            strokeLinecap="round"
            strokeDasharray={`${(len * pct) / 100} ${len}`}
            fill="none"
          />
        )}
      </Svg>
      <T s={size * 0.22} w="b">
        {pct === null ? '–' : `%${pct}`}
      </T>
      {label && (
        <T s={12} c={colors.muted}>
          {label}
        </T>
      )}
    </View>
  );
}

export function Bar({ pct, tint }: { pct: number; tint: Tint }) {
  return (
    <View style={{ height: 6, borderRadius: 3, backgroundColor: tints[tint].bg, overflow: 'hidden' }}>
      <View style={{ width: `${pct}%`, height: 6, borderRadius: 3, backgroundColor: tints[tint].fill }} />
    </View>
  );
}

export function ErrorNote({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <View accessibilityRole="alert" style={{ backgroundColor: tints.kirmizi.bg, borderRadius: 12, padding: 12 }}>
      <T s={14} c={tints.kirmizi.ink}>
        {text}
      </T>
    </View>
  );
}

export function Loading({ text }: { text?: string }) {
  return (
    <View style={{ alignItems: 'center', gap: 12, padding: 32 }}>
      <ActivityIndicator color={tints.mor.ink} />
      {text && (
        <T c={colors.muted} style={{ textAlign: 'center' }}>
          {text}
        </T>
      )}
    </View>
  );
}

/** Tarayıcı uyarı kutusu kullanmadan, satır içinde onay isteyen bağlantı. */
export function ConfirmLink({ label, question, confirm = 'Evet, sil', onConfirm }: { label: string; question: string; confirm?: string; onConfirm: () => Promise<void> | void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  if (busy) return <ActivityIndicator color={colors.danger} />;
  if (!asking) {
    return (
      <Pressable accessibilityRole="button" onPress={() => setAsking(true)} hitSlop={8}>
        <T s={13} c={colors.muted}>
          {label}
        </T>
      </Pressable>
    );
  }
  return (
    <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
      <T s={13}>{question}</T>
      <Pressable
        accessibilityRole="button"
        hitSlop={8}
        onPress={async () => {
          setBusy(true);
          try {
            await onConfirm();
          } finally {
            setBusy(false);
            setAsking(false);
          }
        }}
      >
        <T s={13} w="m" c={colors.danger}>
          {confirm}
        </T>
      </Pressable>
      <Pressable accessibilityRole="button" onPress={() => setAsking(false)} hitSlop={8}>
        <T s={13} c={colors.muted}>
          Vazgeç
        </T>
      </Pressable>
    </View>
  );
}

export const styles = StyleSheet.create({
  card: { backgroundColor: colors.card, borderRadius: 18, borderWidth: 1, borderColor: colors.border, padding: 16, gap: 10 },
  button: { flexDirection: 'row', gap: 8, borderRadius: 14, paddingVertical: 12, paddingHorizontal: 18, alignItems: 'center', justifyContent: 'center' },
  iconButton: { width: 36, height: 36, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.card, borderWidth: 1, borderColor: colors.border },
  chip: { paddingVertical: 7, paddingHorizontal: 13, borderRadius: 999, borderWidth: 1 },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 14,
    padding: 12,
    fontSize: 16,
    fontFamily: font.n,
    color: colors.text,
    backgroundColor: colors.card,
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
});
