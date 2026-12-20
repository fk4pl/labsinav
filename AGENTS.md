# AGENTS.md — Codex (ChatGPT) için proje bağlamı

Bu dosyayı her görevin başında oku. Sonra **CLAUDE.md**'yi (projenin kuralları) ve
**docs/PROMPTLAR_FINAL.md**'deki "Ortak kararlar" (K1–K11) bölümünü oku. Bu iki dosya projenin tek doğru kaynağıdır.

## Proje nedir
LabSınav: Yazılım Geliştirme I dersi için masaüstü sınav ve C kodu değerlendirme sistemi (Python 3.14, PySide6,
WebSocket, SQLite). Eğitmen uygulaması yerel ağda sunucu olur; öğrenci uygulaması ona bağlanıp sınavı çözer.
Okul en iyi projeyi gerçek laboratuvarlarda kullanacak: kod sağlam, basit ve öğrencinin demoda anlatabileceği kadar
okunur olmalı. Arayüz metinleri ve hata mesajları Türkçe, kod tanımlayıcıları İngilizce.

## Şu anki durum (20 Aralık 23:59 teslim)
- **Vize bitti ve çalışıyor:** giriş, ağ, soru bankası (test/klasik), sınav dağıtma, otomatik puanlama, sonuçlar, loglar.
  338 pytest testi geçiyor. Bu kısımları bozma.
- **Final yapılıyor:** C kod sorusu, sunucuda derleme ve test, zaman/bellek karmaşıklığı ölçümü, kod raporu, sınıf raporu.
  Plan adım adım `docs/PROMPTLAR_FINAL.md`'de (F0 … F12). Kodun büyük kısmını **Claude Code** yazıyor; hangi adımın
  bittiğini `git log --oneline` ile görebilirsin (commit mesajları "F0: …", "F1: …" biçiminde).
- Ortam: Windows 11, proje kökünde `.venv` (Python 3.14), gcc 16 (WinLibs) PATH'te.

## Senin rolün
Sana verilen görev `docs/PROMPTLAR_FINAL.md` → "Codex (ChatGPT) işleri" bölümündeki şu işlerden biridir:
- **C1:** `scripts/demo_code/` altında demo C programları + README (sadece o klasör).
- **R1–R4:** Kod incelemesi. **Hiçbir dosyayı değiştirme**, sadece bulguları listele (dosya:satır, sorun, öneri).
- **D1–D3:** Rapor şekilleri, grafik betiği, pseudocode iskeleti (sadece `docs/` altı). Rapor metnini ekip yazar;
  sen açıklama metni uydurma, "[EKİP YAZACAK]" bırak.
- Kullanıcı açıkça isterse Claude'un limiti dolduğunda bir F adımının promptunu da uygulayabilirsin; o zaman o
  promptun kapsamı dışına çıkma.

## Kurallar
- **Okul projesi kapsamı (K0):** Hocanın isterlerinde karşılığı olmayan veya sınavı bozmayacak hiçbir şey ekleme/önerme.
  İncelemede bulguları "Düzeltilmeli" ve "Raporda sınırlama olarak yazılmalı" diye ayır; en basit yeterli çözümü öner.
- Görevin kapsamı dışındaki dosyalara dokunma. `shared/protocol.py`, `server/db/models.py`, `CLAUDE.md` ve
  `docs/PROMPTLAR_FINAL.md` dosyalarını **asla** değiştirme.
- Commit atma, dal birleştirme veya push yapma; değişiklikleri kullanıcı inceleyip kendisi alır.
- Cevabını Türkçe ver. Bitince: ne yaptın, hangi dosyalar değişti, kullanıcı nasıl test eder.
- Testler: `.venv\Scripts\python.exe -m pytest`. C programlarını test ederken girdiyi Python `subprocess` ile byte
  olarak ver (PowerShell ile stdin'e yazınca BOM eklenir ve `scanf` bozulur).
