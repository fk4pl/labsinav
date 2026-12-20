# Final Planlama Promptu

Yeni bir Claude Code sohbeti aç, modeli **Opus** seç, **plan moduna** geç (Shift+Tab) ve
aşağıdaki kutunun içini olduğu gibi yapıştır.

```
LabSınav projesinin FİNAL aşamasını bitirmem gerekiyor. Teslim: 20 Aralık 23:59.
Vize kısmı tamam ve sunuldu; vizeden beri hiçbir geliştirme yapılmadı. Windows 11 kullanıyorum.
Ortam KURULU: Python 3.14 (.venv proje kökünde), gcc 16.2 (WinLibs, PATH'te), pytest'te 338 test geçiyor,
eğitmen+öğrenci uygulaması Windows'ta uçtan uca denendi ve çalışıyor.
Claude Pro limitim var; ChatGPT Pro (Codex) yardımcı olarak kullanılacak. KOD YAZMA, sadece plan çıkar
ve onayımı bekle.

Final isterleri (hocanın dokümanından):
1. Soru bankasına C kodlama sorusu + test senaryoları ekleme; öğrenci ekranında kod editörü
2. Gerçek zamanlı derleme, derleme hatalarının öğrenciye gösterilmesi
3. Test case'lerle çalıştırma, geçen test sonuçlarının öğrenciye gösterilmesi
4. Geçen test oranına göre otomatik puanlama
5. Otomatik zaman karmaşıklığı hesabı (büyüyen girdi boyutlarında süre ölçümü → O(1)…O(2ⁿ))
6. Otomatik yer (bellek) karmaşıklığı hesabı (farklı boyutlarda bellek ölçümü)
7. Derleme + test + karmaşıklık sonuçlarını tek raporda sunma; beklenen karmaşıklıkla karşılaştırma
8. Sınıf bazlı raporlama (ortalama, öğrenci başına doğru sayısı, süre/bellek/karmaşıklık istatistikleri)
9. Entegrasyon, çoklu öğrenciyle deneme, IEEE formatında final raporu (≥4 sayfa: özet, giriş, yöntem,
   akış diyagramı, UML, class diyagramı, pseudocode, sonuç)

Plandan önce şunları yap:
- CLAUDE.md, README, docs/PROMPTLAR.md, docs/BILINEN_SORUNLAR.md ve docs/rapor/ klasörünü oku.
- Kodda final için şu an ne var, ne eksik çıkar (evaluator/ dosyaları şu an boş; models.py'deki
  CodeQuestion/TestCase, protocol.py'deki code alanları, grading.py, question_bank UI, student exam_view,
  results UI).

Sonra şu yapıda bir plan sun:
A) Eksik listesi: her final isteri için "var / kısmen / yok".
B) Öncelik: ZORUNLU (demo ve not için şart) / İYİ OLUR / VAKİT KALIRSA. Kalan süreye göre gerçekçi ol.
   docs/BILINEN_SORUNLAR.md'deki görünüm sorunları (özellikle Windows karanlık mod) hangi önceliğe girer, söyle.
C) Teknik kararlar (kısa gerekçeyle):
   - Derleme ve çalıştırma nerede olacak (sunucuda mı öğrencide mi)? Öğrenci "derle/test et"e basınca
     protokole hangi yeni mesajlar eklenecek (ORTAK DOSYA DEĞİŞİKLİĞİ olarak işaretle)? Gizli test
     case'ler ve beklenen çıktılar istemciye asla gitmemeli.
   - Windows'ta gcc: geliştirmede PATH'teki WinLibs, dağıtımda tools/mingw/ nasıl olacak.
   - Zaman/bellek sınırı, sonsuz döngü, aşırı bellek, aynı anda 40 öğrenci derlerse kuyruk/eşzamanlılık.
   - Windows'ta bellek ölçümü nasıl yapılacak (yeni bağımlılık gerekiyorsa hangisi).
   - Karmaşıklık tahmini algoritması: input_generator + sizes_json ile ölçüm, log-log eğim / eğri
     uydurma, gürültüye karşı önlem. Demoda anlatılabilecek kadar basit olsun.
   - Puan formülü CLAUDE.md'deki gibi: puan × (weight_tests × geçen/toplam + weight_complexity × uygunluk).
D) Adımlar: her biri tek Claude Code oturumunda bitebilecek büyüklükte (Pro limitine uygun). Her adım için:
   hedef, değişecek dosyalar, bu dosyaların sahibi (A/B/C/D), Opus mu Sonnet mi, nasıl test edilecek,
   tahmini süre. Hangi adımlar paralel yürüyebilir, hangisi hangisine bağlı, belirt.
E) Codex'e (ChatGPT) verilecek işler: kod incelemesi yapılacak adımlar ve rapor/diyagram işleri
   (kodla dosya çakışması olmayacak şekilde).
F) Riskler ve B planı (ör. bellek ölçümü Windows'ta güvenilmez çıkarsa ne yapılacak).
G) Saat saat takvim: şu andan → 20 Aralık 23:59. Son 6 saat tampon + rapor + teslim olsun.
H) Demo için örnek kodlama soruları: farklı karmaşıklıkta doğru çözümler (ör. O(n) ve O(n²)) ile
   karmaşıklığın doğru ayırt edildiğini gösterecek bir senaryo.

Onaylarsam planı docs/PROMPTLAR_FINAL.md dosyasına, vizedeki PROMPTLAR.md formatında
(adım adım kopyala-yapıştır promptlar) yaz.
```
