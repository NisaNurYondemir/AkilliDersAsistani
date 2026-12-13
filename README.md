# Akıllı Ders Asistanı

Ders PDF'lerini ve slaytlarını yükleyip sorulara kaynak sayfasıyla cevap alan, otomatik flashcard ve çoktan seçmeli test üreten, yanlış yapılan konuları takip eden sınav hazırlık asistanı. Yapay Zeka dersi dönem projesi.

Üniversite öğrencileri ve YKS'ye hazırlananlar için tasarlandı. Web, iOS ve Android'de tek kod tabanıyla çalışır, arayüz Türkçedir.

## Özellikler

- **Kaynaklı soru cevap (RAG):** derse yüklenen PDF ve slaytlardan cevap verir, her cümlenin altında dosya adı ve sayfa numarası yazar; tıklanınca sayfa, alıntı sarıyla vurgulanmış hâlde açılır.
- **Taranmış PDF okuma (OCR):** metni seçilemeyen sayfalar Tesseract (Türkçe) ile otomatik okunur.
- **Çoktan seçmeli test:** üniversite için 4, YKS için 5 şıklı sorular; sınav modu (sonuç sonda) ve çalışma modu (anında geri bildirim).
- **Yanlış konu takibi:** her konunun başarısı ölçülür, zayıf konulardan yeni test üretilir.
- **Flashcard ve aralıklı tekrar:** kartlar 1, 3 ve 7 gün sonra tekrar gelir; internet yokken de çalışır.
- **Açık uçlu sorular:** öğrencinin yazdığı cevap 100 üzerinden puanlanır, eksikler ve örnek cevap gösterilir.
- **Özet ve kavram haritası:** her dosya için sayfa numaralı özet, dersin konularını bağlayan kavram haritası.
- **Çalışma takvimi:** sınav tarihine kadar konular günlere dağıtılır, zayıf konular daha sık gelir.
- **İlerleme paneli:** günlük çalışma serisi, haftalık karşılaştırma, konu başarı çubukları.
- **Tekrar hatırlatması:** telefonda seçilen saatte bildirim.

## Kullanılan teknolojiler

| Katman | Teknoloji |
| --- | --- |
| Uygulama | Expo (React Native), TypeScript, expo-router; web, iOS, Android |
| Sunucu | Python, FastAPI |
| Dil modeli | Google Gemini (`gemini-2.5-flash`, ücretsiz katman, `google-genai` SDK) |
| Vektör arama | PostgreSQL 16 + pgvector (Docker) |
| Metin vektörleri | fastembed, `paraphrase-multilingual-mpnet-base-v2` (çok dilli, 768 boyut, yerelde çalışır) |
| Belge okuma | PyMuPDF (PDF), python-pptx (slayt), Tesseract OCR (Türkçe) |
| Giriş | scrypt ile şifre özeti + JWT |
| Test | pytest, gerçek PostgreSQL üzerinde |

## Mimari

```mermaid
flowchart LR
  A["Expo uygulaması<br/>(web, iOS, Android)"] -- REST --> B["FastAPI sunucusu"]
  B --> C[("PostgreSQL + pgvector<br/>Docker, port 5433")]
  B --> D["Google Gemini API"]
  B --> E["PyMuPDF, python-pptx,<br/>Tesseract OCR"]
  B --> F["fastembed<br/>metin vektörleri"]
```

Uygulama yalnızca sunucuyla konuşur. Dosyalar sunucuda saklanır, metin sayfa sayfa çıkarılıp parçalara bölünür ve vektörleriyle birlikte veritabanına yazılır. Soru geldiğinde en yakın parçalar bulunur ve Gemini yalnızca bu parçalardan, kaynak göstererek cevap üretir.

## Ekran görüntüleri

| Çalışma takvimi | İlerleme paneli | Dosya özeti |
| --- | --- | --- |
| ![Çalışma takvimi](docs/ekran-goruntuleri/03_takvim.png) | ![İlerleme paneli](docs/ekran-goruntuleri/11_ilerleme.png) | ![Dosya özeti](docs/ekran-goruntuleri/04_ozet.png) |

| Açık uçlu soru sonucu | Çevrimdışı flashcard | Kavram haritası |
| --- | --- | --- |
| ![Açık uçlu soru sonucu](docs/ekran-goruntuleri/07_acik_sonuc.png) | ![Çevrimdışı flashcard](docs/ekran-goruntuleri/08_kart_cevrimdisi.png) | ![Kavram haritası](docs/ekran-goruntuleri/12_harita.png) |

## Yapı

