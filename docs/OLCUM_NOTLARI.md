# Ölçüm notları (F1 denemesi, 19 Aralık 2026)

Bu belge, öğrenci C programlarını derleyip güvenli çalıştırırken **süre ve belleği nasıl ölçeceğimize** karar vermek
için yaptığımız denemenin sonuçlarını içerir. Final raporunun "Yöntem" ve "Güvenlik sınırları" bölümlerinde kullanılır.

## Ortam

| | |
|---|---|
| İşletim sistemi | Windows 11 Pro (10.0.26200) |
| İşlemci | AMD Ryzen 7 7840HS (8 çekirdek / 16 iş parçacığı) |
| Derleyici | WinLibs gcc 16.2.0 (MinGW-W64 x86_64-ucrt-posix-seh) |
| Python | 3.14.11 |
| Derleme komutu | `gcc -std=c11 -O0 -Wall -static main.c -o prog.exe -lm` |
| Çalıştırma | `subprocess.Popen` + Job Object (ctypes); süreç askıda açılır, job'a atanır, `NtResumeProcess` ile başlar |
| Antivirüs | Windows Defender açık (varsayılan ayarlar) |

Deneme betikleri repoda değil; aşağıdaki programlar ve sayılar betiklerin çıktısıdır. Her ölçüm 3–15 tekrardır.

## 1. Derleme

| Durum | Sonuç |
|---|---|
| ASCII geçici klasör (`C:\Users\ekerb\AppData\Local\Temp\...`) | Çalışıyor, ~0,35 sn, exe 60 KB |
| Türkçe karakterli klasör (`...\Masaüstü\...\spike_türkçe_ğüşıöç`) | Bu gcc sürümünde **çalışıyor**, exe de çalışıyor |

Karar değişmedi: yine de ASCII yollu geçici klasör kullanılır (K4). Eski MinGW sürümleri ve okuldaki farklı kurulumlar
Türkçe yolda bozulabilir; ASCII yol hiçbir şeye mal olmuyor. Derleme ~0,35 sn sürdüğü için 40 öğrencilik yükte
asıl maliyet derleme değil, testlerin çalışmasıdır.

## 2. CPU zamanı (GetProcessTimes) — **kullanılamaz, duvar saatine geçildi**

`GetProcessTimes` (kullanıcı + çekirdek zamanı) değerleri hep **15,625 ms'nin katları** çıktı (Windows saat tıkı = 1/64 sn):

| Program (gerçek süresi) | 10 çalıştırmada görülen CPU değerleri (ms) |
|---|---|
| Boş program (`k=0`) | 0 · 15,62 · 31,25 |
| ~1 ms iş | 0 · 15,62 · 31,25 |
| ~20 ms iş | 15,62 · 31,25 |
| ~50 ms iş | 31,25 · 46,88 · 62,5 |
| ~300 ms iş | 250,0 · 265,62 |

Sorun: karmaşıklık ölçümü (K7) 20 ms'den büyük süreleri geçerli sayar ve süre oranlarına bakar. 20–100 ms arasındaki
bir ölçümde ±15,6 ms hata, %15–80 hata demektir; "n iki katına çıkınca süre iki katına çıktı mı" sorusu bu
gürültüde cevaplanamaz. Boş program bazen 0, bazen 31 ms gösterdiği için taban (`t0`) da anlamsızlaşır.
Job Object'in muhasebe bilgisi (`TotalUserTime`) aynı saatten beslenir, aynı sorunu taşır.

**Duvar saati** (`time.perf_counter`, süreç devam ettirildiği andan bittiği ana kadar) ise mikrosaniye
çözünürlüklü ve tutarlı:

| Program | Duvar saati min / ortanca / maks (ms), 10 tekrar |
|---|---|
| Boş program | 5,8 / 6,4 / — (15 tekrar) |
| ~300 ms iş | 274,9 / 279,0 / 282,9 |

(İşletim sisteminin kaydettiği süreç ömrü — `ExitTime − CreationTime` — de ±1 ms içinde aynı sonucu verdi.)

**Karar (K5 güncellendi):** zaman = **duvar saati, tekrarların en küçüğü**. CPU zamanı yine okunur ve
`RunOutcome.cpu_ms` olarak saklanır ama puanlamada/sınıflandırmada kullanılmaz. Duvar saatinin zayıf yanı,
bilgisayar meşgulken uzamasıdır; bunu azaltmak için (a) tekrarların en küçüğü alınır (en az gürültülü çalıştırma),
(b) karmaşıklık ölçümleri sunucuda tek tek yapılır (K9, tek worker), (c) test çalıştırıcı sayısı çekirdeklerin
yarısıyla sınırlıdır (`EVAL_WORKERS`). Zaman sınırı zaten duvar saatiyle uygulanıyordu (K5); artık gösterilen süre
ile sınır aynı saatten gelir, öğrenci "1950 ms / sınır 2000 ms" gibi tutarlı sayılar görür.

