export type ExamType = 'universite' | 'yks';

export type Course = {
  id: string;
  name: string;
  exam_type: ExamType;
  created_at: string;
  documents?: { count: number }[];
};

export type DocStatus = 'yukleniyor' | 'okunuyor' | 'konular' | 'hazir' | 'hata';

export type DocumentRow = {
  id: string;
  file_name: string;
  page_count: number | null;
  status: DocStatus;
  error: string | null;
  created_at: string;
};

export type Topic = { id: string; title: string; position: number };

export const statusLabel: Record<DocStatus, string> = {
  yukleniyor: 'Yükleniyor',
  okunuyor: 'Okunuyor',
  konular: 'Konular çıkarılıyor',
  hazir: 'Hazır',
  hata: 'Hata',
};