| Klasör | İçerik |
| --- | --- |
| `app/` | Web, iOS ve Android uygulaması (Expo, React Native, TypeScript) |
| `server/` | Python sunucusu (FastAPI): giriş, dersler, dosya işleme, yapay zeka |
| `db/init/` | Veritabanı şeması (PostgreSQL 16 + pgvector) |
| `docker-compose.yml` | Veritabanını Docker'da çalıştırır |

## Çalıştırma (Windows, PowerShell)

```powershell
# 1. Veritabanı (proje klasöründe, Docker Desktop açıkken)
docker compose up -d

# 2. Sunucu (server klasöründe)
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy env.example .env        # JWT_SECRET ve GEMINI_API_KEY doldurun
uvicorn app.main:app --reload --host 0.0.0.0

# 3. Uygulama (app klasöründe, ikinci terminal)
npm install
copy env.example .env
npm run web
```

İlk dosya yüklendiğinde sunucu metin modelini (~1 GB) indirir. Yüklenen dosyalar `server/uploads` klasöründe durur.

## Nasıl çalışır (ayrıntılı)

1. Uygulama dosyayı `POST /courses/{id}/documents` ile sunucuya gönderir.
2. Sunucu dosyayı diske kaydeder ve arka planda işler: metni sayfa sayfa çıkarır, dil modeliyle konu başlıklarını bulur, metni parçalara böler, her parçayı vektöre çevirip sayfa numarası ve konusuyla PostgreSQL'e (pgvector) kaydeder.
3. Uygulama dosyanın durumunu (okunuyor, konular çıkarılıyor, hazır) birkaç saniyede bir yeniler.
4. **Soru sor:** soru vektöre çevrilir, en yakın 5 parça bulunur, dil modeli yalnızca bu parçalardan cevap yazar; her cümlenin altında dosya adı ve sayfa vardır, tıklanınca sayfa alıntı vurgulu açılır.
5. **Test çöz:** seçilen konulardan (seçilmezse tüm konulara dengeli dağıtılarak) rastgele parçalar alınır, dil modeli bunlardan üniversite derslerinde 4, YKS derslerinde 5 şıklı sorular yazar. Sunucu her soruyu denetler (şık sayısı, tekrar eden şık, geçersiz cevap) ve doğru cevabın yeri hep aynı olmasın diye şıkları karıştırır. Doğru cevap, test bitene (sınav modu) ya da soru cevaplanana (çalışma modu) kadar uygulamaya gönderilmez. "Bu soru hatalı" denen sorular puana ve konu takibine sayılmaz.
6. **Konu başarısı:** her konunun son 10 cevabına bakılır; %60 altı zayıf, %60-80 orta, %80 üstü iyi. "Zayıf konulardan test" seçilince soruların yarısı zayıf konulardan gelir.
7. **Flashcard:** dosya işlendikten sonra her konu için 5-8 kart arka planda hazırlanır (her kartta kaynak sayfa var). "Biliyorum" denen kart 1, 3 ve 7 gün sonra tekrar gelir, üst üste 3 kez bilinen kart öğrenilmiş sayılır. "Tekrar göster" denen kart aynı oturumun sonuna eklenir. Testte yanlış yapılan konunun kartları ertesi günün tekrarına eklenir.

8. **Çalışma takvimi:** ders sayfasından sınav tarihi girilir. Sunucu kalan günlere konuları dağıtır; zayıf ve henüz çözülmemiş konular daha sık gelir, son gün genel tekrardır. Her günün kartında o gün bekleyecek flashcard sayısı ve bugünün konularından test, kart ve açık uçlu soru düğmeleri vardır.
9. **İlerleme paneli:** günlük çalışma serisi (test, açık uçlu soru ya da kart tekrarı yapılan günler), son 7 günün grafiği, bu hafta ile geçen haftanın karşılaştırması, zayıf konular ve konu başarı çubukları.
10. **Özet ve kavram haritası:** her dosya için kısa özet, önemli noktalar ve temel kavramlar sayfa numaralarıyla çıkarılır (tıklanınca o sayfa açılır). Kavram haritası dersin konularını ve önemli kavramları bağlantılarıyla çizer. İkisi de bir kez üretilip saklanır, "yeniden çıkar" denmedikçe Gemini kotası harcamaz.
11. **Açık uçlu sorular:** materyalden bir soru üretilir, öğrenci cevabını kendi cümleleriyle yazar. Dil modeli cevabı 100 üzerinden puanlar, doğru yazılanları ve eksikleri ayrı listeler, örnek cevabı ve kaynak sayfayı gösterir. 60 ve üstü konu başarısına doğru, altı yanlış olarak sayılır ve o konunun kartları ertesi güne eklenir.
12. **Tekrar hatırlatması (yalnız telefonda):** Derslerim ekranının altından açılır, saat seçilir (9, 13, 19, 21). O saatte tekrar bekleyen kart varsa telefon bildirim gösterir; bildirime dokununca ilgili dersin kartları açılır. Web tarayıcısında bildirim yoktur.
13. **Çevrimdışı flashcard:** kart ekranı her açıldığında kartlar cihaza kaydedilir. İnternet yokken kayıtlı kartlarla çalışılır, yapılan tekrarlar cihazda bekler ve internet gelince ekran tekrar açıldığında sunucuya, tekrarın yapıldığı saatle gönderilir.

