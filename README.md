# Akıllı Ders Asistanı

Ders PDF'lerini ve slaytlarını yükleyip sorulara kaynak sayfasıyla cevap alan, otomatik flashcard ve çoktan seçmeli test üreten, yanlış yapılan konuları takip eden sınav hazırlık asistanı. Yapay Zeka dersi dönem projesi.

Üniversite öğrencileri ve YKS'ye hazırlananlar için tasarlandı. Web, iOS ve Android'de tek kod tabanıyla çalışır, arayüz Türkçedir.

## Özellikler

- **Soru sor:** önce derse yüklenen PDF ve slaytlardan cevap verir, dosya adı ve sayfasını gösterir; tıklanınca sayfa, alıntı işaretli açılır. Kaynakta olmayan sorular da sorulabilir; bu cevaplar "Genel bilgi, kaynağında yok" etiketiyle ayrı renkte görünür.
- **Taranmış PDF okuma (OCR):** metni seçilemeyen sayfalar otomatik okunur.
- **Çoktan seçmeli test:** ezber yerine uygulama, karşılaştırma ve neden-sonuç soruları; üniversite için 4, YKS için 5 şık; kolay, orta, zor ya da kolaydan zora karışık; ipucu; sınav ve çalışma modu. Konular kaynak kaynak ya da "Hepsini seç" ile seçilir.
- **Yanlış konu takibi:** her konunun başarısı ölçülür, zayıf konulardan yeni test üretilir.
- **Flashcard ve aralıklı tekrar:** kartlar seçilen bir ya da birkaç kaynaktan üretilir, 1, 3 ve 7 gün sonra tekrar gelir; internet yokken de çalışır.
- **Açık uçlu sorular:** öğrencinin yazdığı cevap 100 üzerinden puanlanır, eksikler ve örnek cevap gösterilir.
- **Konu özetleri:** bir ya da birkaç kaynaktan tek özet; kısa, orta ya da uzun. Kaynakta olmayan ek açıklamalar ayrı gösterilir.
- **Kavram haritası:** konular ana başlıklarda toplanır; başlık açılır, konuya dokununca bağlantıları görünür.
- **Günlük akışlı çalışma planı:** her gün çalışma notu (uzunluğu seçilir), "Okudum" deyince günün testi, sonraki günün başında yanlış yapılan ve ipucu alınan konuların tekrarı. Çalışılmayan günün konuları kalan günlere dağıtılır ve haber verilir; önden de ilerlenebilir. Sıradaki üç günün notu ve testi öğrenci istemeden önceden hazırlanır. Günler, konular ve gün sayıları elle değiştirilebilir.
- **İlerleme paneli:** günlük çalışma serisi, haftalık karşılaştırma, konu başarı çubukları.
- **Günlük bildirim:** öğrencinin seçtiği saatte tarayıcıya ya da telefona gelir; takvime de eklenebilir.
- **Arka planda hazırlama:** test, özet, kart, harita ve günlük not hazırlanırken başka bir şeyle çalışılır; bitince haber verilir.
- **Misafir girişi:** bağlantıyı açan herkes kayıt olmadan deneyebilir.

## Kullanılan teknolojiler

