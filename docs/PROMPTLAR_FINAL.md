# LabSınav — Claude Code Prompt Planı (FİNAL)

**Teslim: 20 Aralık Pazar 23:59** (hedef: 22:00'de teslim etmiş olmak).
**Modül sahipleri:** A = sunucu/ağ · B = eğitmen ekranları · C = öğrenci ekranları · D = puanlama/sonuçlar/evaluator
(İsimler: A = ____ · B = ____ · C = ____ · D = ____)

Kodu pilot yazdırır, ama **her promptun sonucunu o modülün sahibi kontrol eder, test eder ve anlar.**
Demoda hoca herkese kendi kısmını sorabilir. Evaluator (derleme + karmaşıklık) D'nin; demoda en çok
sorulacak yer burası.

---

## Nasıl kullanılır

- **Her prompt yeni bir sohbette** (`/clear` veya yeni oturum). CLAUDE.md otomatik okunur; promptlar ayrıca
  bu dosyadaki **"Ortak kararlar"** bölümünü okutur. Böylece her adım aynı sözleşmeye uyar.
- **Model:** her promptun başında yazıyor (Opus / Sonnet). Pro limiti için Opus sadece F1 ve F4'te.
- **Plan modunda başlat** (CLI'da `Shift+Tab`, masaüstü uygulamasında mod seçici). Claude planı gösterir,
  mantıklıysa onayla.
- **Her adımın sonunda Claude "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesi yazar** (kural: Ortak kararlar K11). O listedeki
  maddeleri sırayla yapmadan bir sonraki prompta geçme. Liste gelmediyse aynı sohbete şunu yaz:
  `K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.`
- **Her adım bitince (özet):** `pytest` → uygulamayı bir kere elle dene → commit:
  ```powershell
  git add -A
  ```
  ```powershell
  git commit -m "F1: derleyici ve calistirici"
  ```
- **Limit dolarsa:** sıradaki promptu **olduğu gibi Codex'e** ver (promptlar tek başına anlaşılır yazıldı;
  Codex'e "önce CLAUDE.md ve docs/PROMPTLAR_FINAL.md'deki Ortak kararlar bölümünü oku" demen yeter).
  Limit açılınca Claude'a toplu kontrol/düzeltme yaptır.
- **Hata çıkarsa:** hata mesajını olduğu gibi yapıştır + "şunu yaparken oldu". Kendin düzeltmeye uğraşma.
- `ORTAK DOSYA DEĞİŞTİ` uyarısı sadece F0'da beklenir. Başka adımda `shared/protocol.py` veya
  `server/db/models.py` değişirse dur ve nedenini sor.

---

## 0. Hazırlık (bir kerelik, 5 dk — F0'dan önce)

Proje şu an git deposu değil. Geri dönebilmek ve Codex incelemesi için:
```powershell
git init
```
```powershell
git add -A
```
```powershell
git commit -m "Vize surumu (final oncesi)"
```
Geliştirme sırasında Windows'u **açık moda** al (Ayarlar → Kişiselleştirme → Renkler); karanlık mod
düzeltmesi F8'de.

---

## Takvim

| Ne zaman | Claude Code | Codex (paralel, dosya çakışmasız) | Ekip |
|---|---|---|---|
| Cmt 01:00–02:00 | 0. Hazırlık + **F0** (Sonnet) | Gece: **C1** demo C kodları | — |
| Cmt 09:00–11:30 | **F1** derleyici + çalıştırıcı (Opus) | — | Rapor: final bölüm planı |
| Cmt 11:30–12:00 | Elle test | **R1** (F1 incelemesi) | |
| Cmt 12:00–15:00 | **F2** karmaşıklık + CLI (Sonnet high), ardından **F1-D** ve **F2-D** düzeltmeleri (Sonnet medium, ~30'ar dk, sırayla) | R2 (F2) | |
| **Cmt 14:00** | **KONTROL NOKTASI:** CLI demo kodlarında O(1)/O(n)/O(n²)/O(2ⁿ)'yi doğru ayırıyor mu? Hayır → "Riskler ve B planı" | | |
| Cmt 14:00–15:00 | Mola / limit | — | Rapor: yöntem bölümü |
| Cmt 15:00–17:30 | **F3** soru bankası + ağırlıklar + seed (Sonnet) | **R2** (F2) | |
| Cmt 17:30–19:30 | **F5** öğrenci ekranı (Sonnet) | — | |
| Cmt 20:30–23:00 | **F4** sunucu + kod puanlama (Opus) | **R3** (F3 + F5) | |
| Cmt 23:00–00:30 | Eğitmen + 2 öğrenciyle uçtan uca elle deneme, hata listesi | Gece: **R4** (F4), **D1–D3** şekiller | |
| Paz 08:30–11:30 | **F6** tek rapor + sınıf istatistikleri + Excel (Sonnet) | — | Rapor |
| Paz 11:30–13:00 | **F7** 40 sahte öğrenciyle yük testi (Sonnet) | — | |
| Paz 13:00–13:30 | **F8** karanlık mod + Evet/Hayır (Sonnet) | — | |
| Paz 13:30–14:00 | Rapor ölçümleri (`analyze_code --json` → **D2** grafik) | D2 | |
| Paz 14:00–16:00 | **F9** hata düzeltme | — | 2–3 laptopla aynı WiFi'da gerçek deneme |
| Paz 16:00–18:00 | İYİ OLUR: **F11** referans çözüm / Excel; **F10** demo hazırlığı | — | |
| **Paz 18:00–23:59** | **TAMPON** — rapor bitir (`python docs/rapor/build_rapor.py`), son `pytest`, zip, teslim | | Herkes |

**Öncelik:** ZORUNLU = F0–F8 (F6'daki Excel "Kod Sonuçları" sayfası dahil) + final raporu. İYİ OLUR = F11.
VAKİT KALIRSA = F12 (.exe + tools/mingw), sözdizimi renklendirme, ölçüm kuyruğunda "kaçıncı sıradasın" bilgisi.
Bir adım uzarsa önce zorunlulara dön.

---

## Hocanın isterleri ↔ plan (izlenebilirlik tablosu)

Her satır hoca dokümanındaki bir cümledir. "Nerede" sütunundaki adım bitmeden o ister karşılanmış sayılmaz.
Teslimden önce bu tablo demo kontrol listesi olarak baştan sona denenir. (V) = vizede yapıldı, korunacak.

**Final isterleri**
| # | Hocanın isteği | Nerede | Demoda nasıl gösterilir |
|---|---|---|---|
| F-1 | Soru bankasına kodlama soruları ve test senaryolarının eklenmesi, öğrenci ekranında kod editörü | F3 (soru + test case + beklenen karmaşıklık), F5 (editör) | S2'yi Soru Bankası'nda aç; öğrenci ekranında editör |
| F-2 | Öğrenci kodunun anında derlenmesi ve derleme hatalarının gösterilmesi | F1, F4, F5 | Noktalı virgülü sil → "Derleme hatası" kutusu |
| F-3 | Kodun test senaryoları üzerinde çalıştırılması ve geçen test sonuçlarının öğrenciye gösterilmesi | F1, F4, F5 | "5 / 7 test geçti", tablo, gizli test ayrıntısı gizli |
| F-4 | Kodlama sorularında geçen test case oranına göre puanlama | F4 (K8) | Sonuçlar → puan dökümü |
| F-5 | Zaman karmaşıklığının (O(1), O(n), O(n²) vb.) sistem tarafından hesaplanması | F1 (ölçüm), F2 (sınıflandırma) | analyze_code tablosu; öğrencide "Karmaşıklığı Ölç" |
| F-6 | Yer (bellek) karmaşıklığının sistem tarafından hesaplanması | F1 (tepe bellek), F2 | S2 akış Kadane O(1) ↔ dizili Kadane O(n) |
| F-7 | Derleme, test ve karmaşıklık sonuçlarının tek raporda sunulması | F6 (CodeReportWidget) | Öğrenci detayında tek kart |
| F-8 | Öğrenci ve sınıf düzeyinde doğruluk ve karmaşıklık istatistikleri | F6 (Kod Analizi sekmesi + Excel) | Dağılım grafiği, öğrenci tablosu, Excel |
| F-9 | Bileşenlerin birleştirilmesi, sınıf ortamında çoklu öğrenciyle denenmesi, final raporu | F7 (40 sahte öğrenci), F9 (2–3 laptop), Final raporu | Yük testi özeti, rapor |

**Hedefler (1–12) ve çözüm yaklaşımı**
| Hocanın isteği | Nerede |
|---|---|
| H-1 Çoktan seçmeli ve C kodlama soruları aynı ekranda | (V) + F3 seed'deki "Final Demo" sınavı: 3 kod + 4 test sorusu tek sınavda |
| H-2 Log-in sayfaları ve backend | (V) |
| H-3 Gerçek zamanlı derleme ve test; hata varsa ekranda uyarı; puanın doğruluk ve karmaşıklığa bağlı hesaplanması | F1, F4, F5; K8 |
| H-4 Büyüyen girdilerle süre ölçümü, büyüme eğiliminden O(1), O(log n), O(n), O(n log n), O(n²) … | F1, F2 (K7). Sınır: O(log n) ile O(1) ölçümle ayrılamaz (bkz. Riskler); O(log n) beklenen soruda O(1) ölçülmesi "beklenenden iyi" sayılır, puan kaybı olmaz |
| H-5 Farklı boyutlarda bellek ölçümü ve büyüme eğilimi | F1, F2 (K7) |
| H-6 Elde edilen karmaşıklığın beklenen karmaşıklıkla ve öğrencinin teslim ettiği kodun karmaşıklığıyla karşılaştırılması | F6: her kod için ölçülen ↔ beklenen (✓/~/✗); Kod Analizi'nde öğrencilerin teslim ettiği kodların karmaşıklıkları yan yana (öğrenci tablosu); öğrenci tarafında F5 |
| H-7 Test sorularının cevap anahtarıyla, kod görevlerinin geçen test oranı ve karmaşıklık uygunluğuyla puanlanması; **ağırlıkların eğitmence ayarlanması** | (V) mcq; F4 (K8); F3 (sınav düzenleyicide Test % / Karmaşıklık %) |
| H-8 Soru bankası: merkezi saklama, düzenleme, yeniden kullanma | (V) + F3 (kod soruları da düzenlenir, çoğaltılır, arşivlenir) |
| H-9 Ödev/sınav oluşturma ve LAN üzerinden eş zamanlı dağıtım | (V) |
| H-10 Cevapların ve **kodların** merkezde toplanması; süre sonrası gönderime izin verilmemesi | (V) + F4: süre bitince run_code/measure_code da TIME_UP |
| H-11 Sınıf bazlı rapor: sınıf ortalaması, öğrenci başına doğru sayısı, süre ve bellek, karmaşıklık sonuçları | (V) ortalama/doğru sayısı + F6: kod doğru = tüm testler geçti; seçilen boyutta öğrenci başına süre (ms) ve bellek (KB); karmaşıklık dağılımı; Excel'e aktarma |
| H-12 Gönderim tarih/saatinin log dosyasında tutulması ve eğitmen arayüzünde görüntülenmesi | (V) |
| Öğrenci arayüzü: karmaşıklık sistem tarafından hesaplanır, öğrenci girmez ve değiştiremez | F5: sadece gösterilir, giriş alanı yok |
| Eğitmen arayüzü: kodlama sorusu için test senaryolarının yanında **beklenen zaman ve yer karmaşıklığını** tanımlar | F3: ikisi de zorunlu alan |
| Eğitmen arayüzü: öğrencilerin kodlarının doğruluk ve karmaşıklık sonuçlarını **karşılaştırmalı** görür | F6: Kod Analizi öğrenci tablosu (sonuçlar yan yana, sıralanabilir) |
| Eğitmen her ödev ve sınav için süre belirleyebilir | (V) |
| İnternet gerekmez, her şey yerel ağda | (V); gcc eğitmen bilgisayarında yerel (K4) |

**Teslim ve raporlama**
| Hocanın isteği | Nerede |
|---|---|
| IEEE formatı, en az 4 sayfa | "Final raporu" bölümü (mevcut şablon + build_rapor.py) |
| Özet, giriş, yöntem (algoritma açıklaması), akış diyagramı, UML, class diyagramı, kaba kod, sonuç | "Final raporu" bölümündeki kontrol listesi; D1–D3 |
| Demo: kodun herhangi bir kısmının açıklanması, algoritma mantığının anlatılması | F10 + her adımın K11 listesindeki "Sahibin anlaması gereken 3 şey" |

---

## Ortak kararlar (tüm promptlar buna uyar)

### K0. Kapsam kuralı (en önce bu)
Bu bir **okul projesi**. Sadece iki şey yapılır: (1) "Hocanın isterleri ↔ plan" tablosundaki bir satırı karşılayan iş,
(2) sistemin sınavda çökmemesi/donmaması/cevap kaybetmemesi/gizli testi sızdırmaması için gereken en basit önlem.
Bunların dışında **hiçbir şey eklenmez**: ekstra grafik, ekstra ayar, "ileride lazım olur" özelliği, endüstri düzeyinde
güvenlik (işletim sistemi yalıtımı vb.), olası ama pratikte görülmeyecek uç durumlar için karmaşık çözümler. İki çözüm
varsa daha basit ve demoda anlatılabilir olan seçilir. İnceleme (Codex) bir sorun bulursa önce "bu okul projesinde
gerçekten olur mu, olursa sınavı bozar mı?" diye bakılır; bozmuyorsa raporda sınırlama olarak yazılır, kod eklenmez.

### K1. Nerede çalışır
Derleme, test ve ölçüm **sunucuda** (eğitmen bilgisayarı) yapılır. Öğrenci bilgisayarında gcc gerekmez.
Gizli test case'lerin girdisi, beklenen çıktısı ve öğrencinin gizli testteki çıktısı **asla** istemciye gitmez.

### K2. Protokol eklemeleri (shared/protocol.py — F0'da yapılır)
| type | yön | payload |
|---|---|---|
| `run_code` | İstemci → Sunucu | `{exam_id, question_id, code}` (code ≤ 100 000 karakter) — derle + tüm testleri çalıştır (karmaşıklık YOK) |
| `run_result` | Sunucu → İstemci | `{question_id, compiled, compile_output, tests: [TestResultForStudent], passed, total}` |
| `measure_code` | İstemci → Sunucu | `{exam_id, question_id, code}` (code ≤ 100 000) — derle + karmaşıklığı ölç (yavaş; test çalıştırmaz) |
| `measure_result` | Sunucu → İstemci | `{question_id, compiled, compile_output, time_complexity, space_complexity, expected_time, expected_space, time_fit, space_fit, points: [{n, time_ms, memory_kb, status}], note}` |

- `measure_result`: karmaşıklıklar K3 ASCII etiketi veya null (= belirlenemedi); `expected_time`/`expected_space`
  her kod sorusunda doludur (F3'te zorunlu; protokolde yine de null kabul edilir, eski veri bozulmasın);
  `time_fit`/`space_fit` 1 / 0,5 / 0 veya null; `note` Türkçe kısa açıklama (ör. "Program büyük girdide hata verdi.").
  Ölçüm noktaları öğrencinin KENDİ programının süre/bellek değerleridir, gizli bilgi içermez.
  Beklenen karmaşıklık öğrenciye gösterilir (puanlama ölçütü şeffaf olsun).

- `TestResultForStudent`: `{order, hidden, status, time_ms, message, input, expected_output, actual_output}`
  - `status`: `passed | wrong_answer | time_limit | memory_limit | runtime_error`
  - `message`: Türkçe kısa açıklama (ör. "Bellek erişim hatası (geçersiz işaretçi)"), yoksa null.
  - **`hidden=True` ise `input`, `expected_output`, `actual_output` daima null.** (Öğrenci girdiyi ekrana
    yazdırıp gizli girdiyi öğrenemesin diye kendi çıktısı da gönderilmez.)
  - Görünür testlerde `actual_output` en fazla 2000 karakter (fazlası "…" ile kesilir).
- `QuestionForStudent.sample_tests: list[SampleTest{input, expected_output}]` — sadece `is_hidden=False` testler.
- Yeni `ErrorCode`: `RUN_BUSY` ("Önceki işlem bitmeden veya bekleme süresi dolmadan tekrar çalıştırılamaz.";
  hem `run_code` hem `measure_code` için), `COMPILER_MISSING` ("Sunucuda C derleyicisi bulunamadı, eğitmene haber verin."),
  `MEASURE_DISABLED` ("Karmaşıklık ölçümü şu an kapalı; kodun gönderildikten sonra yine değerlendirilecek.").
  `run_code`/`measure_code` için `NOT_AUTHENTICATED`, `TIME_UP`, `ALREADY_SUBMITTED`, `EXAM_NOT_ACTIVE`, `BAD_REQUEST` de kullanılır.
- `run_code` ve `measure_code` loglanmaz (sık gelir). Kodu kaydetmez; kayıt yine `save_answer` ile olur.

### K3. Veri tabanı (server/db/models.py — F0'da yapılır)
- `code_results`'a `tests_json TEXT` sütunu eklenir (+ `session.py` `ADDED_COLUMNS`).
- Karmaşıklık etiketleri veri tabanında ASCII: `O(1)`, `O(log n)`, `O(n)`, `O(n log n)`, `O(n^2)`, `O(n^3)`, `O(2^n)`.
  Arayüzde `²`, `³`, `ⁿ` ile gösterilir (`config.complexity_display()`).
- `code_questions.sizes_json`: artan tam sayı listesi, ör. `[1000, 2000, 4000]`.
- `code_questions.input_generator`: K6'daki adlardan biri.
- Bir cevabın güncel sonucu = o cevabın en son (`created_at`) `CodeResult` satırı.

`tests_json` biçimi (sunucu tarafı, gizliler dahil tam bilgi):
```json
[{"order": 1, "hidden": false, "status": "passed", "time_ms": 3.1, "memory_kb": 812,
  "message": null, "actual_output": "42\n"}]
```
`measurements_json` biçimi:
```json
{
  "version": 1,
  "code_hash": "sha256-hex",
  "baseline": {"time_ms": 11.8, "memory_kb": 780},
  "points": [{"n": 1000, "time_ms": 14.2, "memory_kb": 790, "status": "ok"}],
  "time":  {"complexity": "O(n)", "slope": 1.03, "valid_points": 5, "note": null, "cause": null},
  "space": {"complexity": "O(1)", "slope": 0.02, "valid_points": 0, "note": null, "cause": null},
  "fit":   {"time": 1.0, "space": 1.0, "combined": 1.0},
  "score": {"test_ratio": 1.0, "test_part": 14.0, "complexity_part": 6.0, "total": 20.0},
  "needs_review": false,
  "skipped_reason": null
}
```
`points[].status`: `ok | time_limit | runtime_error | memory_limit`.
`cause` (karmaşıklık null iken): `program_error` (öğrencinin programı üretilen girdide çöktü / bellek aştı / daha ilk
boyutlarda süre aştı) veya `insufficient` (program sorunsuz çalıştı ama sınıflandırmaya yetecek geçerli nokta çıkmadı).
Karmaşıklık hesaplanmadıysa (`skipped_reason`: "Derlenmedi", "Hiçbir test geçmedi", …) `time`/`space` null olur.

### K4. Derleme
- gcc arama sırası: ortam değişkeni `LABSINAV_GCC` → `<proje veya exe klasörü>/tools/mingw/bin/gcc.exe` → PATH'teki `gcc`.
- Komut: `gcc -std=c11 -O0 -Wall -static main.c -o prog.exe -lm` (Linux'ta `-static` yok, çıktı `prog`).
  **`-O0` şart**: daha yüksek optimizasyonda gcc toplama döngüsünü formüle çevirip O(n)'i O(1) gösterebilir.
- Derleme zaman sınırı `config.COMPILE_TIMEOUT_SEC` (15 sn). Çıktıdaki geçici klasör yolu `main.c` ile değiştirilir,
  en fazla 4000 karakter.
- Çalışma klasörü: **ASCII yollu** geçici klasör (Türkçe karakterli yol gcc'yi bozabilir). `tempfile.gettempdir()`
  ASCII değilse `C:\LabSinavTmp` (Linux'ta `/tmp/labsinav`). Her derleme kendi alt klasöründe, iş bitince silinir.
- **Başlık izin listesi:** sadece `#include <ad.h>` ve ad şu listedeyse: stdio.h, stdlib.h, string.h, math.h, limits.h,
  stdbool.h, stdint.h, ctype.h, float.h, assert.h, stddef.h, inttypes.h, time.h. `#include "..."`, yol içeren ve makroyla
  yapılan include reddedilir (sunucudaki dosyaların içeriği derleme hatasında görünmesin).
- **Yasak kullanım kontrolü** (derlemeden önce, kaynağın tamamında, satır sonunu da aşan regex): `system(`, `popen`,
  `_popen`, `fopen`, `fopen_s`, `_wfopen`, `freopen`, `fdopen`, `open(`, `_open(`, `_sopen`, `_wopen`, `remove(`, `rename(`,
  `unlink`, `rmdir`, `mkdir`, `exec…`, `spawn…`, `CreateProcess`, `ShellExecute`, `WinExec`, `LoadLibrary`, `socket`,
  `fork`, `asm`/`__asm__`, `##`, `#pragma`.
  Bulunursa derlenmez, `compile_output`: "Satır 7: 'system' kullanımı sınavda yasaktır." Atlatılabilir; raporda
  "güvenlik sınırları" olarak yazılır.

### K5. Çalıştırma, sınırlar, ölçüm
- Program Python `subprocess` ile çalışır; girdi **UTF-8 byte, BOM'suz**, sonu `\n` ile biter.
- **Windows: Job Object (ctypes, yeni bağımlılık yok)**: `ProcessMemoryLimit = memory_limit_mb`,
  `ActiveProcessLimit = 1` (system()/alt süreç açılamaz), `KILL_ON_JOB_CLOSE`. Süreç `CREATE_SUSPENDED` ile açılır,
  job'a atanır, sonra `NtResumeProcess` ile başlatılır (olmazsa normal başlat + hemen ata, raporda not).
- Ölçüm: **zaman = duvar saati** (süreç devam ettirildiği andan bittiği ana kadar; karmaşıklıkta tekrarların en
  küçüğü). F1 denemesinde CPU zamanı (`GetProcessTimes`) 15,6 ms adımlı çıktı, kullanılamaz; yine okunur ve
  `cpu_ms` olarak saklanır (bkz. `docs/OLCUM_NOTLARI.md`). Süreç `DETACHED_PROCESS` ile açılır (konsol yok,
  başlangıç ~6 ms). **Bellek = tepe bellek** (`JOBOBJECT_EXTENDED_LIMIT_INFORMATION.PeakProcessMemoryUsed`), KB.
  Job'a `DIE_ON_UNHANDLED_EXCEPTION` (çökünce hata penceresi açılmaz) ve bellek sınırı mesajı için completion port eklenir.
- **Hedef platform Windows'tur; demo Windows'ta yapılır.** Linux dalı sadece ekipte Linux kullanan geliştirici için
  "en iyi çaba"dır: `resource.setrlimit(RLIMIT_AS)` + `os.wait4` ile `ru_utime + ru_stime` ve `ru_maxrss`.
  F1 uzarsa Linux dalı **atlanır**: o zaman Windows dışında `PlatformNotSupportedError` ("Kod değerlendirme şu an sadece
  Windows'ta destekleniyor.") ve gcc testleri Windows dışında skip.
- Test başına süre sınırı `time_limit_ms` (duvar saati; aşılırsa job sonlandırılır → `time_limit`).
- stdout en fazla `config.MAX_OUTPUT_BYTES` (64 000) okunur; aşılırsa job hemen sonlandırılır → `runtime_error`,
  "Program çok fazla çıktı üretti (en fazla 64 000 bayt)."
- Durum eşlemesi: çıkış kodu 0 → çıktı karşılaştırılır (`passed`/`wrong_answer`); tepe bellek ≥ sınırın %95'i veya
  bellek sınırı mesajı (completion port) → `memory_limit`; diğer çıkış kodları → `runtime_error` + Türkçe mesaj
  (`0xC0000005` "Bellek erişim hatası (geçersiz işaretçi / dizi taşması)", `0xC00000FD` "Yığın taşması (sonsuz özyineleme?)",
  `0xC0000094` "Sıfıra bölme", diğer: "Program hata koduyla bitti: N").
- Çıktı karşılaştırma: `\r\n`→`\n`, her satırın sonundaki boşluklar ve sondaki boş satırlar yok sayılır.
- Testler tek değerlendirmede **sırayla** çalışır.

### K6. Girdi üreteçleri (evaluator/generators.py)
Hepsi `random.Random(n)` tohumuyla deterministik:
| Ad | Arayüz metni | Üretilen girdi |
|---|---|---|
| `int_n` | Sadece n | `n\n` |
| `array_n` | n ve n tam sayı | `n\n` + n adet [-1000, 1000] sayı (boşlukla) + `\n` |
| `sorted_array_n` | n ve sıralı n tam sayı | aynı, küçükten büyüğe |
| `string_n` | n uzunluğunda metin | `n\n` + n küçük harf + `\n` |

### K7. Karmaşıklık tahmini (evaluator/complexity.py)
1. **Taban ölçüm:** stdio kullanan en küçük program derlenip (`#include <stdio.h>` + bir sayı okuyup yazan `main`,
   girdi `"1\n"`) 5 kez çalıştırılır → `t0` (en küçük süre), `m0` (en küçük bellek). Böylece programın başlama süresi ve
   C kütüphanesinin sabit belleği ölçümden çıkarılır. Sunucu başına bir kez hesaplanıp önbelleğe alınır.
2. **Ölçüm:** ilk boyutta bir ısınma çalıştırması (sayılmaz). Sonra `sizes` küçükten büyüğe; her boyut
   `COMPLEXITY_REPEATS` (3) kez → süre = **en küçük**, bellek = **en büyük**. Bellek sınırı sorunun `memory_limit_mb`'si,
   çalıştırma süre sınırı `COMPLEXITY_RUN_TIMEOUT_SEC` (2 sn). Bir boyutta süre `COMPLEXITY_STOP_SEC` (0,5 sn) aşılırsa
   (bu nokta geçerlidir) veya zaman aşımı/hata olursa (bu nokta zaman için geçersizdir) **sonraki boyutlara geçilmez**.
   Toplam bütçe `COMPLEXITY_BUDGET_SEC` (20 sn; öğrenci ölçümünde `STUDENT_MEASURE_BUDGET_SEC`). Çıktı doğruluğu burada
   kontrol edilmez. Zaman aşımına uğrayan çalıştırmanın **tepe belleği bellek sınıflandırmasında kullanılır** (program
   girdiyi okuyup belleğini ayırdıktan sonra yavaş hesaplama yaparken durdurulmuştur).
3. **Geçerli noktalar:** `T(n) = süre − t0`, `T ≥ COMPLEXITY_TIME_FLOOR_MS` (20 ms) olanlar.
   Hızlı bilgisayarda 20 ms'yi geçen nokta 1–2 tane ise 5 ms'yi (`COMPLEXITY_TIME_FLOOR_LOW_MS`) geçenler de alınır.
   Bellek için `M(n) = bellek − m0`, `M ≥ COMPLEXITY_MEMORY_FLOOR_KB` (32 KB) olanlar.
4. **Az nokta:** geçerli nokta < 3 ise (zaman ve bellek ayrı ayrı):
   - program tüm boyutlarda sorunsuz çalıştı ve en büyük boyutta da eşiğin altında kaldı → **O(1)**;
   - program bir boyutta çöktü / bellek aştı → null, `cause = program_error`, note: "Program büyük girdide hata verdi.";
   - (sadece zaman) 3 geçerli nokta toplanmadan durma eşiği veya zaman aşımı geldi → null, `cause = program_error`,
     note: "Program bu girdi boyutları için çok yavaş." (Boyutlar beklenen çözüme göre seçildiği için, beklenen
     çözümden çok daha yavaş demektir. Eğitmen boyutları referans çözümle `analyze_code` ile / F11 ile doğrular.);
   - diğer durumlar → null, `cause = insufficient`, note: "Ölçüm yetersiz, eğitmen kontrol edecek."
5. **Sınıflandırma (oran sabitliği):** her aday `f` için `r_i = log(T_i) − log(f(n_i))`; skor = `r_i`'lerin standart sapması.
   En küçük skorlu aday seçilir. Daha basit bir adayın skoru en iyinin **1,1 katından** küçükse basit olan seçilir.
   `log f`: O(1)→0, O(log n)→log(log₂ n), O(n)→log n, O(n log n)→log n + log(log₂ n), O(n^2)→2 log n,
   O(n^3)→3 log n, O(2^n)→n·log 2 (taşma olmasın diye log uzayında).
   Zaman adayları: 7'si de. **Bellek adayları: O(1), O(n), O(n^2).**
6. Raporlama için log-log eğimi de hesaplanır (`slope`, en küçük kareler: log T ~ log n).
   Demoda anlatım: "boyut iki katına çıkınca süre 2 katına çıkıyorsa O(n), 4 katına çıkıyorsa O(n²)".
7. Sınıflandırma fonksiyonu **saf fonksiyondur** (`classify(points, candidates) -> (label|None, slope, valid_points)`),
   ölçüm koduna bağlı değildir; yapay verilerle test edilir.
8. **Öğrencinin gördüğü = puanlanan:** öğrenci ölçümü (`measure_code`) ve puanlama ölçümü aynı fonksiyonu kullanır.
   Sonuç `(question_id, code_hash)` anahtarıyla bellekte önbelleğe alınır (`code_hash` = kodun sha256'sı, baştaki/sondaki
   boşluklar atılmış). Puanlamada aynı kod için önbellekte sonuç varsa **yeniden ölçülmez**. Sunucu yeniden başlarsa
   önbellek boşalır, puanlamada tekrar ölçülür.

### K8. Puanlama (`code` soruları)
`p = geçen / toplam`, `u = uygunluk`, `w_test + w_karm = 1` (sınavdan, `exams.weight_*`):

**`puan = soru_puanı × (w_test × p + w_karm × u × p)`**  ( = `soru_puanı × p × (w_test + w_karm × u)` )

Yani karmaşıklık puanı **doğrulukla orantılıdır**: tamamen doğru kodda CLAUDE.md'deki formülle aynı sonucu verir;
yarı doğru kod karmaşıklık puanının da yarısını alır; hiç test geçmeyen kod (ör. boş program, "O(1)") 0 alır.
Eşik (ör. "%50") gibi keyfi bir sayı ve eşikte puan sıçraması yoktur. Demoda anlatım: "Yanlış sonuç veren kodun hızlı
olmasının değeri yok; verimlilik puanı, doğru çalıştığı kadar verilir."

- Uygunluk (her biri): ölçülen sıra ≤ beklenen → 1; bir sınıf kötü → 0,5; daha kötü → 0.
  Zaman sırası: O(1) < O(log n) < O(n) < O(n log n) < O(n²) < O(n³) < O(2ⁿ).
  **İstisna:** O(n) beklenirken O(n log n) ölçülürse uygunluk 1. Süre ölçümü bu ikisini güvenilir ayıramaz; bilgisayar
  meşgulken doğru O(n) çözümlerin yaklaşık yarısı O(n log n) ölçüldü (bkz. docs/OLCUM_NOTLARI.md).
  Bellek sırası (sadece ölçülebilen sınıflar): O(1) < O(n) < O(n²). Yani bellekte O(1) beklenip O(n) ölçülmesi "bir sınıf kötü".
- Beklenen zaman ve bellek karmaşıklığı her kod sorusunda zorunludur (hocanın isteği: eğitmen ikisini de tanımlar).
  Beklenen bellek seçenekleri O(1) / O(n) / O(n²).
- `u = (zaman uygunluğu + bellek uygunluğu) / 2`. B planı anahtarı: `config.SPACE_COMPLEXITY_IN_SCORE = False` yapılırsa
  (bellek ölçümü güvenilmez çıkarsa) `u = zaman uygunluğu`; bellek karmaşıklığı yine ölçülür ve raporda gösterilir.
- Ölçülemeyen karmaşıklık (K7 adım 4):
  - `cause = program_error` → o kısmın uygunluğu **0** (program büyük girdide çalışamıyorsa ölçeklenmiyor demektir;
    bu öğrencinin kodunun sonucudur).
  - `cause = insufficient` → o kısmın uygunluğu **0,5** ve `needs_review = true` (raporda sarı "Elle kontrol edin").
    Sistemin ölçemediği bir şey için öğrenci tam ceza almaz, ama tam puan da almaz; son sözü eğitmen elle puanla söyler.
- `p = 0` ise karmaşıklık ölçülmez (sonuç zaten 0; boşuna CPU harcanmaz).
- Derlenmezse 0 puan. Cevap boşsa veya başlangıç koduyla aynıysa 0 puan, değerlendirme yapılmaz.
- `is_correct = (geçen == toplam)`. `points_awarded` 2 basamağa yuvarlanır.
- Eğitmenin elle verdiği puan (`is_manual`) korunur (vizedeki kural).
- Değerlendirme (derleme/test/ölçüm) **yazma kilidinin dışında** yapılır; kilit sadece sonuç yazılırken alınır.
- Karmaşıklık ölçümü sunucu genelinde **tek tek** yapılır (K9'daki tek worker'lı `measure_executor`), gürültü azalsın.
- **Öğrenci karmaşıklığı sınav sırasında görebilir:** ayrı bir "Karmaşıklığı Ölç" düğmesiyle (`measure_code`).
  Ölçülen zaman/bellek karmaşıklığı, beklenen karmaşıklık, uygunluk (✓ / ~ / ✗) ve ölçüm tablosu gösterilir.
  Puan öğrenciye gösterilmez. Gönderimden sonra puanlama K7 adım 8'e göre önbellekten veya yeni ölçümle yapılır.
- Öğrenci ölçümü gerekirse `config.STUDENT_MEASURE_ENABLED = False` ile kapatılır (varsayılan True; kapalıysa sunucu
  `MEASURE_DISABLED` döner, öğrenci düğmesi gizlenir). Sunucu yük altında kalırsa B planı budur.
- Boş kod sayılan cevap (boş veya başlangıç koduyla aynı) sonuç ekranında da "boş" sayılır.

### K9. Eş zamanlılık
- **Bağlantı döngüsü bekletilmez:** ws_server her öğrencinin mesajlarını sırayla işler (`async for raw in websocket:
  await self._dispatch(...)`). Bu yüzden `run_code` ve `measure_code` handler'ları işi arka plan görevine verir
  (`server._spawn(...)`) ve hemen döner; sonuç hazır olunca `run_result` / `measure_result` gönderilir. Yoksa sırada
  bekleyen bir ölçüm o öğrencinin save_answer ve submit isteklerini dakikalarca bekletir.
- **Değerlendirme işleri asyncio'nun varsayılan thread havuzunu (`asyncio.to_thread`) KULLANMAZ.** Sunucudaki tüm
  veri tabanı işleri (save_answer, login, submit) o havuzda çalışır; sırada bekleyen 40 ölçüm o havuzun thread'lerini
  doldurursa cevap kayıtları gecikir. Bu yüzden iki ayrı `ThreadPoolExecutor` kullanılır ve iş `loop.run_in_executor`
  ile verilir: `run_executor` (max_workers = `config.EVAL_WORKERS` = `max(1, min(4, cpu_count // 2))`, derleme + test)
  ve `measure_executor` (max_workers = 1, karmaşıklık ölçümü; tek worker olduğu için ayrı kilide gerek kalmaz, puanlama
  ölçümleri de buraya verilir). Bekleyen işler executor'ın kendi kuyruğunda bekler, thread tutmaz.
- Kuyruktan sırası gelen bir öğrenci ölçümü başlamadan önce sınav hâlâ aktif mi ve öğrenci göndermemiş mi kontrol edilir;
  değilse ölçüm atlanır (boşuna CPU harcanmaz).
- **Kapanış takılmamalı:** sunucu durdurulurken (eğitmen uygulaması kapanırken) evaluator'a "dur" bayrağı verilir; çalışan
  programın job'u sonlandırılır, kuyruktaki işler iptal edilir (`executor.shutdown(cancel_futures=True)`). Yarım kalan
  puanlamalar mevcut mekanizmayla bir sonraki açılışta tamamlanır (`ungraded_submission_ids`). Uygulama kapanışı
  en fazla birkaç saniye sürmeli.
- Öğrenci başına aynı anda tek `run_code`; iki istek arası en az `RUN_COOLDOWN_SEC` (3 sn) → değilse `RUN_BUSY`.
- İstemci `RUN_CLIENT_TIMEOUT_SEC` (60 sn) içinde `run_result` gelmezse "Sunucu yoğun, biraz sonra tekrar deneyin" der.
- `measure_code`: öğrenci başına aynı anda tek ölçüm, iki ölçüm arası en az `MEASURE_COOLDOWN_SEC` (20 sn) → değilse `RUN_BUSY`.
  Ölçümler `measure_executor`'da sırayla yapılır (puanlama ölçümleriyle aynı kuyruk). Öğrenci ölçümünün bütçesi
  `STUDENT_MEASURE_BUDGET_SEC` (8 sn; puanlamada `COMPLEXITY_BUDGET_SEC` = 20 sn). Bütçe dolarsa o ana kadarki noktalarla
  sınıflandırılır. İstemci `MEASURE_CLIENT_TIMEOUT_SEC` (180 sn) içinde cevap gelmezse "Ölçüm sırası çok uzun, biraz sonra
  tekrar deneyin" der; beklerken "Ölçülüyor… (sıra varsa 1–2 dakika sürebilir)" gösterir.

### K11. Her adımın sonu: "SONRAKİ ADIMA GEÇMEDEN ÖNCE"
Her prompt bittiğinde Claude, cevabının **en sonuna** şu başlıkla, kullanıcının sırayla yapacağı numaralı bir liste yazar
(kısa, kopyala-yapıştır komutlarla, PowerShell):

```
## SONRAKİ ADIMA GEÇMEDEN ÖNCE (Fx → Fy)
1. Testler: çalıştırılacak komut(lar) ve beklenen sonuç (ör. "pytest → 0 failed, en az N passed").
2. Veri: seed'in yeniden çalıştırılması gerekiyor mu? (Gerekiyorsa uyarı: mevcut veriyi siler.)
3. Elle deneme: hangi uygulama hangi komutla açılacak, hangi ekranda neye tıklanıp ne görülmeli (3–6 madde).
4. Değişen dosyalar: `git status` ile beklenen dosya listesi; listede olmaması gereken dosya varsa uyar.
5. Commit: hazır `git add -A` ve `git commit -m "..."` komutları.
6. Codex: bu adımdan sonra Codex'e verilecek iş varsa adı (ör. "R1") ve hangi dosyalar.
7. Sahibin anlaması gereken 3 şey: bu adımda yazılan en önemli 3 fonksiyon/karar, birer cümle (demoda sorulabilir).
8. Açık kalanlar: yapılamayan, atlanan, ertelenen ya da sonraki adımı etkileyen her şey (yoksa "yok").
9. Kapsam kontrolü (K0): bu adımda promptta istenmeyen ya da hocanın isterlerinde karşılığı olmayan bir şey eklendi mi?
   Eklendiyse ne olduğunu ve neden gerektiğini yaz (yoksa "yok"). Promptta istenip yapılmayan bir şey kaldı mı?
10. Sıradaki adım: bu dosyadaki adı ve modeli (ör. "F2 — Sonnet"); bağımlılıkları hazır mı (✓/✗).
```
Bir maddede yapılacak bir şey yoksa "yok" yazılır, madde atlanmaz. Testlerden biri başarısızsa liste "ÖNCE ŞUNU
DÜZELT" maddesiyle başlar ve sıradaki adıma geçilmemesi söylenir. Aşağıdaki tablo her adımın listesine **mutlaka**
girmesi gereken özel kontrolleri verir:

| Adım | Listeye mutlaka girecek özel kontroller |
|---|---|
| F0 | "ORTAK DOSYA DEĞİŞTİ" özeti; seed + iki uygulamayla vize sınavı hâlâ baştan sona çalışıyor mu (sample_tests eklendi diye bozulmamalı); Codex'e C1 verildi mi |
| F1 | `docs/OLCUM_NOTLARI.md` sonucu: CPU zamanı ve bellek ölçümü güvenilir mi (K5 kararı geçerli mi); sonsuz döngü testinden sonra Görev Yöneticisi'nde `prog.exe` kalmamış olmalı; Codex R1 |
| F2 | 14:00 kontrol noktası komutları (`scripts/demo_code` için `analyze_code`, her dosya 2 kez) ve beklenen sonuç tablosu; uyuşmazsa B planı; Codex R2 |
| F3 | seed yeniden; Soru Bankası'nda kod sorusu ekle/düzenle/çoğalt; hatalı soru kaydedilmemeli; sınav ağırlığı kaydedilip tekrar açılınca doğru |
| F4 | Eğitmen + 1 öğrenciyle run_code, measure_code ve gönderim sonrası puan; `logs/instructor.log`'da hata yok; ölçüm sürerken eğitmen uygulaması birkaç saniyede kapanıyor; Codex R4 |
| F5 | `--demo` ile Derle ve Test Et + Karmaşıklığı Ölç; F4 bittiyse gerçek sunucuyla; Codex R3 |
| F6 | 3 öğrenci × 3 S2 çözümüyle tek rapor ve Kod Analizi sekmesi; beklenen dağılım ve puanlar (H bölümü); Excel'de "Kod Sonuçları" sayfası |
| Tümü | Bu adımla ilgili "Hocanın isterleri ↔ plan" tablosu satırları artık karşılanıyor mu (✓/✗) |
| F7 | `fake_students -n 40` özetinde hata 0, sızıntı 0; 40 kâğıdın puanlanma süresi (rapora yazılacak) |
| F8 | Windows karanlık moda alınıp iki uygulama kontrol; Evet/Hayır |
| F9 | Düzeltilen her hata için tekrar deneme adımı |
| F11/F12 | İlgili düğme / paket elle denenecek |


### K10. Yeni dosyalar ve sahipleri
| Dosya | Sahibi |
|---|---|
| `evaluator/compiler.py`, `runner.py`, `sandbox_win.py`, `generators.py`, `complexity.py` | D |
| `server/services/code_eval.py` (DB → evaluator köprüsü, öğrenciye/puanlamaya sonuç) | D |
| `scripts/analyze_code.py` (komut satırından ölçüm) | D |
| `instructor_app/ui/code_question_panel.py` (soru diyaloğunun kod kısmı) | B |
| `instructor_app/ui/code_report.py` (tek rapor kartı + Kod Analizi sekmesi) | D |
| `student_app/ui/run_panel.py` (Derle ve Test Et paneli) | C |
| `scripts/demo_code/*.c` (demo çözümleri) | Codex (C1) |

---

## F0 — Ortak sözleşme (Sonnet, ~45 dk, sahibi A — ORTAK DOSYA)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md dosyasındaki "Ortak kararlar" bölümünü (K0–K11) dikkatlice oku.
Finalin ortak sözleşmesini kuracağız; sonraki adımlar bunun üstüne paralel ilerleyecek.
Bu adımda evaluator, arayüz veya handler YAZMA; sadece aşağıdakiler.

1. shared/protocol.py (ORTAK DOSYA): K2'deki her şey — MsgType.RUN_CODE / RUN_RESULT / MEASURE_CODE / MEASURE_RESULT,
   RunCodeRequest, TestResultForStudent, RunResult, MeasureCodeRequest, MeasurePoint, MeasureResult, SampleTest,
   QuestionForStudent.sample_tests, ErrorCode.RUN_BUSY / COMPILER_MISSING / MEASURE_DISABLED, PAYLOAD_MODELS kayıtları.
   TestResultForStudent'ta hidden=True iken input/expected_output/actual_output'un dolu olmasını engelleyen bir pydantic
   model_validator ekle (yanlışlıkla sızmasın). Karmaşıklık alanları K3'teki etiketlerden biri veya null olsun (Literal).
2. server/db/models.py (ORTAK DOSYA): CodeResult'a tests_json (Text, NULL olabilir).
   server/db/session.py ADDED_COLUMNS'a ("code_results", "tests_json", "TEXT").
3. shared/config.py: K5–K9'daki sabitler (COMPILE_TIMEOUT_SEC, MAX_OUTPUT_BYTES, EVAL_WORKERS, RUN_COOLDOWN_SEC,
   RUN_CLIENT_TIMEOUT_SEC, MEASURE_COOLDOWN_SEC, MEASURE_CLIENT_TIMEOUT_SEC, STUDENT_MEASURE_ENABLED,
   STUDENT_MEASURE_BUDGET_SEC, SPACE_COMPLEXITY_IN_SCORE=True, COMPLEXITY_* sabitleri (REPEATS, RUN_TIMEOUT_SEC,
   STOP_SEC, BUDGET_SEC, TIME_FLOOR_MS, MEMORY_FLOOR_KB), DEFAULT_TIME_LIMIT_MS=2000, DEFAULT_MEMORY_LIMIT_MB=64,
   TIME_LIMIT_RANGE_MS=(100, 10000), MEMORY_LIMIT_RANGE_MB=(16, 512)),
   COMPLEXITY_CLASSES (K3'teki ASCII etiketler, küçükten büyüğe), SPACE_COMPLEXITY_CLASSES ("O(1)", "O(n)", "O(n^2)"),
   complexity_display(label) -> "O(n²)" gibi,
   INPUT_GENERATORS (K6: ad -> Türkçe arayüz metni), TOOLS_DIR (tools/mingw'nin arandığı klasör; frozen'da exe klasörü).
4. server/services/exam_session.py içinde _question_for_student: sample_tests'i sadece is_hidden=False testlerden doldur.
5. .gitignore'a tools/mingw/ ekle.
6. CLAUDE.md: protokol tablosuna run_code/run_result/measure_code/measure_result, hata kodlarına
   RUN_BUSY/COMPILER_MISSING/MEASURE_DISABLED, şemaya tests_json ekle; "Puanlama" bölümündeki code formülünü K8'deki
   orantılı formülle, ölçülemeyen karmaşıklık kurallarıyla ve bellek sırasıyla güncelle; "Klasör yapısı ve sahiplik"
   bölümüne K10'daki yeni dosyaları ekle; "Kod standartları"na şu kuralı ekle: "Derleme/çalıştırma/ölçüm işleri
   asyncio.to_thread ile değil, code_eval'deki ayrı executor'larla yapılır (varsayılan havuz veri tabanı işleri içindir)."
7. Testler: protocol encode/decode (run_code, run_result, measure_code, measure_result), hidden testte input doluysa
   doğrulama hatası, geçersiz karmaşıklık etiketi reddediliyor, exam_start'ta gizli testin girdisi/çıktısı JSON metninde
   HİÇ geçmiyor (test içinde geçici bir kod sorusu oluşturarak; seed.py'ye dokunma), eski veri tabanına tests_json
   sütununun eklendiği migration testi.

Bitince cevabında büyük harfle "ORTAK DOSYA DEĞİŞTİ" yaz ve neyin değiştiğini listele. Tüm pytest geçmeli.
Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (A):** `pytest` geçiyor mu? `git diff shared/protocol.py` çıktısını oku — K2 ile birebir aynı mı?

---

## F1 — Derleyici + güvenli çalıştırıcı (Opus, ~2,5 sa, sahibi D) — KRİTİK

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (özellikle K4, K5) bölümünü oku.
evaluator/ paketini yazacağız: C kodunu derleme ve test case'lerle güvenli çalıştırma. Bu paket veri tabanını
BİLMEZ (saf Python + subprocess); sunucu ileride onu çağıracak. Windows 11 + WinLibs gcc 16 (PATH'te) kullanıyorum.

0. Önce 15 dakikalık bir deneme (spike) yap ve bulguları docs/OLCUM_NOTLARI.md'ye yaz (raporda kullanacağız):
   - ASCII geçici klasörde `gcc -std=c11 -O0 -static` ile derleme çalışıyor mu, Türkçe karakterli yolda (ör. proje klasörü
     Masaüstü) çalışıyor mu?
   - Job Object ile CPU zamanı (GetProcessTimes) hangi çözünürlükte (15,6 ms adım mı)? 1 ms, 50 ms, 300 ms süren
     programlarda ölçüm ne veriyor?
   - PeakProcessMemoryUsed 1 MB, 4 MB, 40 MB ayıran programlarda doğru mu?
   - Windows Defender ilk çalıştırmayı ne kadar yavaşlatıyor?
   Bulgu K5'teki kararı bozuyorsa (ör. CPU zamanı kullanılamaz) bana söyle ve duvar saati + en küçük süre yöntemine geç.

1. evaluator/compiler.py:
   - find_gcc() -> Path | None (K4 arama sırası).
   - check_banned(code) -> list[str] (Türkçe, satır numaralı; K4 listesi).
   - compile_c(code) -> CompileResult(ok, exe_path, output, work_dir). Bağlam yöneticisi olarak kullanılabilsin:
     `with compile_c(code) as result:` bitince work_dir silinsin.
   - gcc yoksa CompilerMissingError (Türkçe mesajlı).
2. evaluator/sandbox_win.py: Job Object (ctypes) — oluştur, sınırları ayarla, suspended süreci ata ve başlat,
   CPU zamanı + tepe bellek oku, sonlandır. Her fonksiyon kısa ve Türkçe yorumlu olsun (demoda anlatılacak).
3. evaluator/runner.py:
   - RunLimits(time_limit_ms, memory_limit_mb, max_output_bytes), RunOutcome(status, exit_code, stdout,
     cpu_ms, wall_ms, peak_memory_kb, message).
   - run_program(exe, input_text, limits) -> RunOutcome — Windows'ta sandbox_win, Linux'ta K5'teki basit yol.
     stdout okuma ayrı thread'de ve sınırlı; süre aşımında job sonlandırılır.
   - outputs_match(expected, actual) -> bool (K5 kuralı).
   - TestCaseSpec(input, expected_output, hidden), TestOutcome(order, hidden, status, time_ms, memory_kb, message,
     actual_output); run_tests(exe, tests, limits) -> list[TestOutcome].
   - Çökme kodlarını Türkçe mesaja çeviren tablo (K5).
   - Çalıştırmayı dışarıdan durdurabilme: run_program'a bir iptal (threading.Event) parametresi; set edilince job
     sonlandırılır (sunucu kapanışı için, K9).
   - Uygulama çökerse geçici klasörler kalabilir: evaluator ilk kullanıldığında kendi geçici kök klasöründeki 1 günden eski
     alt klasörleri silsin.
4. tests/test_evaluator_runner.py (gcc yoksa skip): doğru program, yanlış çıktı, derleme hatası (çıktıda geçici yol yok,
   "main.c" var), yasak `system("dir")` derlenmiyor, sonsuz döngü → time_limit ve süreç gerçekten öldü,
   1 GB malloc + bellek doldurma → memory_limit, NULL işaretçi → runtime_error + Türkçe mesaj, 10 MB çıktı basan program
   sunucuyu şişirmiyor, "\r\n"/sondaki boşluk farkı geçiyor, stdin'de BOM yok. Testler toplam 30 sn'yi geçmesin.

UI veya veri tabanı koduna dokunma. Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (D):** `pytest tests/test_evaluator_runner.py -v`. `docs/OLCUM_NOTLARI.md`'yi oku: CPU zamanı ve bellek
ölçümü güvenilir mi? Görev Yöneticisi'nde sonsuz döngü testinden sonra `prog.exe` kalmamalı.

### F1-D — Codex R1 düzeltmeleri (Sonnet medium, ~30 dk, sahibi D) — F2 ile aynı anda değil, F2'den hemen sonra

R1 bulguları koda bakılarak doğrulandı (19 Ara). Aşağıdakiler gerçek ve düzeltilecek; diğerleri F4/F5'e taşındı ya da
bilinen sınırlama olarak raporlanacak (bkz. "R1 değerlendirmesi" notu, F1-D'nin altında).

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K4, K5) bölümünü oku. evaluator/ (F1) yazıldı; Codex incelemesi
şu sorunları buldu ve hepsi doğrulandı. Sadece evaluator/ ve tests/test_evaluator_runner.py içinde düzelt:

1. Başlık izin listesi (K4 güncellendi): #include sadece `#include <ad.h>` biçiminde ve şu standart başlıklardan biriyse
   serbest: stdio.h, stdlib.h, string.h, math.h, limits.h, stdbool.h, stdint.h, ctype.h, float.h, assert.h, stddef.h,
   inttypes.h, time.h. `#include "..."`, mutlak/göreli yol, makroyla include ve listede olmayan her başlık derlenmeden
   reddedilir ("Satır N: bu başlık sınavda kullanılamaz: ..."). (Neden: `#include "C:/.../labsinav.db"` derleme hatası
   çıktısında sunucudaki dosyaların içeriğini gösterebilir.)
2. Yasak kontrolü kaynağın tamamında yapılsın: `system\s*\(` gibi desenler satır sonunu da aşsın (`system` ile `(` farklı
   satırda olunca kaçıyordu). Satır numarası eşleşmenin başladığı satır olsun.
3. Yasak listeye sadece şunları ekle (K4): `##` (makroyla yasak kelime oluşturma) ve `#pragma`. Başka ekleme yapma.
4. Hiçbir bekleme süresiz olmasın: derleme süre aşımındaki taskkill çağrısına timeout (5 sn) ver; job sonlandırıldıktan
   sonraki proc.wait() de süreli olsun (5 sn, olmazsa proc.kill() + tekrar süreli bekleme). Okuma/yazma thread'leri daemon
   olsun; thread hâlâ çalışıyorsa boruyu kapatmaya çalışıp takılma.
5. compile_output her durumda (yasak mesajları ve açıklama eki dahil) toplam en fazla 4000 karakter olsun — tek bir kesme
   fonksiyonu.
6. Durum önceliği: çıktı sınırı aşıldıysa (output_exceeded) süre sınırından önce gelsin → runtime_error (K5).
7. Testler: include izin listesi (izinli başlık geçer; "..."/yol/listede olmayan başlık reddedilir), satır sonuyla bölünmüş
   `system\n(` yakalanır, `##` reddedilir, 10 000 yasak kullanımda bile compile_output ≤ 4000, çıktı+süre birlikte aşılınca
   runtime_error.

Bunlar dışında evaluator'a yeni özellik ekleme (okul projesi kapsamı; basit ve anlatılabilir kalsın).

shared/, server/ ve arayüz dosyalarına dokunma. Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**R1 değerlendirmesi (19 Ara):**
| Bulgu | Karar |
|---|---|
| 2 (include ile dosya sızıntısı), 9 (satır sonu atlatması), 6 ve 7 (süresiz bekleme), 13 (4000 sınırı), 15 (durum önceliği) | Gerçek ve basit → F1-D |
| 5 (gcc çıktısının sınırsız okunması), 14 (süre ölçümünün birkaç ms geç başlaması), 4 (testler arası dosya), 8 (boru kapatma) | Gerçek ama okul projesinde pratik etkisi yok / F1-D'deki daemon thread + yasak liste yeterli → yapılmıyor |
| 1 Dosya/ağ erişimi işletim sistemi düzeyinde kapalı değil | Okul projesi kapsamı dışı (AppContainer vb.). Başlık izin listesi + yasak liste + Job (alt süreç yok) yeterli → raporda **güvenlik sınırları** |
| 3 Gizli testte çıkış kodu mesajla sızabilir | Gerçek → F4 (gizli testte `message` sabit genel metin) |
| Durum ve süre bilgisinin gizli girdiyi dolaylı taşıması | K2'nin bilinçli kabul ettiği risk; gizli testte süre de gönderilmez (F4) → kalan kanal sadece geçti/kaldı. Raporda sınırlama |
| 17 Elle puan sonrası yarım puanlama kurtarılamayabilir | Gerçek → F4 (kurtarma sorgusu "puanlanmamış, elle olmayan cevap var mı" diye baksın) |
| Entegrasyon: aynı bağlantıda istekler sırayla bekleniyor | **Kritik, gerçek** (`ws_server.py:238`) → F4 + K9 |
| Entegrasyon: executor, kilit dışı, kapanış, gizli alan filtreleme | Zaten F4'te |
| Entegrasyon: istemcide geç gelen sonuçlar | F5'e eklendi |
| 10, 11, 12, 16 (vizeden kalan uç durumlar) | Düşük olasılık → F9'da vakit kalırsa |
| 18, 19 Linux dalı | Linux "en iyi çaba" (K5); demo Windows → dokunulmaz, raporda not |

---

## F2 — Karmaşıklık + girdi üreteçleri + komut satırı aracı (Sonnet, ~2 sa, sahibi D)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K6, K7, K8) bölümünü oku. evaluator/compiler.py ve
evaluator/runner.py hazır (F1); docs/OLCUM_NOTLARI.md'deki ölçüm bulgularını da oku.

1. evaluator/generators.py: K6'daki 4 üreteç; generate(name, n) -> str. Bilinmeyen ad → ValueError (Türkçe).
2. evaluator/complexity.py:
   - classify(points: list[tuple[int, float]], candidates: list[str]) -> Classification(label | None, slope,
     valid_points, note) — SAF fonksiyon, K7 adım 4–6.
   - fit_score(measured, expected, cause, kind: "time" | "space") -> float (K8: 1 / 0,5 / 0, sıra kind'e göre;
     measured None iken cause=program_error → 0, cause=insufficient → 0,5).
   - measure_baseline() (önbellekli) ve measure(exe, generator, sizes, budget_sec) -> Measurements (K7 adım 1–3; points
     listesi K3'teki measurements_json "points" biçiminde; bütçe dolunca o ana kadarki noktalarla devam).
   - analyze(exe, generator, sizes, expected_time, expected_space, budget_sec) -> dict (K3'teki measurements_json'un
     time/space/fit/baseline/points kısımları; K7 adım 4'teki cause ayrımı: program_error / insufficient).
   - Modül başında, adım adım Türkçe açıklayan bir docstring yaz (demoda hocaya bu anlatılacak).
3. scripts/analyze_code.py:
   `python -m scripts.analyze_code dosya.c --generator array_n --sizes 1000,2000,4000 [--expected-time "O(n)"]
    [--expected-space "O(1)"] [--json cikti.json]`
   Ekrana tablo yazsın: n | süre (ms) | bellek (KB) | durum; altta taban ölçüm, zaman ve bellek karmaşıklığı,
   log-log eğimi, uygunluk. --json verilirse measurements_json biçiminde dosyaya yazsın (rapordaki grafik bunu okuyacak).
4. tests/test_complexity.py:
   - Yapay veri: gürültüsüz n, n log n, n², n³, 2ⁿ, sabit doğru sınıflanıyor; %10 gürültülü n, n², n³, 2ⁿ, sabit doğru
     sınıflanıyor (n log n gürültüyle test EDİLMEZ — n'den ayrılamayabilir, bu bilinen sınırlamadır); 3'ten az geçerli
     nokta → O(1) / program_error (çökme, çok yavaş) / insufficient ayrımı; zaman aşımına uğrayan noktanın belleği
     kullanılıyor; fit_score tablosu (zaman sırası ve bellek sırası ayrı, K8).
   - Gerçek (gcc yoksa skip, @pytest.mark.slow): O(n) ve O(n²) iki küçük C programı ayrılıyor.
   - Üreteçler deterministik (aynı n → aynı metin).
5. pytest.ini'ye "slow" marker'ı ekle.

Sonra scripts/demo_code/ klasöründeki demo kodlarla (varsa; README'sinde beklenen sonuçlar yazıyor) aracı çalıştır ve
sonuçları bana tablo olarak göster. Beklenenle uyuşmayan varsa nedenini açıkla, eşikleri (config) ayarlamayı öner.
Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (D) — 14:00 KONTROL NOKTASI:**
```powershell
python -m scripts.analyze_code scripts/demo_code/s2_kaba_kuvvet.c --generator array_n --sizes 125,250,500,1000,2000,4000,8000,16000,32000,64000,128000,256000,512000,1024000 --expected-time "O(n)" --expected-space "O(1)"
```
Beklenen tablo (README'de; zaman/bellek): `s1_toplam_formul` O(1)/O(1) · `s1_toplam_dongu` O(n)/O(1) ·
`s2_kadane_akis` O(n)/O(1) · `s2_kadane_dizi` O(n)/O(n) · `s2_kaba_kuvvet` O(n²)/belirlenemedi (bilinen sınırlama, F2 bulgusu) · `s3_fib_dongu` O(1)/O(1)
(zaman beklenenden iyi) · `s3_fib_ozyineleme` O(2ⁿ)/O(1).
Her birini 2 kez çalıştır; sonuç değişiyorsa gürültü var → "Riskler" bölümü.

### F2-D — Codex R2 düzeltmeleri (Sonnet medium, ~30 dk, sahibi D) — F1-D commit'lendikten sonra

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K0, K6, K7) bölümünü oku. evaluator/complexity.py (F2)
yazıldı; Codex incelemesi şu sorunları buldu ve doğrulandı. Sadece evaluator/complexity.py, evaluator/generators.py,
scripts/analyze_code.py ve tests/test_complexity.py içinde düzelt:

1. Tekrarlar: bir boyutta hata veya zaman aşımı yoksa COMPLEXITY_REPEATS tekrarın hepsi yapılsın; durma eşiği
   (COMPLEXITY_STOP_SEC) tekrarların EN KÜÇÜK süresine uygulansın (şu an ilk çalıştırma eşiği aşınca diğer tekrarlar
   yapılmıyor; eğitmen bilgisayarındaki anlık yavaşlık doğru çözümü "çok yavaş" gösterebiliyor).
2. Bütçe: her çalıştırmadan önce kalan bütçeye bak, bitmişse yeni çalıştırma başlatma. Ölçüm bütçe yüzünden yarıda
   kaldıysa (tüm boyutlar denenmedi) ve 3'ten az geçerli nokta varsa sonuç O(1) veya program_error OLMASIN,
   cause = insufficient olsun. O(1) sadece tüm boyutlar sorunsuz çalıştıysa verilir (K7 adım 4).
3. Hata/zaman aşımı olan noktada gösterilen süre başarısız çalıştırmanın süresi olsun (şu an başarılı bir tekrarın
   kısa süresi gösterilebiliyor).
4. Boyut sınırı: generators.py'de üreteç başına en büyük n tanımla (int_n: 2 000 000 000; array_n, sorted_array_n,
   string_n: 2 000 000) ve boyut ≥ 2 şartı; aşılırsa Türkçe ValueError (eğitmen yanlışlıkla 256 000 000 elemanlı dizi
   girerse eğitmen bilgisayarı donmasın). F3 soru doğrulaması bu sınırları kullanacak.
5. analyze_code.py: --json dosyası yazılamazsa ham traceback değil Türkçe mesaj.
6. Testler (run_program taklit edilerek, gcc gerektirmeden): ilk tekrar yavaş/sonrakiler hızlıyken ölçüm sürüyor;
   bütçe yarıda kesince insufficient (O(1) değil); başarısız noktanın süresi; üreteç sınırı ve n < 2 reddi.

Bunlar dışında değişiklik yapma (K0). Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**R2 değerlendirmesi (19 Ara):**
| Bulgu | Karar |
|---|---|
| 1 (çok büyük boyut eğitmen PC'sini dondurur), 2 (bütçe kesilince yanlış O(1)), 3 (ilk tekrarda durma), 5 (bütçe kontrolü), 6 (yanlış süre), 8 (CLI traceback), 9 (testler) | Gerçek, puanı veya eğitmen PC'sini etkiliyor, düzeltmesi birkaç satır → F2-D |
| 7 (n = 1 noktası) | F2-D'deki "boyut ≥ 2" şartı + F3 doğrulaması |
| 4 (taban ölçümünü iptal edebilme) | Taban ölçümü toplam ~40 ms; kapanışı fark edilir geciktirmez → yapılmıyor (K0) |
| Raporda sınırlama önerilen 5 madde | Raporun "sınırlamalar" kısmına (çoğu zaten orada); kod eklenmez |

---

## F3 — Soru bankası: kod sorusu + sınav ağırlıkları + seed (Sonnet, ~2,5 sa, sahibi B)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K3, K6, K8, K10) bölümünü oku. Eğitmenin kod sorusu
ekleyebilmesini ve sınavda puan ağırlıklarını ayarlayabilmesini sağlayacağız.

1. server/services/question_bank.py:
   - TestCaseDraft(input, expected_output, is_hidden), CodeDraft(starter_code, expected_time, expected_space,
     input_generator, sizes: list[int], time_limit_ms, memory_limit_mb, test_cases); QuestionDraft'a code: CodeDraft | None.
   - Doğrulama (Türkçe): en az 1 test, en az 1 GÖRÜNÜR test (öğrenci örneği görsün), beklenen çıktı boş olamaz;
     beklenen zaman karmaşıklığı ZORUNLU (config.COMPLEXITY_CLASSES), beklenen bellek karmaşıklığı ZORUNLU
     (config.SPACE_COMPLEXITY_CLASSES); üreteç geçerli; boyutlar 3–20 adet, ≥ 2, kesin artan ve üretecin en büyük n
     sınırının altında (evaluator/generators.py'deki sınırlar, F2-D);
     süre/bellek sınırı config aralıklarında.
     "Kod soruları Final'de eklenecek" hatasını kaldır.
   - create/update/get_question/duplicate_question/preview_question kod verisini (CodeQuestion + TestCase) taşısın.
     Sınavda kullanılmış soru kuralları (arşivleme) aynen geçerli.
2. instructor_app/ui/question_dialog.py + YENİ instructor_app/ui/code_question_panel.py:
   - Tür listesinde "Kod (C programlama)" artık seçilebilir.
   - Kod paneli: başlangıç kodu (eşit genişlikli editör, varsayılan "#include <stdio.h>\n\nint main(void) {\n    \n    return 0;\n}\n"),
     beklenen zaman karmaşıklığı (7 seçenek) ve beklenen bellek karmaşıklığı (O(1) / O(n) / O(n²)) — açılır liste,
     config.complexity_display ile "O(n²)" gösterimi; zaman listesinde O(log n) için ipucu: "Ölçümde O(1)'den ayrılamaz;
     O(1) ölçülürse beklenenden iyi sayılır."; girdi üreteci (açılır liste), boyutlar (virgülle; üretece göre varsayılan
     doldur: int_n → 1000000'dan 256000000'a ikişer kat, array_n/sorted_array_n/string_n → 125'ten 1024000'a ikişer kat),
     ipucu: "Boyutları, beklenen çözüm en büyük boyutlarda 0,05–0,5 sn sürecek şekilde seçin (scripts/analyze_code ile deneyin).",
     süre sınırı (ms), bellek sınırı (MB).
   - Test case tablosu: # | Girdi (ilk satır) | Beklenen çıktı (ilk satır) | Gizli ☐; Ekle / Düzenle / Sil / Yukarı / Aşağı.
     Ekle/Düzenle küçük bir diyalog açar: iki çok satırlı eşit genişlikli alan + "Gizli test" kutusu.
   - Kısa ipucu metni: "Gizli testlerin girdisi ve çıktısı öğrenciye hiçbir zaman gösterilmez."
   - Önizleme: görünür testler "Örnek girdi / Örnek çıktı" olarak görünsün.
3. Sınav ağırlıkları: server/services/exam_admin.py ExamDraft'a weight_tests, weight_complexity (toplam 1, ikisi de 0–1;
   doğrulama Türkçe), create/update/get/duplicate taşısın. instructor_app/ui/exam_editor_dialog.py başlığına
   "Kod sorularında puan: Test %[70] — Karmaşıklık %30" (tek sayı kutusu 0–100, adım 5; diğeri otomatik).
4. scripts/seed.py: "Kod" kategorisi + 3 demo kod sorusu (docs/PROMPTLAR_FINAL.md H bölümü: S1 toplam, S2 en büyük alt dizi,
   S3 Fibonacci mod 1e9+7), her birinde 2 görünür + 3 gizli test (beklenen çıktıları doğru hesapla; scripts/demo_code/README.md
   varsa oradaki testleri kullan), beklenen karmaşıklıklar ve boyutlar H bölümündeki gibi; gizli testlerden en az biri
   büyük girdi olsun (S3'te n = 10^8: özyinelemeli çözüm bu testte süre aşar veya yığın taşar; S3'ün diğer 4 testi n ≤ 30,
   n = 0 ve n = 1 dahil). S2'nin testleri küçük kalsın (n ≤ 1000):
   kaba kuvvet çözüm tüm testleri geçsin, farkı sadece karmaşıklık göstersin (demo senaryosu). Yeni taslak sınav: "Final Demo — Kod Sınavı",
   1. Öğretim A, 30 dk, 3 kod sorusu (20'şer puan) + 4 test sorusu (10'ar puan), ağırlık 0,7 / 0,3.
5. Testler: tests/test_question_bank.py (kod sorusu ekle/düzenle/çoğalt, her doğrulama hatası),
   tests/test_exam_admin.py (ağırlık doğrulama/kaydetme), tests/test_seed.py (kod soruları ve demo sınavı var).

student_app/ ve server/net/ dosyalarına dokunma. Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (B):** `python -m scripts.seed` → eğitmen uygulaması → Soru Bankası'nda kod sorusu ekle (2 görünür + 1 gizli test),
düzenle, çoğalt. Görünür testi olmayan / boyutları azalan soru kaydedilmemeli. Sınav düzenleyicide ağırlığı %60 yap, kaydet, tekrar aç.

---

## F4 — Sunucu: run_code + measure_code + kod puanlama (Opus, ~3 sa, sahipleri A ve D)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (tamamı, özellikle K2, K3, K7 adım 8, K8, K9) bölümünü oku.
evaluator/ (F1, F2), protokol (F0) ve kod soruları (F3) hazır. Sunucuyu bunlara bağlayacağız.

1. YENİ server/services/code_eval.py (D):
   - load_spec(question_id) -> CodeSpec (testler gizliler dahil, sınırlar, üreteç, boyutlar, beklenen karmaşıklıklar; get_session).
   - run_for_student(spec, code) -> RunResult (protokol modeli): derle + tüm testler; K2 gizlilik kuralı burada uygulanır.
     Görünür testte actual_output'u 2000 karakteri geçmeyecek şekilde kes ve sonuna "…" ekle (protokol modeli 2000'den
     uzun değeri REDDEDER, kesme işi burada). compile_output da en fazla 4000 karakter. gcc yoksa CompilerMissingError.
     **Gizli testte** `message` programın etkileyebileceği hiçbir bilgi taşımaz (çıkış kodu, sayı yok): duruma göre sabit
     metin ("Yanlış çıktı", "Süre sınırı aşıldı", "Bellek sınırı aşıldı", "Çalışma hatası") ve `time_ms` = null
     (Codex R1-3: öğrenci gizli girdiyi çıkış koduna/süreye kodlayıp öğrenemesin).
   - measure_for_student(spec, code) -> MeasureResult: derle + karmaşıklık ölçümü (bütçe STUDENT_MEASURE_BUDGET_SEC),
     sonucu K7 adım 8'deki önbelleğe yaz.
   - evaluate_for_grading(spec, code, full_points, weight_tests, weight_complexity) -> CodeEvaluation
     (compiled, compile_output, passed, total, tests_json listesi, measurements dict, points, is_correct) — K8'deki tüm kurallar
     (orantılı formül, program_error → 0, insufficient → 0,5 + needs_review, p = 0 ise ölçüm yok). Karmaşıklık için önce
     önbelleğe bak (aynı question_id + code_hash), yoksa ölç (bütçe COMPLEXITY_BUDGET_SEC) ve önbelleğe yaz.
   - K9'daki iki executor bu modülde tanımlanır (run_executor, measure_executor) + shutdown(): dur bayrağı, çalışan job'u
     sonlandır, kuyruğu iptal et. Puanlama da karmaşıklık ölçümünü measure_executor'a verip sonucunu bekler.
   - Bu modül write_session KULLANMAZ; uzun işler kilitsiz.
2. server/services/exam_session.py (A): check_can_run_code(student_id, exam_id, question_id, now) — sınav aktif mi,
   öğrencinin mi, gönderilmemiş mi, süre dolmamış mı, soru bu sınavda ve tipi 'code' mu; uygun değilse ExamSessionError
   (mevcut kodlarla). measure_code da aynı kontrolü kullanır.
3. server/net/ws_server.py (A): handle_run_code ve handle_measure_code:
   - K9: öğrenci başına ayrı meşgul bayrakları + bekleme süreleri (run 3 sn, measure 20 sn) → RUN_BUSY;
     iş asyncio.to_thread ile DEĞİL, loop.run_in_executor(code_eval.run_executor / measure_executor, ...) ile;
     ölçüm sırası gelince sınav hâlâ aktif mi kontrolü (K9); gcc yoksa COMPILER_MISSING;
     STUDENT_MEASURE_ENABLED False ise MEASURE_DISABLED; beklenmeyen hata INTERNAL + logger.exception.
   - HANDLERS'a ekle. Öğrencinin bağlantısı koparsa sonuç gönderilemez, sessizce geç.
   - **Handler'lar işi `server._spawn(...)` ile arka plana verip hemen döner** (K9 "bağlantı döngüsü bekletilmez");
     sonuç hazır olunca cevap aynı `id` ile gönderilir.
   - Sunucu durdurulurken (_finish_background_tasks / stop) code_eval.shutdown() çağrılsın; kapanış takılmasın (K9).
   - grade_in_background / _grade_all da asyncio.to_thread yerine K9'daki executor'ları kullanacak şekilde çalışsın
     (puanlama içindeki derleme/test/ölçüm executor'a gider; veri tabanı okuma/yazma kısa işler olarak kalır).
4. server/services/grading.py (D): grade_submission kod sorularını da puanlasın:
   (a) get_session ile kod cevaplarını ve ağırlıkları oku → (b) her biri için kilitsiz code_eval.evaluate_for_grading →
   (c) write_session içinde CodeResult (tests_json, measurements_json) ekle, points_awarded / is_correct yaz, sonra mcq/classic
   puanlaması ve total_score eskisi gibi. is_manual cevaplara dokunma. gcc yoksa kod cevabı points_awarded=None kalsın,
   logla (diğer sorular yine puanlansın). Bellekteki önbellekte yoksa, önceki CodeResult'taki code_hash aynıysa onun
   karmaşıklık ölçümünü yeniden kullan (regrade ve sunucu yeniden başlatma sonrası hızlı olsun).
   ungraded_submission_ids(): sadece total_score boş olanları değil, "gönderilmiş ve otomatik puanı boş (points_awarded
   NULL), elle puanlanmamış (is_manual = 0) cevabı olan" kâğıtları da döndürsün (Codex R4-17: yarım kalan kod puanlaması
   sırasında eğitmen başka bir cevaba elle puan verirse total_score dolar ve kâğıt kurtarılmazdı).
   Modül docstring'indeki "code: FİNAL'de yazılacak" kısmını güncelle.
5. Sunucu açılışında gcc bulunamazsa observer ile eğitmen arayüzüne bir uyarı olayı gönder
   (on_evaluator_missing) — instructor_app/main.py'de durum çubuğuna kırmızı "C derleyicisi bulunamadı" yazdır; ayrıca
   instructor_app/ui/exam_builder.py'de sınav başlatılırken sınavda kod sorusu varsa ve gcc yoksa onay penceresine
   "Kod soruları değerlendirilemeyecek" uyarısı ekle (bu iki küçük arayüz değişikliğine izin veriyorum).
6. Testler (gcc yoksa ilgili testler skip):
   - tests/test_ws_exam_flow.py: run_code doğru kod → passed==total; derleme hatası → compiled False; gizli test bilgisi
     ham JSON mesajında YOK (girdinin metni aranarak; gizli testte message sabit, time_ms null); art arda iki istek → RUN_BUSY;
     uzun bir measure_code beklerken aynı öğrencinin save_answer'ı hemen save_ok alıyor (bağlantı döngüsü bekletilmiyor); gönderdikten sonra → ALREADY_SUBMITTED;
     mcq sorusuna run_code → EXAM_NOT_ACTIVE veya BAD_REQUEST; measure_code → measure_result (karmaşıklık alanları dolu
     veya note'lu null); 20 sn içinde ikinci measure_code → RUN_BUSY; STUDENT_MEASURE_ENABLED=False → MEASURE_DISABLED.
   - tests/test_grading.py: kod sorusu tam puan, yarı test (karmaşıklık kısmı da yarı — orantılı formül), hiç test geçmeyen
     (0 ve ölçüm çağrılmıyor), derleme hatası, program_error → uygunluk 0, insufficient → 0,5 + needs_review, boş cevap,
     elle puanın korunması, öğrencinin ölçtüğü kodla aynı kod gönderilince puanlamanın önbellekteki sonucu kullanması
     (karmaşıklık ölçümünü mock'layarak hızlı tut).
   - tests/test_code_eval.py: run_for_student gizlilik kuralı, önbellek anahtarı (boşluk farkı aynı hash),
     shutdown() çalışan uzun bir ölçümü birkaç saniye içinde durduruyor.
   - tests/test_ws_exam_flow.py: kuyrukta 10 ölçüm beklerken (ölçüm yavaş mock'lanarak) save_answer hâlâ hızlı cevap
     alıyor (< 1 sn) — varsayılan thread havuzunun dolmadığının kanıtı.

CLAUDE.md'de puanlama ve protokol bölümleri bu davranışla uyumlu mu kontrol et, değilse güncelle.
Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (A, D):** `pytest`. Sonra eğitmen + 1 öğrenci: Final Demo sınavını başlat, öğrenci S2'ye kaba kuvvet çözümü yazıp gönder →
birkaç saniye sonra Sonuçlar'da puan oluşmalı (rapor ekranı F6'da). `logs/instructor.log`'da hata olmamalı.
(F5 henüz bitmediyse öğrenci tarafı için `tests/test_ws_exam_flow.py` yeterli; elle deneme F5'ten sonra.)

---

## F5 — Öğrenci ekranı: Derle ve Test Et + Karmaşıklığı Ölç (Sonnet, ~2,5 sa, sahibi C) — F1/F2 ile paralel yürüyebilir

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K2, K8, K9) bölümünü oku. Protokol F0'da hazır
(run_code / run_result / measure_code / measure_result / sample_tests). Öğrenci uygulamasına kod çalıştırma ve
karmaşıklık ölçme özelliği ekleyeceğiz. Sunucu tarafı ayrı bir adımda yazılıyor; sen sadece student_app/ altında çalış (ve testler).

1. student_app/net/client.py: run_code(exam_id, question_id, code) ve measure_code(...) istekleri;
   run_result_received(RunResult) ve measure_result_received(MeasureResult) sinyalleri; bu isteklere gelen error'lar mevcut
   error_received(code, message, request_type) ile gelsin. RUN_CLIENT_TIMEOUT_SEC / MEASURE_CLIENT_TIMEOUT_SEC içinde
   cevap gelmezse run_timed_out(question_id) / measure_timed_out(question_id) sinyali. Zaman aşımına uğrayan istek bekleyen
   istekler listesinden silinsin; sonradan aynı id ile gelen geç cevap yok sayılsın (ekranda eski sonuç belirmesin).
2. student_app/ui/exam_widgets.py CodeEditor: satır numaraları, Tab = 4 boşluk, Enter'da önceki satırın girintisini koru.
   Soru metninin altında görünür örnek testler: "Örnek girdi" / "Örnek çıktı" kutuları (eşit genişlikli, kopyalanabilir).
3. YENİ student_app/ui/run_panel.py (kod editörünün altında):
   - "▶ Derle ve Test Et" düğmesi (Ctrl+Enter). Basınca "Derleniyor ve test ediliyor…" + düğme pasif.
   - Derleme hatası: kırmızı çerçeveli, eşit genişlikli, kaydırılabilir metin kutusu ("Derleme hatası:" başlığıyla).
   - Başarılıysa özet: "5 / 7 test geçti" (yeşil tam, turuncu kısmi, kırmızı sıfır) + "Gizli testler: 2 / 3".
   - Tablo: # | Tür (Örnek / Gizli) | Sonuç (✓ Geçti, ✗ Yanlış çıktı, ⏱ Süre aşıldı, Bellek aşıldı, Çalışma hatası) | Süre (ms).
     Görünür test satırı seçilince altta "Girdi / Beklenen / Senin çıktın" yan yana; gizli testte "Bu testin ayrıntıları gizlidir."
   - RUN_BUSY / zaman aşımı / COMPILER_MISSING mesajları panelde Türkçe gösterilsin (pencere açmadan).
   - Bağlantı yokken, sınav bitince ve gönderildikten sonra düğme pasif.
   - Her sorunun son sonucu, sorular arasında gezinince kaybolmasın (bellekte tut).
   - İkinci düğme "📈 Karmaşıklığı Ölç": basınca "Ölçülüyor… (sıra varsa 1–2 dakika sürebilir)", düğme pasif.
     Sonuç kutusu: "Zaman: O(n²) — beklenen O(n) ✗", "Bellek: O(1) — beklenen O(1) ✓" (uygunluk 1 → ✓ yeşil, 0,5 → ~ turuncu,
     0 → ✗ kırmızı, null → "belirlenemedi" + note), altında küçük ölçüm tablosu (n | süre ms | bellek KB) ve açıklama:
     "Girdi büyüdükçe programının süresinin nasıl arttığına bakılarak hesaplandı. Puanın bir kısmı buna göre verilir."
     Ölçülen kod, editördeki koddan farklıysa (öğrenci sonra değiştirdiyse) kutunun üstünde "Kod değişti, tekrar ölçün" uyarısı.
     MEASURE_DISABLED gelirse düğme gizlenir. Ölçüm sırasında Derle ve Test Et çalışmaya devam eder.
4. student_app/demo.py + demo_exam.json: demo sınavına bir kod sorusu (sample_tests ile). --demo modunda sunucu yok:
   kodda "HATA" geçiyorsa sahte derleme hatası, yoksa 1,5 sn sonra sahte "3/4 geçti" sonucu; Karmaşıklığı Ölç → 2 sn sonra
   sahte "O(n²), beklenen O(n)" sonucu (kodda iki "for" varsa) veya "O(n)".
5. Testler: tests/test_student_client.py (run_code ve measure_code mesajları doğru zarf, sinyaller, zaman aşımları),
   run_panel için qt testi (sonuç modeli → tablo satırları, gizli testte ayrıntı yok, uygunluk renkleri, "Kod değişti" uyarısı).

Görünüm mevcut student_app/ui/style.py temasıyla tutarlı olsun. Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (C):** `python -m student_app.main --demo --no-kiosk` → kod sorusunda Derle ve Test Et, "HATA" yazıp tekrar dene,
Karmaşıklığı Ölç. F4 bittikten sonra gerçek sunucuyla: derleme hatası, sonsuz döngü (⏱), doğru çözüm, S2 kaba kuvvet → O(n²) ✗,
Kadane → O(n) ✓.

---

## F6 — Tek rapor + sınıf bazlı kod istatistikleri + Excel (Sonnet, ~3 sa, sahibi D)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K3, K8) bölümünü oku. Kod soruları puanlanıyor ve
code_results tablosunda tests_json + measurements_json (K3 biçimi) var. Eğitmen sonuç ekranına final raporlarını ekleyeceğiz.

1. server/services/results.py:
   - CodeReport (bir kod cevabının tek raporu): compiled, compile_output, testler (gizliler dahil — eğitmen görür:
     girdi, beklenen, öğrencinin çıktısı, durum, süre, bellek), passed/total, beklenen ve ölçülen zaman/bellek karmaşıklığı,
     uygunluklar, log-log eğimleri, ölçüm noktaları (n, süre, bellek, durum), puan dökümü (test kısmı, karmaşıklık kısmı),
     needs_review, skipped_reason. code_report(answer_id) ve AnswerDetail.code_report alanı.
   - StudentResultRow'a kod özeti: kod sorularında toplam geçen/toplam test.
   - is_blank: kod cevabı boşsa VEYA başlangıç koduyla aynıysa boş say (K8).
   - code_question_stats(exam_id) -> list[CodeQuestionStat]: cevaplayan, derlenen oranı, ortalama test geçme oranı,
     tam puan alan (= doğru) sayısı, ortalama puan, zaman karmaşıklığı dağılımı {etiket: sayı}, bellek dağılımı,
     beklenenle uyum oranı (zaman/bellek), "elle kontrol" sayısı.
   - code_student_rows(exam_id, question_id, n) -> öğrenci başına: no, ad, geçen/toplam, derlendi mi, ölçülen ve beklenen
     zaman/bellek karmaşıklığı, uyum, seçilen boyut n'deki süre (ms) ve bellek (KB) (o boyuta ulaşılmadıysa None), puan.
     (Hocanın isteği: "öğrenci bazında süre ve bellek sonuçları", "kodların sonuçlarını karşılaştırmalı görme" — bu tablo
     öğrencilerin sonuçlarını yan yana gösterir.)
2. YENİ instructor_app/ui/code_report.py:
   - CodeReportWidget (result_detail.py'deki kod kartının içi): üstte rozetler "Derlendi ✓", "Testler 7/10",
     "Zaman: O(n²) — beklenen O(n) ✗", "Bellek: O(1) — beklenen O(1) ✓"; sonra test tablosu, ölçüm tablosu
     (n | süre | bellek | durum), puan dökümü, K8'deki orantılı formülle ("Test: 7/10 × %70 × 20 = 9,8 · Karmaşıklık: 0,5 × 7/10 × %30 × 20 = 2,1 → 11,9"),
     ölçülemeyen karmaşıklıkta nedeni ("Program büyük girdide hata verdi → 0" / "Ölçüm yetersiz → 0,5, elle kontrol"), kodun kendisi
     (eşit genişlikli, salt okunur), needs_review ise sarı "Karmaşıklık belirlenemedi, elle kontrol edin" şeridi.
   - CodeAnalysisTab: kod sorusu seçici, özet kartları (cevaplayan, derlenen %, ortalama test geçme %, doğru sayısı,
     ortalama puan, beklenenle uyum %), zaman karmaşıklığı dağılımı çubuk grafiği (mevcut bar_chart.py),
     "Boyut: n = [açılır liste]" seçicisi ve öğrenci tablosu (code_student_rows; sıralanabilir).
3. instructor_app/ui/result_detail.py: kod soruları CodeReportWidget ile gösterilsin (elle puan verme aynen kalsın).
   instructor_app/ui/results.py: "Kod Analizi" sekmesi (sınavda kod sorusu yoksa pasif); öğrenci tablosuna "Kod testleri" sütunu.
   Puanlanmamış kâğıt varsa "Kod değerlendirmesi sürüyor (n kâğıt)…" bilgisi ve Yenile düğmesi.
   Yeniden puanlama (varsa) arayüzü dondurmasın: arka plan thread'i + bitince yenile.
4. ZORUNLU (hocanın "sınıf bazlı sonuç raporları üretir" isteği): server/services/import_export.py mevcut Excel
   dışa aktarmaya iki sayfa ekle: "Kod Sonuçları" (öğrenci no, ad, soru, derlendi, geçen/toplam, ölçülen/beklenen zaman ve
   bellek karmaşıklığı, uyum, test puanı, karmaşıklık puanı, toplam, elle kontrol) ve "Kod Özeti" (soru başına
   code_question_stats). Sınavda kod sorusu yoksa bu sayfalar eklenmez.
5. Testler: tests/test_results.py (code_report alanları, code_question_stats dağılımı, code_student_rows,
   başlangıç koduyla aynı cevap boş sayılıyor — CodeResult satırlarını elle oluşturarak, gcc gerektirmeden),
   tests/test_import_export.py (Kod Sonuçları ve Kod Özeti sayfaları), tests/test_results_ui.py (Kod Analizi sekmesi açılıyor,
   rapor kartı çiziliyor).

Bunlar dışında grafik veya rapor ekleme (okul projesi kapsamı).

UI doğrudan veri tabanı sorgusu yazmasın, sadece services/results.py'yi çağırsın. Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (D):** Final Demo sınavını 3 öğrenciyle çöz (H bölümündeki üç S2 çözümü). Sonuçlar → öğrenci detayı: tek raporda
derleme, test, karmaşıklık ve beklenenle karşılaştırma var mı? Kod Analizi sekmesinde zaman dağılımı: O(n) 2, O(n²) 1;
S2 puanları 20 / 18,5 / 15,5 (H bölümü). Boyut seçiciyle öğrencilerin süre/bellek değerlerini yan yana gör. Excel'e aktar → "Kod Sonuçları" ve "Kod Özeti" sayfaları.

---

## F7 — Entegrasyon + 40 öğrenciyle derleme yük testi (Sonnet, ~1,5 sa, sahibi A)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" (K2, K9) bölümünü oku. Tüm final özellikleri yazıldı;
sistemi çoklu öğrenciyle doğrulayacağız.

1. scripts/fake_students.py: kod sorularında sahte öğrenciler rastgele aralıklarla (cooldown'a uyarak) run_code göndersin;
   kod scripts/demo_code/ içinden rastgele seçilsin (doğru O(n), O(n²), derleme hatası; yoksa betiğin içindeki küçük örnekler).
   Gönderdikleri kodu save_answer ile de kaydetsinler. Özete ekle: run_code sayısı, ortalama / p95 / en yavaş run_result süresi,
   RUN_BUSY (beklenen, hata sayılmaz), gizli test bilgisi sızıntısı kontrolü (hidden testte input/actual_output dolu gelirse HATA).
   --run-rate seçeneği (öğrenci başına dakikada ortalama çalıştırma, varsayılan 4).
   Öğrencilerin --measure oranı kadarı (varsayılan 0.5) sınav boyunca 1–2 kez measure_code göndersin; özete measure_result
   ortalama / en uzun bekleme süresi ve MEASURE kuyruğunda en uzun bekleme eklensin. Ölçüm kuyruğu 40 öğrencide
   kabul edilemez uzunsa (en uzun bekleme > 3 dk) config ayarı öner (MEASURE_COOLDOWN_SEC, STUDENT_MEASURE_BUDGET_SEC).
   Yük altında doğruluk: sahte öğrencilerin measure_result'larında demo kodlarının karmaşıklığı README'deki beklenenle
   aynı mı, özete "yük altında doğru sınıflanan / toplam ölçüm" satırı ekle (zaman duvar saatiyle ölçüldüğü için
   aynı anda çalışan programlar ölçümü bozabilir; bozuyorsa Riskler'deki B planını uygula).
2. tests/test_e2e.py: gerçek sunucu + gerçek WebSocket istemcisiyle kod sorulu senaryo: giriş → sınav başlat → run_code →
   save_answer → submit → puanlama bitene kadar bekle (en fazla 60 sn) → kod cevabının puanı ve CodeResult var mı →
   süre sonrası run_code TIME_UP. (gcc yoksa skip, @pytest.mark.slow)
3. python -m scripts.seed --students 80 ile 40 öğrenci için çalıştırma talimatını README'ye yaz; benim yerime bir kez
   10 öğrenciyle kısa bir koşu yapıp (Final Demo sınavının süresini 3 dk yaparak) özeti göster.
   Darboğaz veya hata varsa bul ve düzelt.
4. README: "Kod soruları" bölümü (gcc gereksinimi, LABSINAV_GCC, tools/mingw, analyze_code kullanımı, sınırlar ve güvenlik notu).
   docs/SORUN_GIDERME.md: "C derleyicisi bulunamadı", "Kod çalıştırma çok yavaş", "Antivirüs derlenen programı engelliyor".

Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (A):** İki terminal: eğitmen uygulaması + `python -m scripts.fake_students -n 40`. Özette **hata 0**, sızıntı 0,
run_result p95 makul (birkaç saniye), **save_answer p95 vizedeki gibi onlarca ms'yi geçmiyor** (ölçümler kayıtları
yavaşlatmamalı). Sınav sürerken eğitmen uygulamasını kapatmayı dene: birkaç saniyede kapanmalı. Sınav bitince Sonuçlar'da 40 kâğıdın puanlanması kaç dakika sürdü? (Rapora yaz.)

---

## F8 — Görünüm: karanlık mod + Evet/Hayır (Sonnet, ~30 dk, sahipleri B ve C)

```
CLAUDE.md'yi ve docs/BILINEN_SORUNLAR.md'yi oku. Oradaki 3 görünüm sorununu düzelteceğiz.

1. Karanlık mod: asıl sorun (stil dosyasının yarısının okunmaması) F5 sonrası shared/theme.py'de düzeltildi; tablolar,
   düğmeler ve renkler artık geliyor. Kalan iş: karanlık modda köşe ve kaydırma alanları siyah kalıyor. shared/theme.py'ye
   apply_light_theme(app) yaz: app.styleHints().setColorScheme(Qt.ColorScheme.Light). instructor_app/main.py ve
   student_app/main.py QApplication oluşturur oluşturmaz çağırsın. Yetmezse app.setStyle("Fusion") ekle (eski tip
   kaydırma çubukları getirdiği için ilk tercih değil).
2. Soru numaraları ızgarası ve lejant aynı düzeltmeyle çözüldü; sadece doğru göründüğünü kontrol et, kod değiştirme.
3. Yes/No → Evet/Hayır: shared/theme.py'ye ask_yes_no(parent, title, text, yes_text="Evet", no_text="Hayır") -> bool yaz,
   BILINEN_SORUNLAR.md'de listelenen tüm QMessageBox.question çağrılarını bununla değiştir.
4. docs/BILINEN_SORUNLAR.md'yi güncelle (düzeltilenleri "Düzeltildi" olarak işaretle).
5. Testler: ask_yes_no için basit bir qt testi; tüm pytest geçmeli.

Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

**Test (B, C):** Windows'u **karanlık moda** al → iki uygulama da okunuyor mu? Sınav başlat penceresinde Evet/Hayır mı?
Öğrenci ekranında soru numaraları cevaplanınca yeşil mi?

---

## F9 — Hata düzeltme turu (Sonnet)

Elle denemelerde ve gerçek çoklu bilgisayar denemesinde bulunan hatalar için:
```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" bölümünü oku. Denemede şu hatalar bulundu.
Her birinin nedenini bul ve düzelt, sonra ne yaptığını ve nasıl test edeceğimi listele:
1. [Ne yaparken] → [Ne oldu] → [Ne olmalıydı] (varsa hata mesajı / logs/instructor.log satırı)
2. ...
Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

Vakit kalırsa F9'a eklenecek (Codex R1'deki vizeden kalan uç durumlar, düşük olasılık): aynı öğrenci yeniden girince eski
bağlantının kapatılana kadar istek yapabilmesi (ws_server.py:280); sınav dağıtılırken durdurulursa geç gelen open_submission
(exam_session.py:224); start/stop sırasında Qt thread'inin future.result() ile beklemesi (ws_server.py:202); silinemeyen
geçici klasörlerin yeniden denenmesi (compiler.py:208).

**Gerçek deneme (herkes, Paz 14:00):** 2–3 laptop aynı WiFi; eğitmen laptopunda güvenlik duvarı kuralları eklenmiş olsun.
Her öğrenci farklı bir çözüm (doğru, yavaş, derleme hatası) gönderir. Ekran görüntüleri rapor için alınır.

---

## F10 — Demo hazırlığı (Sonnet, herkes kendi modülü için, kod değiştirmez)

```
Ben bu projede [A: sunucu / B: eğitmen ekranları / C: öğrenci ekranları / D: puanlama + evaluator] kısmından sorumluyum.
[dosya yolları] dosyalarını bana, hocama demoda anlatacağım şekilde açıkla:
1. Genel akış (öğrenci "Derle ve Test Et"e basınca / sınavı gönderince hangi fonksiyon kimi çağırıyor), basit bir dille.
2. En önemli 3 fonksiyonu satır satır.
3. Hocanın sorabileceği 8 zor soru ve kısa cevapları (ör. "sonsuz döngüyü nasıl durduruyorsunuz?", "karmaşıklığı nasıl
   buluyorsunuz, O(n log n) ile O(n)'i / O(log n) ile O(1)'i ayırabiliyor musunuz?", "puan formülünde karmaşıklık neden
   doğrulukla çarpılıyor?", "bellek ölçümünü nasıl yapıyorsunuz?", "gizli testler neden öğrenciye gitmiyor?",
   "40 öğrenci aynı anda derlerse ne olur?", "öğrenci system("del ...") yazarsa?").
Kod değiştirme, sadece açıkla.
```
D için dosyalar: `evaluator/*.py`, `server/services/code_eval.py`, `server/services/grading.py`.

---

## F11 — İYİ OLUR: "Referans çözümle dene" (Sonnet, ~1 sa, sahipleri B ve D)

```
CLAUDE.md'yi ve docs/PROMPTLAR_FINAL.md "Ortak kararlar" bölümünü oku. Kod sorusu diyaloğuna (code_question_panel.py)
"Referans çözümle dene…" düğmesi ekle: eğitmen bir C çözümü yapıştırır; server/services/code_eval.py'ye eklenecek
evaluate_reference(code_draft, code) arka plan thread'inde (QThreadPool, arayüz donmasın) derler, tüm testleri ve karmaşıklık
ölçümünü çalıştırır; sonuç F6'daki CodeReportWidget ile gösterilir. Ölçülen ≠ beklenen ise veya geçerli nokta < 3 ise
uyarı: "Boyutları büyütün / küçültün". Test: code_eval.evaluate_reference için pytest (gcc yoksa skip). Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

## F12 — VAKİT KALIRSA: .exe + tools/mingw

```
CLAUDE.md'yi oku. build_tools/LabSinav-Egitmen.spec'i, exe klasörünün yanında tools/mingw/ varsa kullanılacak şekilde
belgeleyip README'ye "WinLibs zip'ini indirip dist/LabSinav-Egitmen/tools/mingw/ altına çıkarın" talimatını ekle
(gcc'yi pakete gömme, boyut çok büyük; exe klasörünün yolu Türkçe karakter içermemeli, ör. C:\LabSinav-Egitmen —
README'ye yaz). Öğrenci paketine gcc gerekmez. Paketlenmiş eğitmen exe'sinde find_gcc'nin
tools/mingw'yi bulduğunu --smoke-test ile doğrula. Önce planını göster. Bitince cevabının en sonuna K11'deki "SONRAKİ ADIMA GEÇMEDEN ÖNCE" listesini yaz.
```

---

## Codex (ChatGPT) işleri

Codex projeyi bilmez. Proje kökündeki **AGENTS.md** dosyası ona projeyi, şu anki durumu ve rolünü anlatır; Codex bu
dosyayı kendisi okur. Yine de her görevin başına şu girişi ekle:
*"Önce AGENTS.md, CLAUDE.md ve docs/PROMPTLAR_FINAL.md'deki 'Ortak kararlar' bölümünü oku."*
Codex depoyu GitHub'dan okuyorsa, önce son commit'lerin oraya gönderilmiş (push) olması gerekir.

### C1 — Demo C çözümleri (Cmt gece, sadece `scripts/demo_code/`)
```
scripts/demo_code/ klasörünü oluştur (başka hiçbir dosyaya dokunma). C11, sadece stdio.h/stdlib.h, dosya/sistem çağrısı yok.
Girdi stdin'den, çıktı tek satır sayı + "\n".
S1 "1'den n'e toplam" (girdi: n, 1 ≤ n ≤ 3·10^8, long long): s1_toplam_formul.c (O(1)), s1_toplam_dongu.c (O(n) döngü).
S2 "En büyük alt dizi toplamı" (girdi: n, sonra n tam sayı [-1000,1000]; boş olmayan alt dizi; hepsi negatifse en büyük eleman):
   s2_kadane_akis.c (O(n) zaman, O(1) bellek, diziye kaydetmeden), s2_kadane_dizi.c (O(n) zaman, malloc ile n'lik dizi → O(n) bellek),
   s2_kaba_kuvvet.c (diziye okur, iç içe iki döngü O(n²)).
S3 "Fibonacci mod 1000000007" (girdi: n, 0 ≤ n ≤ 10^8, F0=0 F1=1): s3_fib_dongu.c (O(n)), s3_fib_ozyineleme.c (düz özyineleme, O(2ⁿ)).
Hata örnekleri: hata_derleme.c (eksik noktalı virgül), hata_sonsuz_dongu.c, hata_bellek.c (döngüde 100 MB malloc + memset),
   hata_cokme.c (NULL işaretçiye yazma), hata_yasak.c (system("dir")).
README.md: her dosyanın beklenen zaman/bellek karmaşıklığı tablosu; her soru için 5 test case (2 görünür + 3 gizli: küçük, sınır,
   negatifler vb.) girdi ve beklenen çıktılarıyla (değerleri Python ile hesaplayıp doğrula); analyze_code için önerilen boyutlar:
   S1 int_n 1000000..256000000 (ikişer kat), S2 array_n 125..1024000 (ikişer kat), S3 int_n 20,22,...,40.
   S2 testlerinde n ≤ 1000 olsun; S3'te bir gizli test n = 100000000, diğer 4 test n ≤ 30 (n = 0 ve n = 1 dahil);
   S1'de bir gizli test n = 300000000 (döngü çözümü 2 sn sınırı içinde geçmeli).
Her C dosyasını gcc ile derleyip README'deki testlerle doğrula.
```

### R1–R4 — Kod incelemesi (salt okunur)
```
Şu dosyaları CLAUDE.md kurallarına ve docs/PROMPTLAR_FINAL.md "Ortak kararlar"a göre incele: [DOSYALAR].
HİÇBİR DOSYAYI DEĞİŞTİRME. Sadece bul ve listele:
- Hatalar (somut senaryo: hangi girdi/durum → ne yanlış olur), en ciddiden başla.
- Gizli test bilgisinin istemciye sızabileceği her yol.
- Süreç/handle/geçici dosya sızıntısı, öldürülemeyen süreç, kilitlenme (write_session içinde uzun iş), UI thread'ini donduran iş.
- Kuralların ihlali (UI'da doğrudan DB sorgusu, İngilizce kullanıcı mesajı, ham traceback).
Her madde: dosya:satır, sorun, önerilen düzeltme (kod yazmadan, 1–2 cümle).
Bu bir okul projesi (K0): her bulgu için "okul laboratuvarındaki gerçek bir sınavda olur mu, olursa sınavı bozar mı?"
sorusunu da cevapla ve bulguları buna göre "Düzeltilmeli" / "Raporda sınırlama olarak yazılmalı" diye ikiye ayır.
Endüstri düzeyinde çözüm önerme; en basit yeterli çözümü öner.
```
- **R1 (F1 sonrası):** `evaluator/compiler.py evaluator/runner.py evaluator/sandbox_win.py` — özellikle Job Object, süreç öldürme, çıktı sınırı.
- **R2 (F2 sonrası):** `evaluator/complexity.py evaluator/generators.py scripts/analyze_code.py` — gürültüye dayanıklılık, kenar durumlar (0/1 nokta, eşit süreler, log(0)).
- **R3 (F3 + F5 sonrası):** `server/services/question_bank.py instructor_app/ui/code_question_panel.py student_app/ui/run_panel.py student_app/net/client.py`.
- **R4 (F4 sonrası):** `server/services/code_eval.py server/services/grading.py server/net/ws_server.py server/services/exam_session.py` — sızıntı, kilit, eş zamanlılık; değerlendirme işi varsayılan thread havuzuna (asyncio.to_thread) düşüyor mu; kapanışta takılan iş var mı.

İnceleme bulgularını Claude'a F9 şablonuyla ver: "Codex incelemesi şunları buldu, doğrula; gerçekse düzelt, değilse neden değil açıkla."

### D1–D3 — Rapor şekilleri ve iskeletleri (sadece `docs/` altı)
```
D1 Şekiller: docs/sekiller/class.puml'e evaluator paketi (compiler, runner, sandbox_win, generators, complexity) ve
   server/services/code_eval.py sınıflarını ekle (koddan oku, uydurma) ve PNG üret. Yeni drawio + PNG:
   sekil4_degerlendirme_akis (yasak kontrolü → derle → testler → hiç test geçmedi mi? → karmaşıklık ölçümü (önbellekte
   var mı?) → sınıflandır → uygunluk → puanla),
   sekil5_run_code_sequence (UML sequence: öğrenci → ws_server → exam_session.check_can_run_code → code_eval → evaluator →
   run_result; ikinci bölüm measure_code → kuyruk → measure_result).
   Mevcut sekil1–3 stilini kullan.
D2 Grafik: docs/rapor/plot_complexity.py — analyze_code --json çıktılarını okuyup (birden çok dosya) log-log n–süre grafiği
   (her çözüm ayrı çizgi, eğim lejantta) ve n–bellek grafiği PNG olarak docs/sekiller/'e yazsın (matplotlib; sadece
   rapor için, requirements.txt'e EKLEME — dosyanın başına "pip install matplotlib" notu yaz).
D3 Pseudocode iskeleti: docs/rapor/bolumler/08_kod_degerlendirme.md'ye "Algoritma 3. Karmaşıklık tahmini" ve
   "Algoritma 4. Kod sorusu puanlama" — 05_pseudocode.md biçiminde, koddaki karşılıkları dosya:satır ile.
   Açıklama metinlerini "[EKİP YAZACAK]" olarak boş bırak. build_rapor.py'ye yeni bölüm ve şekilleri ekle.
```
> **Rapor metnini ekip yazar** (vizedeki kural: yapay zekâ ile yazılan rapor değerlendirilmiyor). Codex şekil, grafik,
> pseudocode iskeleti, biçim ve "koddaki karşılığı doğru mu" kontrolü yapar.

---

## Final raporu (ekip yazar; IEEE, en az 4 sayfa)

Mevcut vize raporu (`docs/rapor/`, şablon + `bolumler/*.md` + `build_rapor.py`) **final raporuna dönüştürülür**; ayrı
bir ek değil, tek ve bütün bir rapor teslim edilir. Hocanın istediği bölümlerin her biri olmalı:

| Hocanın istediği | Raporda nerede | Kim / ne zaman |
|---|---|---|
| Özet | Güncelle: final kapsamı (kod derleme, test, zaman/bellek karmaşıklığı, sınıf raporu) ve yeni sayılar | Ekip, Paz 18:00+ (sayılar F7 sonrası) |
| Giriş | Güncelle: problem tanımındaki "O(n²) ile O(n log n) aynı puanlanıyor" sorununa çözüm | Ekip, Cmt öğleden sonra |
| Yöntem (algoritma açıklaması) | Mevcut A–F + yeni: G. Kod derleme ve güvenli çalıştırma (Job Object, sınırlar, yasak liste) · H. Zaman ve bellek karmaşıklığı tahmini (K7: taban ölçüm, büyüyen boyutlar, oran sabitliği, log-log eğim) · I. Kod puanlama (K8 formülü ve gerekçesi) · J. Sınıf bazlı raporlama | Ekip; doğruluk kontrolü Codex |
| Akış diyagramı | Mevcut Şekil 2 + **Şekil 4 kod değerlendirme akışı** (D1) | Codex D1 |
| UML diyagramı | Mevcut Şekil 3 sequence + **Şekil 5 run_code/measure_code sequence** (D1) | Codex D1 |
| Class diyagramı | `class.puml` güncel hâli (evaluator + code_eval dahil, D1) | Codex D1 |
| Kaba kod (pseudocode) | Mevcut Algoritma 1–2 + **Algoritma 3 karmaşıklık tahmini** + **Algoritma 4 kod puanlama** (D3) | Codex iskelet, ekip açıklama |
| Test ve değerlendirme | pytest sayısı (güncel), demo çözümlerin sınıflandırma tablosu (F2 kontrol noktası), n–süre / n–bellek grafiği (D2), 40 öğrenci yük testi (F7: run_result süreleri, puanlama süresi), gerçek çoklu bilgisayar denemesi (F9) | Ekip, Paz 13:30+ |
| Sonuç | Güncelle: ne başarıldı + **sınırlamalar** (yavaş algoritmanın belleği ölçülemeyebilir → 0,5 + elle kontrol; O(1)–O(log n) ve O(n)–O(n log n) ayrımı, öğrenci kodu güvenliği, Windows ölçüm çözünürlüğü, boyutların eğitmence seçilmesi) + gelecek çalışma | Ekip, Paz 18:00+ |

Kontrol: IEEE şablonu (iki sütun, numaralı şekil/tablo, kaynakça), **en az 4 sayfa**, tüm şekiller metinde anılıyor,
sayılar ölçümlerle aynı. Son derleme: `python docs/rapor/build_rapor.py` → `docs/rapor/LabSinav_Rapor.docx` → PDF.

---

## H) Demo soruları ve senaryosu

Puanlar 20 puanlık soru, ağırlık %70 test / %30 karmaşıklık, K8 formülüyle: `20 × p × (0,7 + 0,3 × u)`.

| Soru | Üreteç / boyutlar | Beklenen (zaman / bellek) | Çözüm → ölçülen (zaman / bellek) → uygunluk → puan |
|---|---|---|---|
| S1 1'den n'e toplam | `int_n`, 10⁶ … 2,56·10⁸ (ikişer kat) | O(1) / O(1) | formül → O(1)/O(1) → u = 1 → **20** · döngü → O(n)/O(1) → zaman 2 sınıf kötü (0), bellek 1 → u = 0,5 → **17** |
| S2 En büyük alt dizi toplamı | `array_n`, 125 … 1 024 000 (ikişer kat) | O(n) / O(1) | akış Kadane → O(n)/O(1) → u = 1 → **20** · dizili Kadane → O(n)/O(n) → u = (1 + 0,5)/2 = 0,75 → **18,5** · kaba kuvvet → O(n²)/belirlenemedi (ölçüm yetersiz: yavaş olduğu için bellek farkı görünecek boyuta çıkılamıyor) → u = (0 + 0,5)/2 = 0,25 → **15,5**, "elle kontrol edin" işaretli |
| S3 Fibonacci mod 10⁹+7 | `int_n`, 20, 22 … 40 | O(n) / O(1) | döngü → O(1)/O(1) (zaman beklenenden iyi) → u = 1 → **20** · özyineleme → O(2ⁿ)/O(1) → u = 0,5; ayrıca n = 10⁸ gizli testinde süre aşar / yığın taşar → p = 4/5 → 20 × 0,8 × 0,85 = **13,6** |

Bu tablo F2 kontrol noktasında, F6 testinde ve demoda "beklenen sonuç" olarak kullanılır.

**Demo akışı (~6 dk):**
1. Komut satırı: `analyze_code` ile S2'nin üç çözümü → tablolar: boyut 2× olunca süre 2× / 4×, bellek sabit / 2×.
2. Eğitmen: Soru Bankası'nda S2'yi aç (test case'ler, gizli test, beklenen karmaşıklık, boyutlar). Final Demo sınavını başlat.
3. 3 öğrenci: biri derleme hatası görüp düzeltir, biri sonsuz döngüde "⏱ Süre aşıldı" görür. Bir öğrenci S2 kaba kuvvet
   çözümüyle testlerin hepsini geçer, **Karmaşıklığı Ölç**'e basar → "O(n²) — beklenen O(n) ✗"; Kadane'ye geçip tekrar
   ölçer → "O(n) ✓". (Sistemin öğrenciyi verimli koda yönlendirdiğini gösteren en güçlü an.) Üçü farklı S2 çözümü gönderir.
4. Sonuçlar → öğrenci detayı: tek rapor (derleme, testler, ölçüm tablosu + grafik, beklenenle karşılaştırma, puan dökümü).
5. Kod Analizi sekmesi: sınıfın karmaşıklık dağılımı ve öğrenci tablosu. Loglar sekmesi: gönderim saatleri.

---

## Riskler ve B planı

| Risk | Belirti | B planı |
|---|---|---|
| Bellek ölçümü güvenilmez | Aynı kodda bellek her çalıştırmada çok farklı / hep aynı | psutil ile çalışırken tepe bellek yoklama; olmazsa `SPACE_COMPLEXITY_IN_SCORE = False`: bellek karmaşıklığı ölçülüp raporda gösterilir ama puana sadece zaman girer (K8) |
| Zaman ölçümü gürültülü (F1'den beri zaman = duvar saati; aynı anda çalışan öğrenci programları ölçümü etkileyebilir) | analyze_code iki koşuda farklı sınıf veriyor, ya da F7'de yük altında demo kodlarının sınıfı değişiyor | `COMPLEXITY_REPEATS=5`, `COMPLEXITY_STOP_SEC=1.0`; ölçüm sürerken run_executor'a yeni iş verilmesin (ölçüm özel kilidi); son çare `gcc --coverage` satır sayımı (gürültüsüz, raporda alternatif yöntem) |
| n ile n log n ayrılmıyor | Doğru O(n) çözüm bazen O(n log n) görünür | Puan kırılmaz (K8 istisnası); demoda iddia edilmez, raporda sınırlama |
| O(log n) ile O(1) ayrılmıyor | log n'in büyümesi 20 ms eşiğinin altında kalır | Bilinen sınırlama: O(log n) beklenen soruda O(1) ölçülmesi "beklenenden iyi" → puan kaybı yok; raporda ve demoda açıkça söylenir ("hoca O(log n)'i nasıl buluyorsunuz?" sorusunun cevabı) |
| gcc Türkçe yol / Defender | Derleme hatası "No such file", ilk çalıştırma çok yavaş | ASCII geçici klasör (K4), ısınma çalıştırması; Defender'a `C:\LabSinavTmp` dışlaması (sadece eğitmen PC'si) |
| Öğrenci kodu zarar verir | — | Job Object + yasak listesi + geçici klasör; raporda "güvenlik sınırları" |
| 40 öğrenci aynı anda derler | run_result p95 > 15 sn | EVAL_WORKERS ve cooldown ayarı; öğrencilere "Sırada" mesajı |
| Öğrenci ölçüm kuyruğu uzar | measure_result bekleme > 3 dk | `MEASURE_COOLDOWN_SEC` 60'a, `STUDENT_MEASURE_BUDGET_SEC` 5'e; son çare `STUDENT_MEASURE_ENABLED=False` (puanlama yine ölçer, sadece öğrenci göremez) |
| Öğrencinin gördüğü ≠ not | "Ekranda O(n) diyordu" itirazı | K7 adım 8: aynı kod için puanlama önbellekteki sonucu kullanır; rapor kartında gösterilen ölçüm aynı ölçümdür |
| Puanlama uzun sürer | 40 kâğıt > 10 dk | COMPLEXITY_BUDGET_SEC düşür, code_hash önbelleği |
| Claude limiti biter | — | Sıradaki promptu Codex'e ver; limit açılınca Claude ile kontrol |
| Pazar 14:00'te F6 bitmedi | — | Kod Analizi sekmesi atlanır; öğrenci detayındaki tek rapor (ister 7) yeterli, sınıf istatistiği Excel'den |
| Demo bilgisayarı Linux | — | F1'deki Linux dalını o bilgisayarda bir kez dene; olmuyorsa demo Windows laptoptan |

---

## Teslimden önce kontrol listesi (Paz 18:00 sonrası)

- [ ] `pytest` tamamı geçiyor (gcc'li slow testler dahil, hiçbiri skip olmadan: `pytest -rs` ile skip nedenlerine bak)
- [ ] `python -m scripts.seed` → Final Demo sınavı baştan sona 2 öğrenciyle çözüldü, rapor ekranı doğru
- [ ] "Hocanın isterleri ↔ plan" tablosunun her satırı demodaki gibi elle denendi (✓ işaretlenerek)
- [ ] H bölümündeki puanlar Sonuçlar ekranında aynı çıktı
- [ ] Karanlık modda iki uygulama okunuyor
- [ ] README ve SORUN_GIDERME güncel, CLAUDE.md protokol tablosu güncel
- [ ] Rapor: ≥4 sayfa, IEEE şablonu; özet, giriş, yöntem, akış diyagramı, UML, class diyagramı, pseudocode, sonuç var
- [ ] `data/`, `logs/`, `.venv/`, `tools/mingw/` teslim zip'inde YOK
- [ ] Son commit atıldı; zip'i başka bir klasöre açıp README'deki kurulumla bir kez çalıştırıldı
