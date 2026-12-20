# Demo hazırlığı (F10)

Herkes kendi modülünü anlatır: **A** sunucu, **B** eğitmen ekranları, **C** öğrenci ekranları, **D** puanlama ve kod
değerlendirme. Her bölümde akış, en önemli 3 fonksiyon ve hocanın sorabileceği 8 soru var. Dosyayı açık tutup
fonksiyonu göstererek anlatın; ezberlemeyin.

## 1. Demo senaryosu (yaklaşık 10 dakika)

**Önceden:** `python -m scripts.seed` (sormadan mevcut bütün veriyi siler), gcc çalışıyor (`gcc --version`), başka ağır program
kapalı, iki bilgisayar aynı ağda, güvenlik duvarı kuralı eklenmiş. Yapıştırılacak çözümler: `scripts/demo_code/`.

| # | Kim | Ne gösterilir |
|---|---|---|
| 1 | B | Eğitmen girişi (`egitmen / egitmen123`). Soru Bankası → kod sorusu: testler, gizli test, beklenen karmaşıklık, boyutlar |
| 2 | B | **Referans çözümle dene…** → `s2_kadane_akis.c` → 5/5, ölçüm beklenenle uyumlu |
| 3 | A | Öğrenci uygulaması açılır, sunucuyu kendisi bulur, giriş (`260101001`, şifre aynı). Canlı Panel'de bağlı görünür |
| 4 | B | Sınavlar → **Final Demo** → Başlat |
| 5 | C | S1'e `hata_derleme.c`, sonra `hata_sonsuz_dongu.c`: anlaşılır hata, arayüz donmuyor |
| 6 | C | S1'e `s1_toplam_dongu.c`: 5/5. **Karmaşıklığı Ölç** → O(n), beklenen O(1) |
| 7 | A | Öğrenci uygulamasını kapat, yeniden gir: cevaplar yerinde. Loglar sekmesinde olaylar görünür |
| 8 | C | S2 `s2_kaba_kuvvet.c`, S3 `s3_fib_dongu.c` → Sınavı bitir |
| 9 | D | Sonuçlar → öğrenci raporu: S1 17, S2 15,5, S3 20 puan ve nedenleri. Kod Analizi sekmesi, Excel |

Bir şey ters giderse: sunucu bulunamazsa alt çubuktaki IP elle yazılır; gcc yoksa ve diğer sorunlarda `docs/SORUN_GIDERME.md`.

---

## 2. A — Sunucu

Dosyalar: `server/net/ws_server.py`, `server/net/discovery.py`, `server/services/exam_session.py`, `server/services/auth.py`,
`server/db/`, `shared/protocol.py`

**Akış.** Eğitmen uygulaması sunucuyu ayrı bir thread'de başlatır (`WsServer.start`). Öğrenci UDP yayınıyla sunucuyu bulur,
WebSocket ile bağlanır. Gelen her JSON mesajı `_dispatch` karşılar ve tipine göre handler'a verir:
`login → handle_login`, `save_answer → handle_save_answer → exam_session.save_answer`,
`submit → handle_submit → exam_session.submit → grade_in_background`,
`run_code → handle_run_code → code_eval.run_for_student`. Cevap, isteğin `id`'siyle döner.

**1. `WsServer._dispatch`** — bütün mesajların geçtiği kapı.
- `decode(raw)` JSON zarfını çözer; bozuksa `ProtocolError` olur.
- Giriş yapılmamışsa ve mesaj herkese açık tiplerden değilse `NOT_AUTHENTICATED` döner.
- Öğrenci başka yerden girmişse eski bağlantının mesajı işlenmez (`_is_current`).
- `HANDLERS` sözlüğünden doğru fonksiyon bulunur ve çağrılır.
- Her hata burada yakalanır: öğrenciye Türkçe mesaj gider, ayrıntı sadece loga yazılır, sunucu çalışmaya devam eder.

