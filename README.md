# Akıllı Ders Asistanı

Ders PDF'lerini ve slaytlarını yükleyip sorulara kaynak sayfasıyla cevap alan, otomatik flashcard ve çoktan seçmeli test üreten, yanlış yapılan konuları takip eden sınav hazırlık asistanı. Yapay Zeka dersi dönem projesi.

## Yapı

| Klasör | İçerik |
| --- | --- |
| `app/` | Web, iOS ve Android uygulaması (Expo, React Native, TypeScript) |
| `server/` | Yapay zeka sunucusu (Python, FastAPI) |
| `supabase/migrations/` | Veritabanı şeması (PostgreSQL + pgvector) |

## Kurulum

### 1. Supabase

1. [supabase.com](https://supabase.com) üzerinde ücretsiz bir proje açın.
2. SQL Editor'da `supabase/migrations/0001_baslangic.sql` dosyasının içeriğini çalıştırın.
3. Project Settings → API sayfasından URL, `anon` anahtarı ve `service_role` anahtarını alın.

### 2. Sunucu

```bash
cd server
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp env.example .env   # SUPABASE_URL, SUPABASE_SERVICE_KEY, ANTHROPIC_API_KEY doldurun
uvicorn app.main:app --reload   # ilk çalıştırmada embedding modeli (~1 GB) indirilir
pytest                 # testler
```

### 3. Uygulama

```bash
cd app
npm install
cp env.example .env   # EXPO_PUBLIC_SUPABASE_URL ve EXPO_PUBLIC_SUPABASE_ANON_KEY doldurun
npm run web            # tarayıcıda
npm start              # telefonda Expo Go ile QR kodu okutun
```

`service_role` ve Claude API anahtarı yalnızca sunucunun `.env` dosyasında durur; uygulamaya ve repoya girmez.

## Nasıl çalışır

1. Uygulama dosyayı Supabase deposuna yükler ve `documents` tablosuna satır ekler.
2. Sunucuya `POST /documents/{id}/process` gider; sunucu dosyayı arka planda işler:
   metni sayfa sayfa çıkarır, Claude ile konu başlıklarını bulur, metni parçalara böler,
   her parçayı vektöre çevirip sayfa numarası ve konusuyla kaydeder.
3. Uygulama dosyanın durumunu (okunuyor, konular çıkarılıyor, hazır) birkaç saniyede bir yeniler.

Kullanılan model `CLAUDE_MODEL` ayarıyla değiştirilebilir (varsayılan `claude-opus-5-5`).