## 3. Konsol penceresi: `DETACHED_PROCESS` başlangıcı 4 kat hızlandırıyor

Boş bir programın bile ~25 ms yaşaması üzerine iki ayar karşılaştırıldı (15 tekrar, resume'dan bitişe):

| Süreç bayrağı | Boş program, min / ortanca (ms) |
|---|---|
| `CREATE_NO_WINDOW` (gizli konsol açılır) | 25,3 / 27,2 |
| `DETACHED_PROCESS` (konsol hiç yok) | **5,8 / 6,4** |

Girdi/çıktı zaten borulardan (pipe) aktığı için programın konsola ihtiyacı yok; çıktı ikisinde de doğru.
**Karar:** `DETACHED_PROCESS`. Bu, karmaşıklık ölçümünde tabanı ~25 ms'den ~6 ms'ye indirir; küçük boyutlarda
daha fazla geçerli nokta elde edilir.

## 4. Tepe bellek (PeakProcessMemoryUsed) — **güvenilir**

`malloc(MB)` + `memset` yapan program, bellek sınırı 128 MB, 3 tekrar:

| Ayrılan | Tepe bellek (KB) | Boş programa göre fark | Beklenen |
|---|---|---|---|
| 0 (boş program) | 1240 · 1240 · 1252 | — | — |
| 1 MB | 1684 · 1684 · 1688 | +444 KB | 1024 KB |
| 4 MB | 4756 · 4760 · 4768 | +3520 KB | 4096 KB |
| 40 MB | 41 696 · 41 704 · 41 704 | +40 460 KB | 40 960 KB |

- Tekrarlar arasında fark ±12 KB: ölçüm kararlı.
- Fark hep beklenenden ~500 KB az: C kütüphanesinin yığını (heap) açılışta ~500 KB'ı zaten ayırmış oluyor,
  ilk `malloc` önce oradan alıyor. Sabit bir kayma olduğu için oranlara (karmaşıklık sınıfına) etkisi yok;
  K7'deki taban (`m0`) çıkarma ve 32 KB eşiği bunu karşılar.
- Ölçülen değer "commit edilmiş özel bellek"tir: Windows'ta `malloc` belleği ayırdığı anda sayılır,
  programın belleğe yazması gerekmez.

Bu tablo `CREATE_NO_WINDOW` ile ölçüldü. `DETACHED_PROCESS` ile (konsol tamponları olmadığı için) boş programın
tepe belleği ~1240 KB'tan **~660 KB**'a iner; farklar aynı kalır.

**Karar değişmedi:** bellek = `PeakProcessMemoryUsed` (K5).

## 4b. Demo programlarıyla doğrulama (`scripts/demo_code`, sınır 2000 ms / 64 MB, README'deki testler)

| Dosya | Sonuç |
|---|---|
| `s1_*`, `s2_*`, `s3_fib_dongu` | 5/5 passed (S1 döngü 300 milyonda 457 ms, S3 döngü 100 milyonda 508 ms) |
| `s3_fib_ozyineleme` | 4 passed, 5. test `runtime_error` "Yığın taşması" (README'de beklenen) |
| `hata_bellek` | `memory_limit` (100 MB'lık ilk malloc reddedildi; tepe 688 KB, completion port mesajıyla yakalandı) |
| `hata_cokme` | `runtime_error` "Bellek erişim hatası …" |
| `hata_sonsuz_dongu` | `time_limit` (2007 ms'de öldürüldü, Görev Yöneticisi'nde `prog.exe` kalmadı) |
| `hata_derleme` | derlenmedi, çıktı `main.c: In function 'main': …` |
| `hata_yasak` | derlenmedi, "Satır 5: 'system' kullanımı sınavda yasaktır." |

Her değerlendirmenin ilk testi ~10 ms, sonrakiler ~6 ms sürüyor (Defender'ın kalan küçük etkisi).

## 5. Sınırlar ve hatalar

| Program | Sınır | Sonuç |
|---|---|---|
| 1 MB'lık bloklarla belleği doldur | 64 MB | malloc NULL döndü (çıkış 1), tepe 65 516 KB (sınırın %99,9'u), "bellek sınırı" mesajı geldi |
| Tek seferde `malloc(1 GB)` | 64 MB | malloc NULL döndü (çıkış 1), **tepe sadece 1248 KB**, "bellek sınırı" mesajı geldi |
| NULL işaretçiye yazma | — | çıkış kodu `0xC0000005`, ~90 ms'de bitti (hata penceresi açılmadı) |
| `system("echo hi")` | ActiveProcessLimit = 1 | `system` −1 döndü, alt süreç açılamadı |

Tek seferlik büyük `malloc`'ta tepe bellek küçük kaldığı için K5'teki "%95" kuralı tek başına yetmez. Bu yüzden
job'a bir **I/O completion port** bağlanır; Windows bellek sınırına çarpan süreç için oraya
`JOB_OBJECT_MSG_PROCESS_MEMORY_LIMIT` mesajı bırakır. Durum = `memory_limit` kuralı:
"mesaj geldi **veya** tepe ≥ sınırın %95'i".

Çöken programın "… çalışmayı durdurdu" penceresi açıp süre dolana kadar asılı kalmaması için job'a
`JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION` verilir.

## 6. Windows Defender

Her seferinde yeniden derlenmiş (içeriği farklı) exe, boş girdiyle:

| | Süreç oluşturma (Popen + job'a atama) | Resume'dan bitişe |
|---|---|---|
| Yeni exe, ilk çalıştırma | 67–78 ms | 26–36 ms* |
| Aynı exe, sonraki çalıştırmalar | 3–5 ms | 22–30 ms* |

\* Bu satırlar `CREATE_NO_WINDOW` ile ölçüldü; `DETACHED_PROCESS` ile ~6 ms.

Defender her yeni exe'yi **süreç oluşturulurken** ~65–75 ms tarar; program başladıktan sonra en fazla
~5–10 ms ek gecikme görüldü. Süre ölçümü resume'dan başladığı için tarama ölçüme ve zaman sınırına girmez.
Karmaşıklık ölçümündeki ısınma çalıştırması (K7) kalan küçük farkı da siler.

## Özet: K5'ten değişenler

| Konu | Plan (K5) | Deneme sonrası |
|---|---|---|
| Zaman ölçümü | CPU zamanı (GetProcessTimes) | **Duvar saati, tekrarların en küçüğü** (CPU 15,6 ms adımlı) |
| Süre ölçümünün başlangıcı | — | Süreç devam ettirildiği an (Defender taraması hariç) |
| Konsol | — | `DETACHED_PROCESS` (başlangıç 27 → 6 ms) |
| Bellek ölçümü | PeakProcessMemoryUsed | Aynı (güvenilir, ±12 KB) |
| Bellek sınırı tespiti | tepe ≥ %95 veya ayırma hatası | + completion port mesajı (büyük tek `malloc` için) |
| Çökme | — | `DIE_ON_UNHANDLED_EXCEPTION` (hata penceresi yok) |
| Çıktı sınırı | Boru dolunca süre aşımıyla ölür | 64 KB aşılınca hemen sonlandırılır, `runtime_error` + "çok fazla çıktı" |

## O(n) ile O(n log n) ayrımı (19 Aralık, F5 sonrası)

Aynı programlar 8 kez boş bilgisayarda, 8 kez de arkada 4 yoğun program çalışırken ölçüldü.

| Durum | Doğru O(n) programların O(n log n) sınıflandığı ölçüm |
|---|---|
| Boşta | 2 / 24 |
| Yük altında | 11 / 24 |

Sıralama yapan gerçek O(n log n) program da 16 ölçümün 14'ünde O(n) çıktı. Nedeni: ölçülen boyutlarda ideal
O(n log n) eğimi 1,08, ölçüm gürültüsü ise eğimi 0,87–1,13 arasında oynatıyor. Bu yüzden O(n) beklenirken
O(n log n) ölçülmesi puan kırmaz. O(n²) ve üstü bundan etkilenmez (eğim 2 ve üzeri).

## 40 öğrencilik yük testi (19 Aralık, F7)

Final Demo sınavı, 4 dakika, 40 sahte öğrenci, boş bilgisayar (16 iş parçacığı). Her öğrencinin kodu farklıydı.

| Ölçü | Sonuç |
|---|---|
| Bağlanan / hata alan öğrenci | 40 / 0 |
| Gizli test sızıntısı | 0 |
| Cevap kaydı (3142 kayıt) ort. / p95 | 7,2 / 10,8 ms |
| Derle ve Test Et (532 istek) ort. / p95 / en yavaş | 248 / 488 / 868 ms |
| Karmaşıklığı Ölç (22 istek) en uzun bekleme | 2,7 sn |
| Sınav bitince 40 kâğıdın (110 kod cevabı) puanlanması | 82 sn |
| Sınav sürerken sunucuyu kapatma | 1 sn'den kısa |

**Bulunan sorun:** Boş bilgisayarda ölçümler yaklaşık iki kat hızlıydı ve doğru bir O(n) çözümün üçüncü noktası
19,9 ms ile 20 ms eşiğinin altında kaldı; sonuç "ölçüm yetersiz" çıktı. Artık 20 ms'yi geçen nokta 1-2 tane ise
5 ms'yi geçen noktalar da kullanılıyor.

Düzeltmeden sonra aynı ölçümler bilgisayar tamamen boşaltılarak tekrarlandı: doğru O(n) programlar boşta 24/24, yük
altında 24/24 O(n) çıktı. Yukarıdaki 2/24 ve 11/24, başka programlar da açıkken ölçülmüştü.
