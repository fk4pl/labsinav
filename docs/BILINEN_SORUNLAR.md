# Bilinen Sorunlar (Windows denemesi, 19 Aralık 2026)

Windows 11 (karanlık mod açık), Python 3.14.11, PySide6 6.12.1 ile eğitmen + öğrenci uygulaması
aynı bilgisayarda uçtan uca denendi. **Akış çalışıyor** (giriş, sınav başlatma, sunucu keşfi,
otomatik kayıt, gönderme, puanlama doğru: 4 doğru × 10 = 40/100). Aşağıdakiler sadece görünüm sorunları.
**Üçü de düzeltildi ve Windows karanlık modunda ekran görüntüsüyle doğrulandı.**

> **Güncelleme (19 Aralık, F5 sonrası):** 1 ve 2'nin asıl nedeni bulundu ve düzeltildi. `shared/theme.py` içindeki
> `url(...)` yolları tırnaksızdı; proje yolundaki "ü" (Masaüstü) yüzünden Qt stil dosyasının geri kalanını okumuyordu.
> Yollar tırnağa alındı. Karanlık modda siyah kalan köşeler ve 3. madde F8'de düzeltildi.

## 1. Windows karanlık modunda eğitmen ekranı okunmuyor — DÜZELTİLDİ
- **Belirti:** Sekme adları (Soru Bankası, Sınavlar, Canlı Panel, Sonuçlar, Öğrenciler, Loglar) ve
  tablo satırlarının çoğu koyu zemin üstüne koyu yazı; neredeyse okunmuyor. Seçili satırlar normal.
- **Neden (tahmin):** Uygulama sadece `app.setStyleSheet(STYLESHEET)` yapıyor
  (`instructor_app/main.py:180`), palet/stil sabitlenmemiş. Windows karanlık moddayken Qt'nin
  `windows11` stili koyu palet kullanıyor, bizim açık renkli stylesheet ile karışıyor.
- **Muhtemel düzeltme:** Her iki uygulamada `QApplication` oluşturulunca açık temayı zorla, ör.
  `app.setStyle("Fusion")` ve/veya `app.styleHints().setColorScheme(Qt.ColorScheme.Light)`.
  Laboratuvar bilgisayarlarından biri karanlık moddaysa aynı sorun orada da çıkar.

## 2. Öğrenci ekranında soru numaraları renklenmiyor — DÜZELTİLDİ (kök neden 1. madde)
- **Belirti:** Sol paneldeki 1–10 soru düğmeleri cevaplanınca yeşil, işaretlenince turuncu olmuyor,
  şu anki soru çerçevelenmiyor. Lejant (cevaplandı / sonra bakacağım / boş) görünüyor ama düğmeler hep düz.
- Durum takibi doğru çalışıyor: "Sınavı Bitir" penceresi cevaplanmamış soruları doğru listeliyor.
  Sorun sadece çizimde.
- **İlgili kod:** `student_app/ui/exam_widgets.py` (soru numaraları ızgarası, `question_status`),
  `student_app/ui/exam_view.py:333`. Büyük ihtimalle 1. maddeyle aynı kök neden (Windows stili
  stylesheet'teki arka plan rengini yok sayıyor). Önce 1. madde düzeltilip tekrar bakılmalı.
- Lejant metinleri dar panelde kesiliyor ("cevaplandı, sonra bakaca…").

## 3. Onay pencerelerinde düğmeler İngilizce ("Yes / No") — DÜZELTİLDİ
- **Belirti:** Ör. "Sınavı başlat" penceresinde düğmeler `Yes` / `No`.
  (Öğrenci "Sınavı bitir" penceresi doğru: "Gönder / Vazgeç".)
- **İlgili kod:** `QMessageBox.question(...)` kullanılan yerler: `instructor_app/ui/exam_builder.py`,
  `live_panel.py`, `question_bank.py`, `results.py`, `students.py`, `category_dialog.py`,
  `student_app/main.py`.
- **Muhtemel düzeltme:** Ortak bir `ask_yes_no()` yardımcı fonksiyonu ile düğme metinlerini
  "Evet / Hayır" yap ya da Qt'nin Türkçe çevirisini (`QTranslator`, `qtbase_tr`) yükle.

> **Düzeltildi (F8):** `shared/theme.py` içine `ask_yes_no(parent, title, text, yes_text="Evet", no_text="Hayır")`
> yazıldı (varsayılan düğme Hayır, Esc = Hayır). Listedeki tüm `QMessageBox.question` çağrıları (8 yer) bununla değişti.

> **1. ve 2. madde:** `apply_light_theme(app)` iki `main()` içinde çağrılıyor. Soru numaraları ve lejant,
> stil dosyası düzelince doğru çizilmeye başladı; ayrıca kod gerekmedi.

## Not (sorun değil)
- Eğitmen uygulaması ilk girişte "Güvenlik duvarı kuralı bulunamadı" uyarısı veriyor. Aynı bilgisayarda
  deneme için "Şimdi değil" yeterli. **Labda eğitmen bilgisayarında "Kuralları ekle (yönetici)" seçilmeli**,
  yoksa öğrenciler sunucuyu bulamaz.
- Windows'ta C programına PowerShell/.NET ile stdin verilirse başa BOM eklenip `scanf` bozulabiliyor.
  Evaluator'da programı Python `subprocess` ile çalıştırıp girdiyi byte olarak vermek gerekiyor.

## Final teslim notları (20 Aralık 2026)

### 4. Linux'ta C kodu bellek ölçümü hatalı — BİLİNEN, düzeltilmedi
- **Belirti:** Linux'ta eğitmen uygulaması C kodlarını değerlendirirken programlar "Bellek sınırı aşıldı"
  (`memory_limit`) sayılıyor. Tam `pytest`'te 26 C testi bu yüzden başarısız.
- **Neden:** Linux dalında tepe bellek `os.wait4` ile gelen `ru_maxrss` değerinden okunuyor
  (`evaluator/runner.py`, `_run_posix`). Çocuk süreç büyük Python işleminden `fork` ile doğduğu için
  `exec` öncesi bellek de bu değere giriyor ve sınırın %95'ine ulaşıyor.
- **Etkisi:** Eğitmen uygulaması Windows için yazıldı (Windows'ta Job Object ile doğru ölçülüyor).
  Linux dalı sadece "en iyi çaba"; laboratuvarda Windows kullanılmalı.

### 5. Öğrenci penceresi bir kez tam ekrana geçmedi — tekrarlanamadı
- Bir denemede sınav başladığında öğrenci penceresi tam ekrana (kiosk) geçmedi. Uygulama kapatılıp açılınca
  düzeldi; sonraki denemelerde tekrarlanamadı. Labda görülürse öğrenci uygulamayı yeniden açmalı.

### 6. İki ayrı bilgisayarla ağ denemesi — yapılmadı
- Eğitmen ve öğrenci uygulaması sadece aynı bilgisayarda denendi. İki ayrı bilgisayarla aynı ağda deneme
  yapılmadı (önce eğitmen bilgisayarında güvenlik duvarı kuralı eklenmeli).