Veritabanı değişiklikleri (`db/init/002_surum2.sql`) sunucu her açıldığında otomatik uygulanır; eski veritabanını silmenize gerek yoktur.

Dil modeli Google Gemini'nin ücretsiz katmanıdır (`GEMINI_MODEL`, varsayılan `gemini-2.5-flash`). Ücretsiz API anahtarı [aistudio.google.com](https://aistudio.google.com) adresinden alınır ve `server/.env` içindeki `GEMINI_API_KEY` satırına yazılır.

## Demo hesabı (sunum için)

Sunucu klasöründe, sanal ortam açıkken:

```powershell
python -m scripts.demo_verisi
```

Bu komut `demo/` klasörüne iki örnek ders PDF'i yazar (Hafta 3 normal, Hafta 5 taranmış) ve `demo@ornek.com` / `demo1234` hesabını kurar. Hesapta "Yapay Zeka (Demo)" dersi, 7 konu, her konu için flashcard'lar yanlışları olan bitmiş bir sınav, son 5 güne yayılmış kart tekrarları (ilerleme panelinde 5 günlük seri) ve 14 gün sonraya sınav tarihi hazır gelir; "A* ve sezgisel fonksiyonlar" konusu zayıf görünür. Konu başlıkları ve kartlar hazır verildiği için bu adım Gemini kotası harcamaz. Komut her çalıştığında demo hesabını sıfırlar.

Sunumda canlı göstermek için: "A* algoritması hangi düğümü seçer?" diye sorup kaynağa tıklayın, sonra "Zayıf konulardan test" ile çalışma modunda birkaç soru çözün. Bu ikisi Gemini ile canlı çalışır. `demo/` klasöründeki PDF'leri yeni bir derse yükleyerek taranmış PDF okumayı da gösterebilirsiniz.

## Taranmış PDF (OCR)

Metni seçilemeyen, taranmış ya da fotoğraftan oluşan PDF sayfaları otomatik olarak okunur. Bunun için ayrıca bir şey kurmanız gerekmez: sunucu, PyMuPDF'in içindeki Tesseract motorunu projeyle gelen Türkçe dil dosyasıyla (`server/tessdata/tur.traineddata`) kullanır. Okuma sırasında ders panelinde "Taranmış sayfalar okunuyor: 12/80" gibi bir ilerleme görünür. Bir sayfa birkaç saniye sürer, 100 sayfalık bir tarama birkaç dakika alabilir.

Kaynak görüntüleyici taranmış sayfalarda da alıntıyı sarıyla işaretler ve sayfanın OCR ile okunduğunu belirtir.

`server/.env` içindeki `OCR_ENGINE` ile değiştirilebilir:
- `auto` (varsayılan): dil dosyası varsa Tesseract, yoksa Gemini.
- `gemini`: sayfa görüntülerini Gemini'ye gönderir. Bozuk taramalarda ya da el yazısında daha iyi okuyabilir ama ücretsiz katmanın dakika ve gün sınırına takılabilir (4 sayfa bir istek).
- `kapali`: taranmış sayfalar okunmaz.

## Telefonda denemek

1. Telefon ve bilgisayar aynı Wi-Fi'de olmalı. Telefona Expo Go uygulamasını kurun.
2. Bilgisayarın yerel IP adresini bulun (PowerShell'de `ipconfig`, ör. `192.168.1.34`).
3. `app/.env` içine `EXPO_PUBLIC_API_URL=http://192.168.1.34:8000` yazın. Sunucu `--host 0.0.0.0` ile çalışmalı (yukarıdaki komut öyle).
4. `app` klasöründe `npx expo start` çalıştırıp çıkan QR kodu telefonda Expo Go ile okutun.
5. Windows Güvenlik Duvarı 8000 numaralı porta izin istemezse ve telefon sunucuya ulaşamazsa, Python için "Özel ağlar" iznini verin.

## Testler

```powershell
# Ayrı bir test veritabanı açıp (docker'daki ile aynı sunucu olabilir) adresini verin:
$env:TEST_DATABASE_URL="postgresql://ders:ders@localhost:5433/ders_test"
pytest
```

`TEST_DATABASE_URL` verilmezse veritabanı gerektiren testler atlanır. Testler bu veritabanını her seferinde sıfırlar; asıl veritabanının adresini vermeyin.
