"""Demo ders materyali: Yapay Zeka dersinden iki hafta (biri taranmış PDF olarak üretilir)."""

HAFTA3 = [
    """<h1>Hafta 3: Arama ile Problem Çözme</h1>
<h2>Arama problemi nedir?</h2>
<p>Bir arama problemi beş bileşenle tanımlanır: başlangıç durumu, eylemler, geçiş modeli,
hedef testi ve yol maliyeti. Durum uzayı, başlangıç durumundan eylemlerle ulaşılabilen tüm durumların kümesidir.</p>
<p>Çözüm, başlangıç durumundan bir hedef duruma giden eylem dizisidir. En iyi (optimal) çözüm,
tüm çözümler arasında yol maliyeti en düşük olandır.</p>
<p>Örnek: 8'li bulmacada durum, taşların tahtadaki dizilişidir; eylemler boşluğu sola, sağa, yukarı ya da aşağı kaydırmaktır
ve her hamlenin maliyeti 1'dir.</p>""",
    """<h2>Arama algoritmalarını değerlendirme</h2>
<p>Bir arama algoritması dört ölçütle değerlendirilir:</p>
<ul>
<li><b>Tamlık:</b> Çözüm varsa algoritma onu mutlaka bulur mu?</li>
<li><b>Optimallik:</b> Bulunan çözüm en düşük maliyetli çözüm müdür?</li>
<li><b>Zaman karmaşıklığı:</b> Çözümü bulmak için kaç düğüm üretilir?</li>
<li><b>Bellek karmaşıklığı:</b> Aynı anda bellekte kaç düğüm tutulur?</li>
</ul>
<p>Karmaşıklık; dallanma faktörü b, en sığ hedefin derinliği d ve arama ağacının en büyük derinliği m ile ifade edilir.</p>""",
    """<h2>Bilgisiz arama: genişlik öncelikli ve derinlik öncelikli arama</h2>
<p><b>Genişlik öncelikli arama (BFS)</b> önce en sığ düğümleri genişletir ve sınır (frontier) için FIFO kuyruk kullanır.
Dallanma faktörü sonluysa tamdır; tüm adım maliyetleri eşitse optimaldir. Zaman ve bellek karmaşıklığı O(b<sup>d</sup>) olduğundan
en büyük sorunu bellektir.</p>
<p><b>Derinlik öncelikli arama (DFS)</b> önce en derin düğümü genişletir ve LIFO yığın kullanır. Bellek karmaşıklığı yalnızca O(bm)'dir;
ancak sonsuz derinlikli uzaylarda tam değildir ve optimal değildir.</p>
<p><b>Yinelemeli derinleştirme (IDS)</b>, derinlik sınırını 0, 1, 2 diye artırarak DFS çalıştırır; BFS'nin tamlığını DFS'nin düşük bellek kullanımıyla birleştirir.</p>""",
    """<h2>Düzgün maliyetli arama</h2>
<p>Adım maliyetleri farklı olduğunda <b>düzgün maliyetli arama (UCS)</b> kullanılır. UCS, yol maliyeti g(n) en küçük olan düğümü genişletir
ve sınırı öncelik kuyruğunda tutar.</p>
<p>Tüm adım maliyetleri pozitifse UCS hem tam hem optimaldir. Hedef testi, düğüm genişletilmek üzere seçildiğinde yapılır;
düğüm üretildiğinde yapılırsa daha pahalı bir yol çözüm olarak döndürülebilir.</p>
<p>UCS hedefin nerede olduğunu bilmez, bu yüzden her yöne eşit şekilde yayılır.</p>""",
    """<h2>Bilgili arama: A* algoritması</h2>
<p>Bilgili arama, hedefe olan uzaklığı tahmin eden bir <b>sezgisel fonksiyon h(n)</b> kullanır.
Açgözlü en iyi öncelikli arama yalnızca h(n)'ye bakar; hızlıdır ama optimal değildir.</p>
<p><b>A* algoritması</b>, f(n) = g(n) + h(n) değeri en küçük olan düğümü genişletir. Burada g(n) başlangıçtan n düğümüne kadar
gerçekleşen maliyet, h(n) ise n'den hedefe kalan tahmini maliyettir.</p>
<p>Sezgisel fonksiyon kabul edilebilir (admissible) ise, yani gerçek maliyeti hiçbir zaman fazla tahmin etmiyorsa,
ağaç aramasında A* optimaldir. Graf aramasında optimallik için sezgiselin tutarlı (consistent) olması gerekir.</p>""",
    """<h2>Sezgisel fonksiyonlar ve yerel arama</h2>
<p>8'li bulmaca için iki kabul edilebilir sezgisel: h1 = yanlış yerdeki taş sayısı, h2 = taşların hedef konumlarına
Manhattan uzaklıklarının toplamı. Her durumda h2 ≥ h1 olduğundan h2, h1'e baskındır ve daha az düğüm genişletir.</p>
<p><b>Yerel arama</b> yolla değil yalnızca mevcut durumla ilgilenir. Tepe tırmanma algoritması her adımda en iyi komşuya geçer;
yerel maksimumlara ve platolara takılabilir.</p>
<p>Benzetimli tavlama, başlangıçta kötü hamlelere de belli bir olasılıkla izin verir; sıcaklık düştükçe bu olasılık azalır
ve böylece yerel maksimumlardan kaçılabilir.</p>""",
]