**2. `exam_session.save_answer`** — cevap kaydı.
- `write_session()` yazma kilidini alır; blok hatasız biterse commit, hata olursa rollback yapılır.
- `_load_exam_for_student`: sınav bu sınıfın mı, başladı mı, süresi doldu mu?
- `_check_not_submitted`: kâğıt gönderildiyse değiştirilemez.
- `_get_exam_question`: soru gerçekten bu sınavda mı?
- `_get_or_create_answer` + `_apply_answer`: varsa günceller, yoksa ekler; sadece soru tipinin alanını yazar.

**3. `WsServer._exam_ticker`** — süreyi bitiren döngü.
- Saniyede bir `finish_expired_exams` çağrılır; bitiş saati veri tabanındaki `ends_at`'ten okunur.
- Süresi dolan sınavda gönderilmemiş kâğıtlar otomatik gönderilir, öğrencilere `exam_end` gider, puanlama başlar.
- Hata olursa loglanır, döngü durmaz.

**Sorular**
1. *Neden HTTP değil WebSocket?* Sunucunun öğrenciye kendiliğinden mesaj atması gerekiyor (sınav başladı, süre uzadı, bitti).
   HTTP'de istemci sürekli sormak zorunda kalırdı.
2. *40 öğrenci aynı anda kaydederse SQLite kilitlenmez mi?* Bütün yazmalar tek kilitten (`write_session`) sırayla geçer ve
   her biri çok kısadır; WAL modu sayesinde okuma yazmayı beklemez. 40 sahte öğrencili testte hata alan öğrenci olmadı.
3. *Öğrenci bilgisayarının saatini değiştirirse?* Etkisi olmaz. Karar sunucunun saatiyle verilir; geç gelen istek `TIME_UP` alır
   ve loglanır. Öğrenci ekranındaki sayaç da sunucu saatine göre düzeltilir.
4. *Bağlantı koparsa?* İstemci kendisi yeniden bağlanıp giriş yapar, sunucu `exam_start`'ı kayıtlı cevaplarla tekrar yollar.
5. *Eğitmen uygulaması kapanırsa?* Cevaplar ve `ends_at` veri tabanındadır. Açılınca sınav kaldığı yerden sürer, süresi
   geçtiyse hemen bitirilir. Puanlanamadan kalan kâğıtlar da açılışta puanlanır (`_grade_leftovers`).
6. *Aynı öğrenci iki yerden girerse?* Son giriş geçerlidir; eski bağlantı kapatılır ve loglanır.
7. *Ağ trafiği şifreli mi?* Hayır, yerel ağda düz WebSocket kullanıyoruz. Şifreler veri tabanında bcrypt özeti olarak durur.
   Ağın dinlenmesi bu projenin kapsamında değil; gerekirse TLS (`wss`) eklenir.
8. *Bir işlem uzun sürerse diğer öğrenciler bekler mi?* Hayır. Veri tabanı ve bcrypt işleri `asyncio.to_thread` ile, derleme
   ve ölçüm ayrı executor'larla yapılır; ağ döngüsü hep boş kalır.

---

## 3. B — Eğitmen ekranları

Dosyalar: `instructor_app/ui/` (`question_bank.py`, `question_dialog.py`, `code_question_panel.py`, `reference_dialog.py`,
`exam_builder.py`, `live_panel.py`, `logs.py`), `instructor_app/server_bridge.py`, `server/services/question_bank.py`,
`server/services/exam_admin.py`

**Akış.** Ekranlar veri tabanına doğrudan dokunmaz, servis fonksiyonu çağırır. Soru kaydı: `question_dialog` formu
`QuestionDraft`'a çevirir → `question_bank.create_question` / `update_question` doğrular ve yazar. Sınav başlatma:
`ExamBuilderPage._start` → onay → `WsServer.start_exam` → öğrencilere `exam_start`. Öğrenci cevap kaydedince sunucu
`ServerBridge.on_answer_saved`'i çağırır → Signal → Canlı Panel satırını günceller.