| Katman | Teknoloji |
| --- | --- |
| Uygulama | Expo (React Native), TypeScript, expo-router; web, iOS, Android |
| Sunucu | Python, FastAPI |
| Dil modeli | Google Gemini (ücretsiz katman, `google-genai` SDK; bir modelin kotası dolunca sıradaki model denenir) |
| Arama | PostgreSQL 16 + pgvector vektör araması ve Türkçe kelime araması birlikte |
| Metin vektörleri | `gemini-embedding-001` (768 boyut); istenirse bilgisayarda çalışan fastembed modeli |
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
```

Uygulama yalnızca sunucuyla konuşur. Dosyalar sunucuda saklanır, metin sayfa sayfa çıkarılıp parçalara bölünür ve vektörleriyle birlikte veritabanına yazılır. Soru geldiğinde ilgili parçalar bulunur; Gemini kaynaktan gelen bilgiyi sayfasıyla, kendi genel bilgisini ayrı etiketle yazar. Gemini anahtarı yalnız sunucuda durur.

## Ekran görüntüleri

| Ders sayfası | Sohbet |
| --- | --- |
| ![Ders sayfası](docs/ekran-goruntuleri/ders.png) | ![Sohbet](docs/ekran-goruntuleri/sohbet.png) |

| Çalışma planı | Test |
| --- | --- |
| ![Çalışma planı](docs/ekran-goruntuleri/plan.png) | ![Test](docs/ekran-goruntuleri/test.png) |

| Günün çalışma notu | Kavram haritası |
| --- | --- |
| ![Günün çalışma notu](docs/ekran-goruntuleri/gunluk-not.png) | ![Kavram haritası](docs/ekran-goruntuleri/harita.png) |

Görüntülerdeki yapay zeka metinleri örnek içeriktir.

## Yapı

| Klasör | İçerik |
| --- | --- |
| `app/` | Web, iOS ve Android uygulaması (Expo, React Native, TypeScript) |
| `server/` | Python sunucusu (FastAPI): giriş, dersler, dosya işleme, yapay zeka |
| `db/init/` | Veritabanı şeması (PostgreSQL 16 + pgvector) |
| `docker-compose.yml` | Veritabanını Docker'da çalıştırır |
| `Dockerfile`, `render.yaml` | İnternette yayınlama |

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

Yüklenen dosyalar veritabanında saklanır, `server/uploads` klasörü önbellektir.

Eski sürümde yüklenen dosyalar kelime aramasıyla bulunmaya devam eder. Vektör araması da kullanılsın istenirse dosya yeniden yüklenir ya da eski yerel model seçilir: `pip install -r requirements-yerel.txt` ve `server/.env` içinde `EMBEDDINGS=yerel`.

## İnternette yayınlama (ücretsiz)

Sunucu ve web uygulaması tek adresten yayınlanır; bağlantıyı açan herkes misafir olarak girip belge yükleyebilir.

1. [aistudio.google.com](https://aistudio.google.com) adresinden ücretsiz Gemini anahtarı alın.
2. [neon.com](https://neon.com) üzerinde ücretsiz bir PostgreSQL projesi açıp bağlantı adresini (`postgresql://...`) kopyalayın. Tabloları sunucu kurar.
3. [render.com](https://render.com) hesabına GitHub ile girin, **New > Blueprint** ile bu repoyu seçin. `DATABASE_URL` ve `GEMINI_API_KEY` sorulunca yapıştırın. Bu değerleri repoya yazmayın.
4. Kurulum bitince Render'ın verdiği `https://....onrender.com` adresini paylaşın.

Bilinmesi gerekenler:
- Ücretsiz sunucu 15 dakika kullanılmazsa uyur; ilk açılış yaklaşık bir dakika sürer.
- Gemini kotası herkes için ortaktır. Güncel sınırlar [AI Studio](https://aistudio.google.com/rate-limit) sayfasındadır. Bir kişi günde en çok 100 hazırlama isteği yapabilir (`DAILY_AI_LIMIT`) ve 100 soru sorabilir (`DAILY_CHAT_LIMIT`).
- Günlük bildirimi sunucu gönderir; uyuyorsa bildirim, sunucu uyandığında (en çok 3 saat gecikmeyle) gider. Tam saatinde gelmesi için [cron-job.org](https://cron-job.org) gibi ücretsiz bir hizmette `https://....onrender.com/health` adresine her saat başı istek kurulabilir. iPhone'da bildirim için site önce Ana Ekrana eklenmelidir.
- Ücretsiz katmana gönderilen içerik Google tarafından ürünlerini geliştirmek için kullanılabilir; kişisel belge yüklemeyin.
- Yayında dosya sınırı 20 MB'dir ve taranmış sayfaları Gemini okur.

## Nasıl çalışır (ayrıntılı)

1. Uygulama dosyayı `POST /courses/{id}/documents` ile sunucuya gönderir.
2. Sunucu dosyayı diske kaydeder ve arka planda işler: metni sayfa sayfa çıkarır, dil modeliyle konu başlıklarını bulur, metni parçalara böler, her parçayı vektöre çevirip sayfa numarası ve konusuyla PostgreSQL'e (pgvector) kaydeder.
3. Uygulama dosyanın durumunu (okunuyor, konular çıkarılıyor, hazır) birkaç saniyede bir yeniler.
4. **Soru sor:** vektör ve kelime aramasıyla en ilgili 8 parça bulunur. Dil modeli cevabı "kaynaktan" ve "genel bilgi" bölümlerine ayırır; sunucu, geçerli kaynağı olmayan her bölümü genel bilgi sayar ve alıntının gerçekten geçtiği sayfayı gösterir.
5. **Test çöz:** seçilen konulardan rastgele parçalar alınır, dil modeli bu konuları ölçen, üniversite derslerinde 4, YKS derslerinde 5 şıklı sorular yazar. Tek istekte en az 12 soru üretilir; artanlar soru bankasında (`question_bank`) saklanır ve sonraki testler önce buradan kurulur. İpucu ve zorluk da aynı istekte gelir. Sunucu her soruyu denetler (şık sayısı, tekrar eden şık, boşluk doldurma ya da "metne göre" kalıpları) ve şıkları karıştırır. Doğru cevap, test bitene (sınav modu) ya da soru cevaplanana (çalışma modu) kadar uygulamaya gönderilmez. "Bu soru hatalı" denen sorular puana ve konu takibine sayılmaz.
6. **Konu başarısı:** her konunun son 10 cevabına bakılır; %60 altı zayıf, %60-80 orta, %80 üstü iyi. "Zayıf konulardan test" seçilince soruların yarısı zayıf konulardan gelir.
7. **Flashcard:** öğrenci isteyince her konu için 4-7 kart arka planda hazırlanır (her kartta kaynak sayfa var). "Biliyorum" denen kart 1, 3 ve 7 gün sonra tekrar gelir, üst üste 3 kez bilinen kart öğrenilmiş sayılır. "Tekrar göster" denen kart aynı oturumun sonuna eklenir. Testte yanlış yapılan konunun kartları ertesi günün tekrarına eklenir.

8. **Çalışma planı:** öğrenci toplam gün sayısını, tekrar günlerini, konuların kaç günde biteceğini ve not uzunluğunu seçer. Sıradaki üç günün notu ve kolaydan zora testi önceden hazırlanır (`server/app/ahead.py`): plan kurulunca, plan değişince, bir gün bitince ve sunucu uyanınca eksik günler tamamlanır. Bütün plan baştan üretilmez, çünkü ücretsiz Gemini kotası ortaktır; kota doluysa sonra yeniden denenir. Konunun notu saklandığı için aynı konu yeniden gelince tekrar üretilmez. Günün testi bitince gün tamamlanır. Önceki testlerde yanlış yapılan ya da ipucu alınan soruların konuları, sonraki günün başında kısa özet ve sorularla tekrar edilir (önce soru bankasındaki yeni sorular, yetmezse yanlış yapılan sorular; model beklenmez); tekrar edilen konu listeden çıkar. Çalışılmadan geçen günlerin konuları kalan günlere dağıtılır; konu çalışma günü kalmadıysa bir test günü çalışma gününe çevrilir.
9. **İlerleme paneli:** günlük çalışma serisi (test, açık uçlu soru ya da kart tekrarı yapılan günler), son 7 günün grafiği, bu hafta ile geçen haftanın karşılaştırması, zayıf konular ve konu başarı çubukları.
10. **Özet ve kavram haritası:** seçilen kaynaklar birlikte okunur; konu konu özet, önemli noktalar ve kavramlar dosya ve sayfa numaralarıyla çıkarılır. Kavram haritasında konular en çok 7 ana başlıkta toplanır. Modelin Türkçe harfsiz yazdığı kavram adları ders kaynağındaki yazımla düzeltilir. İkisi de saklanır, yeniden istenmedikçe Gemini kotası harcamaz.
11. **Açık uçlu sorular:** materyalden bir soru üretilir, öğrenci cevabını kendi cümleleriyle yazar. Dil modeli her temel noktayı öğrencinin cevabından bir alıntıyla eşleştirir; alıntısı cevapta bulunmayan nokta sayılmaz. 100 üzerinden puanı sunucu hesaplar (tam yazılan nokta 1, kısmen yazılan yarım; her yanlış bilgi 10 puan, en çok 30 puan düşürür). Doğru yazılanlar, eksikler, örnek cevap ve kaynak sayfa gösterilir. 60 ve üstü konu başarısına doğru, altı yanlış olarak sayılır ve o konunun kartları ertesi güne eklenir.
12. **Günlük bildirim:** Derslerim ekranından ya da plandan açılır, saat seçilir. Web'de sunucu tarayıcıya bildirim gönderir (web push; imza anahtarını ilk kullanımda sunucu üretip veritabanında saklar), telefon uygulaması yerel bildirim kurar. O gün yapılacak iş yoksa bildirim gitmez.
13. **Çevrimdışı flashcard:** kart ekranı her açıldığında kartlar cihaza kaydedilir. İnternet yokken kayıtlı kartlarla çalışılır, yapılan tekrarlar cihazda bekler ve internet gelince ekran tekrar açıldığında sunucuya, tekrarın yapıldığı saatle gönderilir.
14. **Arka plan işleri:** hazırlamalar `jobs` tablosunda tutulur, aynı anda en çok üçü çalışır. Sunucu iş sürerken kapanırsa iş iki dakika içinde kendiliğinden yeniden başlar; iki kez daha yarım kalırsa hata gösterilir. İki dakika yanıt vermeyen Gemini modeli bırakılıp sıradakine geçilir ve 10 dakika boyunca atlanır. Başarısız istek günlük haktan düşmez.

Veritabanı değişiklikleri (`db/init/002_surum2.sql`, `003_surum3.sql`, `004_surum4.sql`, `005_surum5.sql`) sunucu her açıldığında otomatik uygulanır; eski veritabanını silmenize gerek yoktur.

Dil modeli Google Gemini'nin ücretsiz katmanıdır. Modeller `GEMINI_MODELS` sırasıyla denenir. Ücretsiz API anahtarı [aistudio.google.com](https://aistudio.google.com) adresinden alınır ve `server/.env` içindeki `GEMINI_API_KEY` satırına yazılır.

## Demo hesabı (sunum için)

Sunucu klasöründe, sanal ortam açıkken:

```powershell
python -m scripts.demo_verisi
```

Bu komut `demo/` klasörüne iki örnek ders PDF'i yazar (Hafta 3 normal, Hafta 5 taranmış) ve `demo@ornek.com` / `demo1234` hesabını kurar. Hesapta "Yapay Zeka (Demo)" dersi, 7 konu, her konu için flashcard'lar yanlışları olan bitmiş bir sınav, son 5 güne yayılmış kart tekrarları (ilerleme panelinde 5 günlük seri) 10+4 günlük çalışma planı ve 14 gün sonraya sınav tarihi hazır gelir; "A* ve sezgisel fonksiyonlar" konusu zayıf görünür. Konu başlıkları ve kartlar hazır verildiği için bu adım Gemini kotası harcamaz. Komut her çalıştığında demo hesabını sıfırlar.

Sunumda canlı göstermek için: "A* algoritması hangi düğümü seçer?" diye sorup kaynağa tıklayın, sonra "Zayıf konulardan test" ile çalışma modunda birkaç soru çözün. Bu ikisi Gemini ile canlı çalışır. `demo/` klasöründeki PDF'leri yeni bir derse yükleyerek taranmış PDF okumayı da gösterebilirsiniz.

## Taranmış PDF (OCR)

Metni seçilemeyen, taranmış ya da fotoğraftan oluşan PDF sayfaları otomatik olarak okunur. Bunun için ayrıca bir şey kurmanız gerekmez: sunucu, PyMuPDF'in içindeki Tesseract motorunu projeyle gelen Türkçe dil dosyasıyla (`server/tessdata/tur.traineddata`) kullanır. Okuma sırasında ders panelinde "Taranmış sayfalar okunuyor: 12/80" gibi bir ilerleme görünür. Bir sayfa birkaç saniye sürer, 100 sayfalık bir tarama birkaç dakika alabilir.

Kaynak görüntüleyici taranmış sayfalarda da alıntıyı sarıyla işaretler ve sayfanın OCR ile okunduğunu belirtir.

`server/.env` içindeki `OCR_ENGINE` ile değiştirilebilir:
- `auto` (varsayılan): dil dosyası varsa Tesseract, yoksa Gemini.
- `gemini`: sayfa görüntülerini Gemini'ye gönderir. Bozuk taramalarda ya da el yazısında daha iyi okuyabilir ama ücretsiz katmanın dakika ve gün sınırına takılabilir (8 sayfa bir istek).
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