HAFTA5 = [
    """<h1>Hafta 5: Makine Öğrenmesine Giriş</h1>
<h2>Denetimli öğrenme</h2>
<p>Denetimli öğrenmede model, girdi ve doğru çıktı çiftlerinden oluşan etiketli örneklerden öğrenir.
Çıktı kategorik ise problem sınıflandırma, sayısal ise regresyon problemidir.</p>
<p>Örnek: e-postanın spam olup olmadığını tahmin etmek bir sınıflandırma, bir evin fiyatını tahmin etmek bir regresyon problemidir.</p>
<p>Denetimsiz öğrenmede ise etiket yoktur; kümeleme gibi yöntemler verideki yapıyı kendisi bulur.</p>""",
    """<h2>Karar ağaçları</h2>
<p>Karar ağacı, her iç düğümde bir özniteliği test eden, yapraklarında ise sınıf kararı bulunan bir modeldir.
Ağaç kurulurken her adımda bilgi kazancı en yüksek olan öznitelik seçilir.</p>
<p>Bilgi kazancı, bölünmeden önceki entropi ile bölünmeden sonraki ağırlıklı ortalama entropi arasındaki farktır.
Entropi, bir kümedeki belirsizliğin ölçüsüdür; tüm örnekler aynı sınıftaysa entropi sıfırdır.</p>
<p>Karar ağaçlarının en büyük avantajı yorumlanabilir olmalarıdır.</p>""",
    """<h2>Aşırı öğrenme ve doğrulama</h2>
<p>Aşırı öğrenme (overfitting), modelin eğitim verisindeki gürültüyü de ezberlemesidir: eğitim başarısı yüksek,
yeni verideki başarı düşüktür. Karar ağaçlarında budama, aşırı öğrenmeyi azaltır.</p>
<p>Modelin genelleme başarısını ölçmek için veri eğitim ve test kümelerine ayrılır. k-katlı çapraz doğrulamada veri k parçaya bölünür;
her seferinde bir parça test, kalanlar eğitim için kullanılır ve sonuçların ortalaması alınır.</p>
<p>Test kümesi, model seçimi sırasında kullanılmamalıdır.</p>""",
]

# Demo için hazır konu eşlemesi (dil modeli olmadan da çalışsın diye).
KONULAR_HAFTA3 = [
    ("Arama problemi tanımı", [1, 2]),
    ("BFS, DFS ve IDS", [3]),
    ("Düzgün maliyetli arama", [4]),
    ("A* ve sezgisel fonksiyonlar", [5, 6]),
]
KONULAR_HAFTA5 = [
    ("Denetimli öğrenme", [1]),
    ("Karar ağaçları", [2]),
    ("Aşırı öğrenme ve doğrulama", [3]),
]