**1. `ServerBridge`** — sunucu thread'i ile arayüz arasındaki köprü.
- Qt pencereleri sadece ana thread'den değiştirilebilir, sunucu ise başka thread'dedir.
- Sunucu `on_...` metotlarını kendi thread'inde çağırır; metot sadece `Signal.emit()` yapar.
- Qt sinyali ana thread'e taşır; tabloyu değiştiren kod orada çalışır.

**2. `ExamBuilderPage._start`** — sınavı başlatma.
- Seçili satır taslak değilse bir şey yapmaz.
- `_confirm_start` sınıfı, bağlı öğrenci sayısını, toplam puanı ve uyarıları gösterir; varsayılan düğme "Hayır"dır.
- `server.start_exam` işi sunucu thread'inde çalıştırır ve sonucunu bekler.
- Beklenen hata (`ExamSessionError`) Türkçe mesajla, beklenmeyen hata genel mesajla gösterilip loglanır.
- Başarılıysa liste yenilenir ve Canlı Panel'e geçilir.

**3. `question_bank.update_question`** — soruyu güncelleme.
- `_check_valid` taslağı denetler (boş metin, puan aralığı, doğru şık, test ve boyutlar).
- Soru başlamış bir sınavda kullanıldıysa reddedilir; yoksa eski sonuçlar bozulurdu. Eğitmen soruyu çoğaltıp kopyayı düzenler.
- `_apply_draft` şıkları, kabul edilen cevapları ve testleri taslaktakiyle değiştirir.

**Sorular**
1. *Arayüz neden donmuyor?* Sunucu ayrı thread'de, "Referans çözümle dene" ise `QThreadPool`'da çalışır; arayüz sadece sonucu gösterir.
2. *Kullanılmış soru silinirse?* Gerçekten silinmez, `is_archived` işaretlenir; eski sınavların sonucu bozulmaz.
3. *Canlı Panel bilgiyi nereden alıyor?* Cevap sayısını ve durumu veri tabanından (`get_live_snapshot`), kimin bağlı olduğunu
   sunucudan (`connected_students`), değişiklikleri sinyallerden.
4. *Süre uzatınca ne olur?* `ends_at` veri tabanında değişir, bağlı öğrencilere `exam_update` gider, sayaçları güncellenir.
5. *Referans çözümle deneme neden var?* Testi yanlış yazılmış ya da boyutları küçük bir soru, doğru çözüme puan kaybettirir.
   Eğitmen kendi çözümünü aynı testler ve boyutlarla sınavdan önce dener.
6. *Boyutlar neden önemli?* Küçük boyutta program birkaç ms'de biter ve ölçülemez. Boyutlar katlanarak büyümeli, en büyüğü
   rahat ölçülecek kadar sürmeli.
7. *Öğrencinin pencereden çıktığını nasıl anlıyorsunuz?* Öğrenci uygulaması odağı kaybedince `focus_lost` yollar; sunucu loglar,
   Canlı Panel sayar. Otomatik ceza yoktur, kararı eğitmen verir.
8. *Test ve karmaşıklık ağırlığını kim belirler?* Eğitmen, sınavı oluştururken. Toplamları 1'dir, varsayılan %70 / %30.

---

## 4. C — Öğrenci ekranları

Dosyalar: `student_app/net/client.py`, `student_app/ui/` (`exam_view.py`, `run_panel.py`, giriş ve bekleme ekranları)

**Akış.** Giriş: `ServerClient.login` → `_on_connected` → `_send_login` → `login_ok` → bekleme ekranı → `exam_start` →
`ExamView.load_exam`. "Derle ve Test Et": `RunPanel` → `ExamView._on_run_requested` → `ServerClient.run_code` → sunucu →
`run_result` → `_dispatch` → `ExamView.on_run_result` → `RunPanel.show_run_result`. Kod öğrencinin bilgisayarında **çalışmaz**.

**1. `ExamView._on_answer_changed` ve `flush_saves`** — otomatik kayıt.
- Süre dolduysa (`_locked`) değişiklik yok sayılır.
- Cevap önce bellekteki duruma, sonra bilgisayardaki yerel yedeğe yazılır.
- 2 saniyelik sayaç her tuşta baştan başlar; öğrenci durunca `flush_saves` çalışır (debounce).
- `flush_saves` yalnızca gönderilmemiş cevapları yollar; bağlantı yoksa bekletir, bağlanınca yollar.

