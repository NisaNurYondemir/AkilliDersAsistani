import type { DocumentPickerAsset } from 'expo-document-picker';
import { Platform } from 'react-native';

import { callApi } from './api';
import { supabase } from './supabase';

export const BUCKET = 'ders-dosyalari';
export const ACCEPTED_TYPES = [
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
];
const MAX_BYTES = 50 * 1024 * 1024;

/** Dosya adını depo yolu için güvenli hale getirir (Türkçe harfleri sadeleştirir). */
export function safeName(name: string): string {
  const map: Record<string, string> = { ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', Ç: 'C', Ğ: 'G', İ: 'I', Ö: 'O', Ş: 'S', Ü: 'U' };
  return name
    .replace(/[çğıöşüÇĞİÖŞÜ]/g, (c) => map[c] ?? c)
    .replace(/[^A-Za-z0-9._-]+/g, '_')
    .slice(-100);
}

export async function uploadDocument(courseId: string, userId: string, asset: DocumentPickerAsset) {
  const lower = asset.name.toLowerCase();
  if (!lower.endsWith('.pdf') && !lower.endsWith('.pptx')) {
    throw new Error('Yalnızca PDF ve PPTX dosyaları yüklenebilir.');
  }
  if (asset.size && asset.size > MAX_BYTES) {
    throw new Error('Dosya 50 MB sınırını aşıyor.');
  }

  const body =
    Platform.OS === 'web' && asset.file ? asset.file : await (await fetch(asset.uri)).arrayBuffer();
  const path = `${userId}/${courseId}/${Date.now()}-${safeName(asset.name)}`;
  const contentType = lower.endsWith('.pdf') ? ACCEPTED_TYPES[0] : ACCEPTED_TYPES[1];

  const up = await supabase.storage.from(BUCKET).upload(path, body, { contentType });
  if (up.error) throw new Error(`Yükleme başarısız: ${up.error.message}`);

  const ins = await supabase
    .from('documents')
    .insert({ course_id: courseId, user_id: userId, file_name: asset.name, storage_path: path })
    .select('id')
    .single();
  if (ins.error) throw new Error(ins.error.message);

  await callApi(`/documents/${ins.data.id}/process`, { method: 'POST' });
  return ins.data.id as string;
}