KARTLAR = {
    "Arama problemi tanımı": [
        ("Bir arama problemini tanımlayan beş bileşen nedir?", "Başlangıç durumu, eylemler, geçiş modeli, hedef testi ve yol maliyeti."),
        ("Optimal çözüm nedir?", "Tüm çözümler arasında yol maliyeti en düşük olan çözümdür."),
        ("Bir arama algoritmasında tamlık ne demektir?", "Çözüm varsa algoritmanın onu mutlaka bulmasıdır."),
    ],
    "BFS, DFS ve IDS": [
        ("BFS sınır için hangi veri yapısını kullanır?", "FIFO kuyruk."),
        ("DFS'nin bellek karmaşıklığı nedir?", "O(bm); b dallanma faktörü, m en büyük derinlik."),
        ("Yinelemeli derinleştirme (IDS) neyi birleştirir?", "BFS'nin tamlığını DFS'nin düşük bellek kullanımıyla."),
    ],
    "Düzgün maliyetli arama": [
        ("UCS hangi düğümü genişletir?", "Yol maliyeti g(n) en küçük olan düğümü."),
        ("UCS'de hedef testi ne zaman yapılmalıdır?", "Düğüm genişletilmek üzere seçildiğinde; üretildiğinde değil."),
    ],
    "A* ve sezgisel fonksiyonlar": [
        ("A* hangi değeri en küçük olan düğümü seçer?", "f(n) = g(n) + h(n)."),
        ("Kabul edilebilir sezgisel nedir?", "Hedefe kalan gerçek maliyeti hiçbir zaman fazla tahmin etmeyen sezgiseldir."),
        ("8'li bulmacada h2 neden h1'e baskındır?", "Her durumda h2 ≥ h1 olduğu için; bu yüzden daha az düğüm genişletir."),
        ("Benzetimli tavlama yerel maksimumdan nasıl kaçar?", "Kötü hamlelere sıcaklığa bağlı bir olasılıkla izin vererek."),
    ],
    "Denetimli öğrenme": [
        ("Sınıflandırma ile regresyonun farkı nedir?", "Sınıflandırmada çıktı kategorik, regresyonda sayısaldır."),
        ("Denetimsiz öğrenmenin denetimliden farkı nedir?", "Etiket yoktur; yöntem verideki yapıyı kendisi bulur."),
    ],
    "Karar ağaçları": [
        ("Karar ağacı kurulurken hangi öznitelik seçilir?", "Bilgi kazancı en yüksek olan öznitelik."),
        ("Entropi ne zaman sıfırdır?", "Kümedeki tüm örnekler aynı sınıftayken."),
    ],
    "Aşırı öğrenme ve doğrulama": [
        ("Aşırı öğrenme nedir?", "Modelin eğitim verisindeki gürültüyü ezberlemesi; eğitimde başarılı, yeni veride başarısız olmasıdır."),
        ("k-katlı çapraz doğrulama nasıl yapılır?", "Veri k parçaya bölünür, her seferinde biri test kalanı eğitim olur, sonuçların ortalaması alınır."),
    ],
}

# Bitmiş bir demo sınavı: (konu, soru, şıklar, doğru, öğrencinin cevabı, açıklama)
SINAV = [
    ("A* ve sezgisel fonksiyonlar", "A* algoritması hangi değeri en küçük olan düğümü genişletir?",
     ["h(n)", "g(n)", "f(n) = g(n) + h(n)", "f(n) = g(n) − h(n)"], 2, 0,
     "A*, gerçekleşen maliyet g(n) ile tahmini kalan maliyet h(n)'nin toplamını kullanır."),
    ("A* ve sezgisel fonksiyonlar", "Ağaç aramasında A*'ın optimal olması için sezgisel fonksiyon nasıl olmalıdır?",
     ["Kabul edilebilir", "Her zaman sıfır", "Gerçek maliyetten büyük", "Rastgele"], 0, 2,
     "Gerçek maliyeti hiçbir zaman fazla tahmin etmeyen (kabul edilebilir) sezgisel A*'ı optimal yapar."),
    ("A* ve sezgisel fonksiyonlar", "8'li bulmacada h2 (Manhattan uzaklığı) için hangisi doğrudur?",
     ["h1'den her zaman küçüktür", "h1'e baskındır", "Kabul edilebilir değildir", "Yalnızca DFS'de kullanılır"], 1, 1,
     "Her durumda h2 ≥ h1 olduğundan h2, h1'e baskındır."),
    ("A* ve sezgisel fonksiyonlar", "Tepe tırmanma algoritmasının temel sorunu nedir?",
     ["Çok fazla bellek kullanması", "Yerel maksimumlara takılabilmesi", "Her zaman optimal olması", "Kuyruk kullanması"], 1, 3,
     "Tepe tırmanma her adımda en iyi komşuya geçtiği için yerel maksimum ve platolarda takılabilir."),
    ("BFS, DFS ve IDS", "Genişlik öncelikli arama sınırı hangi yapıda tutar?",
     ["LIFO yığın", "Öncelik kuyruğu", "FIFO kuyruk", "Hash tablosu"], 2, 2,
     "BFS en sığ düğümleri önce genişletmek için FIFO kuyruk kullanır."),
    ("BFS, DFS ve IDS", "DFS'nin bellek karmaşıklığı nedir?",
     ["O(bm)", "O(b^d)", "O(1)", "O(d)"], 0, 0,
     "DFS yalnızca mevcut yolu ve kardeş düğümleri tuttuğu için O(bm) bellek kullanır."),
    ("Düzgün maliyetli arama", "Düzgün maliyetli arama hangi düğümü genişletir?",
     ["Derinliği en büyük olanı", "g(n) değeri en küçük olanı", "h(n) değeri en küçük olanı", "Rastgele bir düğümü"], 1, 1,
     "UCS yol maliyeti g(n) en küçük olan düğümü seçer."),
    ("Karar ağaçları", "Karar ağacında bölme için hangi öznitelik seçilir?",
     ["Bilgi kazancı en yüksek olan", "Entropisi en yüksek olan", "Alfabetik olarak ilk olan", "En az değeri olan"], 0, 0,
     "Her adımda belirsizliği en çok azaltan, yani bilgi kazancı en yüksek öznitelik seçilir."),
]