**2. `ServerClient._on_text_message`** — gelen mesajı eşleştirme.
- JSON çözülür; çözülemeyen mesaj loglanıp atılır.
- `id` ile hangi isteğin cevabı olduğu bulunur, o isteğin zaman aşımı sayacı durdurulur.
- Kod isteğinin hatasıysa yalnızca o sorunun panelinde gösterilir.
- Diğerleri `_dispatch` ile tipine göre sinyale dönüşür; ekranlar sinyali dinler.

**3. `ExamView._on_countdown_tick`** — geri sayım.
- Kalan süre `clock.seconds_until(ends_at)` ile, sunucu saatine göre düzeltilmiş saatten hesaplanır.
- Eşikler geçilince uyarı bir kez gösterilir.
- 0 olunca son cevaplar gönderilir ve editörler kilitlenir; kâğıdı sunucu otomatik gönderir.
- Sunucuya hiç ulaşılamıyorsa kısa bir paydan sonra öğrenci ekranda kilitli bırakılmaz.

**Sorular**
1. *İnternet kesilirse?* İnternet gerekmez, sadece yerel ağ. Ağ koparsa öğrenci yazmaya devam eder; cevaplar yerel yedekte durur
   ve bağlantı gelince gönderilir.
2. *Elektrik kesilirse?* Sunucudaki kayıt ve yerel yedek durur; tekrar girince en son hali yüklenir.
3. *Neden her tuşta kaydetmiyorsunuz?* 40 öğrenci × her tuş gereksiz trafik olurdu. 2 saniye hem güvenli hem hafif.
4. *Öğrenci cevap anahtarını programdan çıkarabilir mi?* Hayır, anahtar istemciye hiç gelmez. Sunucu `QuestionForStudent`
   modeliyle yalnızca soruyu ve gizli olmayan testleri yollar.
5. *Gizli testte ne görünür?* Sadece geçti/kaldı ve sabit bir açıklama. Girdi, beklenen çıktı, süre ve çıkış kodu gelmez.
6. *Öğrenci düğmeye art arda basarsa?* Düğme iş bitene kadar kapanır. Sunucu da ayrıca denetler: iki test arası 3, iki ölçüm
   arası 20 saniye; erken istek `RUN_BUSY` alır.
7. *Geç gelen cevap başka soruyu bozar mı?* Hayır. Cevap `id` ile eşleşir ve soru numarası taşır; zaman aşımına uğramış
   isteğin cevabı yok sayılır.
8. *Neden istemcide thread yok?* `QWebSocket` Qt'nin olay döngüsünde çalışır; beklerken arayüzü durdurmaz.

---

## 5. D — Puanlama ve kod değerlendirme

Dosyalar: `evaluator/` (`compiler.py`, `runner.py`, `sandbox_win.py`, `generators.py`, `complexity.py`),
`server/services/code_eval.py`, `server/services/grading.py`

**Akış.** Derle ve Test Et: `handle_run_code` → `run_for_student` → `compile_c` (yasak denetimi + gcc) → `run_tests` →
`run_program` → Windows Job Object. Sınav gönderilince: `grade_submission` → `_evaluate` → `evaluate_for_grading` →
testler + `complexity.analyze` → `calculate_score` → `code_results` tablosu.

**1. `runner._run_windows`** — öğrenci programını güvenle çalıştırma.
- `create_job` bellek sınırı olan ve tek sürece izin veren bir Job Object açar.
- `start_in_job` programı **askıda** başlatır, job'a koyar, sonra devam ettirir; program sınırların dışında tek satır çalışmaz.
- Çıktıyı okuyan ve girdiyi yazan iki ayrı thread vardır; program girdi okumasa da sunucu takılmaz.
- `_wait_for_exit` bitişi bekler; süre dolarsa veya çıktı 64.000 baytı aşarsa durdurma sebebini döner ve job sonlandırılır.
- `finally` içinde job kapatılır; `KILL_ON_JOB_CLOSE` sayesinde hata olsa bile program arkada kalmaz.

**2. `complexity.classify`** — karmaşıklık sınıfını seçme.
- En az 3 geçerli (n, süre) noktası gerekir.
- Her aday f(n) için `log(süre) − log f(n)` hesaplanır; bu, `süre / f(n)` oranının logaritmasıdır.
- Doğru adayda oran her boyutta yaklaşık aynıdır, yani standart sapma küçüktür.
- En küçük sapmanın 1,1 katına kadar olan adaylardan **en basiti** seçilir.
- Örnek: n iki katına çıkınca süre 4 katına çıkıyorsa süre/n² sabit kalır → O(n²).

**3. `grading.grade_submission`** — kâğıdı puanlama.
- Önce okuma oturumunda kod cevapları toplanır.
- Uzun iş (derleme, test, ölçüm) veri tabanı kilidi **dışında** yapılır; diğer öğrencilerin kaydı beklemez.
- Sonra kilit alınır, sonuçlar yazılır. Elle puanlanan cevaba (`is_manual`) dokunulmaz.
- Değerlendirilemeyen kodun puanı 0 değil boş kalır ve sonraki açılışta yeniden denenir.

**Sorular**
1. *Sonsuz döngüyü nasıl durduruyorsunuz?* Programın süre sınırı var (varsayılan 2 saniye). Dolunca Job Object sonlandırılır,
   sonuç "Süre sınırı aşıldı" olur.
2. *Karmaşıklığı nasıl buluyorsunuz? O(n) ile O(n log n)'i, O(1) ile O(log n)'i ayırabiliyor musunuz?* Kodu okumuyoruz; büyüyen
   girdilerle süresini ölçüp hangi fonksiyona benzediğine bakıyoruz. O(n), O(n²), O(2ⁿ) gibi farklar net ayrılır. O(n) ile
   O(n log n) **güvenilir ayrılmaz**, bu yüzden O(n) beklenirken O(n log n) çıkarsa puan kırmıyoruz. O(log n) da ölçülemeyecek
   kadar hızlıdır, genellikle O(1) görünür.
3. *Puanda karmaşıklık neden doğrulukla çarpılıyor?* `puan = P × p × (0,7 + 0,3 × u)`. Yoksa hiçbir testi geçmeyen ama hızlı biten
   boş bir program karmaşıklıktan puan alırdı. Örnek: 20 puanlık soruda 5/5 test ve u = 0,5 → 20 × 0,85 = 17.
4. *Belleği nasıl ölçüyorsunuz?* Windows, job içindeki sürecin tepe belleğini tutar; onu okuyup küçük bir programın belleğini
   (taban) çıkarıyoruz. Program dizinin tamamına yazmazsa ya da boyut küçükse ölçüm yetersiz kalabilir; o zaman "elle kontrol edin" uyarısı çıkar.
5. *Gizli testler neden öğrenciye gitmiyor?* Öğrenci girdileri görürse cevapları `if` ile yazıp geçebilir.
6. *40 öğrenci aynı anda derlerse?* Testler en fazla 4 iş parçacığında sıraya girer, ölçümler birbirini bozmasın diye tek tek
   yapılır. 40 eşzamanlı istekte ortalama test yanıtı 1,4 saniyeydi; cevap kaydı bu sıradan etkilenmez.
7. *Öğrenci `system("del ...")` yazarsa?* Derlenmeden reddedilir: başlıklar için izin listesi, `system` gibi işlevler için yasak
   listesi var; makro hileleri de denetlenir. Geçse bile Job Object ikinci süreç açtırmaz. Tam bir sanal makine değildir;
   sınıf ortamı için yeterli, kötü niyetli uzman için mutlak güvence değil.
8. *Neden `-O0` ile derliyorsunuz?* Optimizasyon açıkken gcc toplama döngüsünü formüle çevirip O(n) kodu O(1) gösterebilir.
   Öğrencinin yazdığı algoritmayı ölçmek istiyoruz.
