# LabSınav

Programlama laboratuvarları için sınav ve kod değerlendirme sistemi.
İnternet gerekmez; eğitmen bilgisayarı yerel ağda (LAN/WiFi) sunucu olur, öğrenciler ona bağlanır.

- **Eğitmen uygulaması**: sunucuyu başlatır, soruları ve sınavları yönetir, sınavı canlı izler, sonuçları gösterir.
- **Öğrenci uygulaması**: sunucuyu ağda kendisi bulur, giriş yapar, sınavı çözer. Cevaplar her değişiklikte kaydedilir.

### Mimari

- Eğitmen uygulaması aynı zamanda sunucudur: yerel ağda bir WebSocket sunucusu açar (JSON mesajlar) ve verileri SQLite veri tabanında (SQLAlchemy) tutar.
- Öğrenci uygulaması sunucuyu UDP broadcast ile ağda bulur (bulamazsa IP elle girilir) ve tek bir WebSocket bağlantısıyla haberleşir.
- Sınav süresini sunucu belirler; süre dolunca gönderilmemiş sınavlar kaydedilmiş cevaplarla otomatik gönderilir.
- Cevap anahtarı hiçbir zaman öğrenci uygulamasına gönderilmez; puanlama sunucuda yapılır.

Sorun mu var? [docs/SORUN_GIDERME.md](docs/SORUN_GIDERME.md)

---

## Hazır .exe'yi indirme (Windows, Python gerekmez)

Her `main` güncellemesinde GitHub Actions iki Windows uygulamasını kendisi derler.

1. GitHub'da projenin sayfasında **Actions** sekmesine girin.
2. Soldan **Build Windows**'u seçin, listedeki **en üstteki yeşil tikli (✓)** çalıştırmaya tıklayın.
3. Sayfanın altındaki **Artifacts** bölümünden indirin (GitHub hesabıyla giriş yapmış olmak gerekir):
   - **LabSinav-Egitmen** → eğitmen bilgisayarına
   - **LabSinav-Ogrenci** → her öğrenci bilgisayarına
4. Zip'i bir klasöre çıkarın (ör. `C:\LabSinav-Ogrenci`) ve içindeki `.exe`'yi çalıştırın.
   Klasördeki diğer dosyalar (`_internal`) .exe ile birlikte kalmalıdır; sadece .exe'yi kopyalamayın.
   Masaüstüne kısayol için .exe'ye sağ tık → **Kısayol oluştur**.

**Kod soruları için gcc (sadece eğitmen bilgisayarı).** gcc, boyutu büyük olduğu için .exe paketine konmamıştır:

1. [winlibs.com](https://winlibs.com) adresinden **Win64, UCRT** sürümünün zip'ini indirin.
2. Eğitmen klasörünün yolunda Türkçe karakter veya boşluk olmasın (ör. `C:\LabSinav-Egitmen`).
3. Zip'teki `mingw64` klasörünün **içindekileri** `C:\LabSinav-Egitmen\tools\mingw\` altına çıkarın.
   Sonuçta `C:\LabSinav-Egitmen\tools\mingw\bin\gcc.exe` dosyası olmalı.
4. Uygulamayı yeniden açın. Altta kırmızı "C derleyicisi bulunamadı" yazısı görünmüyorsa gcc bulunmuştur.

gcc bilgisayarda zaten kuruluysa (`PATH`'te) bu adımlar gerekmez. Öğrenci bilgisayarında gcc hiç gerekmez.

> İlk açılışta **"Windows bilgisayarınızı korudu"** uyarısı çıkarsa **Ek bilgi → Yine de çalıştır**.
> Antivirüs uyarısı ve diğer sorunlar için: [docs/SORUN_GIDERME.md](docs/SORUN_GIDERME.md).
> Elle derleme başlatmak için: Actions → Build Windows → **Run workflow**.
> Artifacts 90 gün saklanır.

.exe sürümünde veri tabanı ve loglar program klasöründe değil, kullanıcının uygulama veri klasöründedir
(`%LOCALAPPDATA%\LabSinav\`). Eğitmen uygulamasının **Ayarlar** menüsünde:

- **Veri klasörünü aç**: bu klasörü dosya gezgininde açar.
- **Veri tabanını yedekle…**: tarihli bir kopya kaydeder (ör. `labsinav_yedek_2026-11-10_14-30.db`).
  Sınav sırasında da güvenle kullanılabilir.
- **Yedekten geri yükle…**: seçilen yedeği yükler. Sadece devam eden sınav ve bağlı öğrenci yokken çalışır.
  Dosyanın geçerli bir LabSınav veri tabanı olduğu kontrol edilir, önce mevcut veri tabanının otomatik
  yedeği veri klasörüne alınır (`labsinav_geri_yukleme_oncesi_<tarih>.db`); bitince uygulama kapanır, yeniden açılır.
- **Örnek veri yükle (deneme)**: `python -m scripts.seed`'in yaptığını yapar (Python olmadan demo için).
  **Mevcut tüm veriyi siler**, önce onay ister; bitince uygulama kapanır, `egitmen / egitmen123` ile yeniden girilir.

---

## Kurulum

Desteklenen sürüm: **Python 3.11–3.14** (önerilen: **3.14**).
**Python 3.15 ile çalışmaz**: sunucu, Python'un kendi kütüphanesindeki bir hata yüzünden açılmaz
(`'lazy_import' object is not callable`, ayrıntı: [SORUN_GIDERME](docs/SORUN_GIDERME.md)).
3.15 veya üstünde uygulamalar açılışta uyarı gösterir.

Tüm komutlar proje kök klasöründe (`README.md`'nin olduğu yerde) çalıştırılır.

### Windows

1. Python 3.14'ü kurun. PowerShell'de (Python kurulum yöneticisi `py` varsa):

   ```powershell
   py install 3.14
   ```

   `py` komutu yoksa <https://www.python.org/downloads/> adresinden **3.14** sürümünü indirip kurun;
   kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu işaretleyin.
2. Proje klasöründe PowerShell açın (klasörde boş yere Shift + sağ tık → "PowerShell penceresini burada açın"):

   ```powershell
   py -3.14 -m venv .venv
   .venv\Scripts\Activate.ps1
   python --version          # "Python 3.14.x" yazmalı
   pip install -r requirements.txt
   ```

   **Bilgisayarda birden fazla Python kuruluysa** (ör. 3.12 ve 3.15) düz `python` veya `py -3`
   istemediğiniz sürümü açabilir. Bu yüzden sanal ortamı `py -3.14` ile oluşturun ve etkinleştirdikten sonra
   `python --version` ile kontrol edin. Kurulu sürümleri görmek için: `py list` (eski sürümlerde `py -0`).
   Yanlış sürümle oluşturduysanız `.venv` klasörünü silip yukarıdaki komutları tekrarlayın.

   `Activate.ps1` "betik çalıştırma devre dışı" hatası verirse bir kez şunu çalıştırın, sonra tekrar deneyin:

   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```

   (Komut İstemi `cmd` kullanıyorsanız etkinleştirme komutu: `.venv\Scripts\activate.bat`)

### Linux (Ubuntu / Debian / Arch)

```bash
python3 -m venv .venv          # python3 --version 3.11–3.14 olmalı; değilse ör. python3.14 -m venv .venv
source .venv/bin/activate
python --version
pip install -r requirements.txt
```

Qt pencereleri açılmazsa (`xcb` eklentisi hatası) şu sistem paketini kurun:

```bash
sudo apt install libxcb-cursor0     # Ubuntu / Debian
sudo pacman -S xcb-util-cursor      # Arch
```

> Her yeni terminalde önce sanal ortamı etkinleştirin (`.venv\Scripts\Activate.ps1` veya
> `source .venv/bin/activate`). Satırın başında `(.venv)` görünüyorsa etkindir.

### İlk açılış: eğitmen hesabı

Eğitmen uygulaması ilk kez açıldığında veri tabanında hiç eğitmen yoksa **"İlk kurulum"** penceresi gelir:
ad soyad, kullanıcı adı ve şifreyi (iki kez) girip **Hesabı oluştur**'a basın. Ardından normal giriş
ekranı açılır ve bu bilgilerle giriş yapılır. Şifre daha sonra **Ayarlar → Şifre değiştir** menüsünden değiştirilebilir.

**Eğitmen şifresi unutulursa:** Python kurulu bilgisayarda proje klasöründen çalıştırılır (ağdan çalışmaz):
`python -m scripts.reset_instructor` (.exe sürümünün veri tabanı için `--exe` ekleyin). Kullanıcı adını ve
yeni şifreyi iki kez sorar.

Denemek için hazır örnek veri isterseniz ilk kurulum yerine şunu çalıştırabilirsiniz:

```bash
python -m scripts.seed           # DİKKAT: veri tabanındaki TÜM veriyi siler, örnek veriyi yükler
```

---

## Çalıştırma

```bash
python -m instructor_app.main          # eğitmen uygulaması (sunucuyu da başlatır)
python -m student_app.main             # öğrenci uygulaması
python -m student_app.main --demo      # öğrenci uygulaması, sunucusuz deneme (arayüzü görmek için)
python -m student_app.main --no-kiosk  # tam ekran / sınav kilidi olmadan (geliştirirken)
pytest                                 # tüm testler
```

### Örnek veri (seed)

```bash
python -m scripts.seed                  # 30 öğrenci (15 + 15)
python -m scripts.seed --students 80    # 80 öğrenci (40 + 40), yük testi için
```

| Rol | Kullanıcı adı | Şifre |
|---|---|---|
| Eğitmen | `egitmen` | `egitmen123` |
| Öğrenci | `260101001`, `260101002`, … | öğrenci numarasının kendisi |

Öğrencilerin ilk yarısı **"1. Öğretim A"**, ikinci yarısı **"1. Öğretim B"** sınıfındadır
(varsayılan: `260101001`–`260101015` A, `260101016`–`260101030` B).
İki örnek sınav A sınıfına aittir: "C Programlama — Ara Sınav Denemesi" (10 soru, 100 puan) ve
"Final Demo — Kod Sınavı" (3 kod + 4 test sorusu, 100 puan).

---

## Laboratuvarda kullanım

Eğitmen bilgisayarı ve öğrenci bilgisayarları **aynı yerel ağda** (aynı switch veya aynı WiFi) olmalıdır.

1. **Önce eğitmen**: eğitmen uygulamasını açın ve giriş yapın.
   Sunucu ancak giriş yapıldıktan sonra başlar; öğrenciler o zamana kadar bağlanamaz.
2. Pencerenin altındaki durum çubuğunda sunucu adresi yazar, ör. `Sunucu: 192.168.1.20:8765`.
   Bu IP adresini not edin (otomatik bulma çalışmazsa öğrencilere söyleyeceksiniz).
3. **Sonra öğrenciler**: öğrenci uygulamasını açarlar. Uygulama sunucuyu ağda kendisi bulur
   (birkaç saniye sürebilir). Bulamazsa giriş ekranındaki alana eğitmenin IP adresi elle yazılır.
4. Öğrenciler öğrenci numarası ve şifreleriyle giriş yapar; sınav başlayana kadar bekleme ekranında kalırlar.
5. Eğitmen **Sınavlar** sekmesinde sınavı seçip **Başlat**'a basar. Sınav, sınıftaki bağlı tüm öğrencilere
   aynı anda açılır ve **Canlı Panel** sekmesine geçilir.
6. Canlı Panel'de her öğrencinin durumu (bağlı, sınavda, gönderdi), cevapladığı soru sayısı ve
   pencereden çıkma sayısı izlenir. Gerekirse **+5 dk / +10 dk** ile süre eklenir veya **Sınavı Bitir** ile erken bitirilir.
7. Süre dolunca göndermemiş öğrencilerin kayıtlı cevapları **otomatik gönderilir** ve puanlanır.
8. **Sonuçlar** sekmesinde puanlar, istatistikler ve soru analizi görülür; klasik sorularda elle puan verilebilir,
   sonuçlar Excel'e aktarılabilir. **Loglar** sekmesinde giriş, gönderim, pencereden çıkma gibi olaylar listelenir.

**Final'de eklenenler (kısa özet):**
- **Kayıt kodu ve öğrencinin kendi kaydı:** Öğrenciler sekmesinde sınıfa kayıt kodu verilir; öğrenci giriş
  ekranındaki **Kayıt ol** ile bu kodla kendi hesabını açar. Sınıfta sınav devam ederken kayıt kapalıdır.
- **Öğrenci şifre değiştirme ve çıkış:** Bekleme ekranında **Şifre değiştir** (mevcut, yeni, tekrar) ve
  **Çıkış yap** vardır. Sınav sırasında ikisi de yapılamaz; çıkış teslimden sonraki ekranda da görünür.
- **Hesap pasifleştirme:** Öğrenciler sekmesinde **Pasifleştir / Etkinleştir**. Pasif öğrenci giriş yapamaz,
  geçmiş notları raporlarda kalır. Devam eden sınavı olan öğrenci pasifleştirilemez.
- **Bitmiş sınavı yeniden açma:** Sınavlar sekmesinde **Yeniden aç (ek süre)**; bitişten en fazla 60 dk sonra,
  sadece kâğıdı olan (sınava girmiş, kendisi göndermemiş) öğrenciler için.
- **Yedekten geri yükleme:** Ayarlar → **Yedekten geri yükle…**; devam eden sınav ve bağlı öğrenci yokken,
  önce mevcut veri tabanının otomatik yedeği alınır, sonra uygulama kapanır.
- **Eğitmen şifre kurtarma:** `python -m scripts.reset_instructor` eğitmen uygulaması **KAPALIYKEN**,
  Python kurulu eğitmen bilgisayarında proje klasöründen çalıştırılır.

**Öğrencinin kendi kaydı:** Öğrenciler sekmesinde sınıf seçilip **Kayıt kodu oluştur** denir (8 karakter,
karışan harf/rakam yok). Öğrenci giriş ekranındaki **Kayıt ol** ile ad, soyad, numara, bu kod ve şifresini
girer; kayıt olunca doğrudan giriş yapmış olur. **Kodu yenile** eski kodu geçersiz yapar, **Kaydı kapat**
kodu siler. Aynı bilgisayardan art arda 5 yanlış kod girilirse 60 saniye beklenir.

**Bitmiş sınavı yeniden açma:** Sınavlar sekmesinde bitmiş sınav seçilip **Yeniden aç (ek süre)** ile 1–60 dk
verilir (bitişten en fazla 60 dk sonra, başka devam eden sınav yokken). Süre dolduğu veya eğitmen bitirdiği için
otomatik gönderilen kâğıtlar cevaplarıyla açılır; kendisi gönderen öğrencilerin kâğıtları gönderilmiş kalır,
sınava hiç girmemiş öğrenci alınmaz. Süre bitince kâğıtlar tekrar gönderilir ve puanlanır (elle verilen puanlar korunur).

Öğrenci uygulaması son bağlandığı sunucuyu hatırlar: otomatik bulma başarısız olursa önce o adresi dener
ve IP kutusuna hazır yazar.

Bağlantısı kopan öğrenci tekrar giriş yapınca sınava kaldığı yerden, kayıtlı cevaplarıyla devam eder.
Eğitmen uygulaması sınav sırasında kapanırsa süre işlemeye devam eder; uygulama yeniden açılıp giriş
yapılınca sınav kaldığı yerden sürer.

### Ağ ve güvenlik duvarı

| Port | Protokol | Ne için |
|---|---|---|
| 8765 | TCP (WebSocket) | Öğrenci ↔ sunucu iletişimi |
| 50555 | UDP | Sunucunun ağda otomatik bulunması |

Bu iki port **eğitmen bilgisayarında** gelen bağlantılara açık olmalıdır.

**Windows**: eğitmen uygulaması giriş yapıldıktan sonra bu kuralların olup olmadığını kontrol eder;
yoksa uyarır ve **"Kuralları ekle (yönetici)"** ile Windows yönetici izni isteyerek kendisi ekler.
Windows ayrıca kendi izin penceresini gösterirse **"Özel ağlar"** için izin verin.
Elle eklemek isterseniz **yönetici olarak açılmış** PowerShell'de:

```powershell
netsh advfirewall firewall add rule name="LabSinav WebSocket" dir=in action=allow protocol=TCP localport=8765
netsh advfirewall firewall add rule name="LabSinav Kesif"     dir=in action=allow protocol=UDP localport=50555
```

Ağ bağlantısının profili "Genel" ise **Ayarlar → Ağ ve İnternet → (bağlantı) → Ağ profili: Özel** yapın.

**Linux**:

```bash
sudo ufw allow 8765/tcp && sudo ufw allow 50555/udp                       # ufw (Ubuntu)
sudo firewall-cmd --add-port=8765/tcp --add-port=50555/udp --permanent    # firewalld (Fedora vb.)
sudo firewall-cmd --reload
```

**Otomatik bulma çalışmıyorsa** IP'yi elle girmek her zaman çalışır. Sık sebepler: misafir/okul
WiFi'larında cihazların birbirini görmesinin engellenmesi ("istemci izolasyonu"), farklı alt ağlar
(ör. eğitmen kabloda 10.0.x.x, öğrenciler WiFi'da 192.168.x.x) veya UDP 50555'in kapalı olması.
IP elle girildiğinde de bağlanamıyorsa TCP 8765 kapalıdır ya da cihazlar aynı ağda değildir.

### Log dosyaları

(.exe sürümünde `logs/` klasörü `%LOCALAPPDATA%\LabSinav\logs\` altındadır.)

- `logs/events.log`: sınav olayları (JSON Lines). Aynı olaylar Loglar sekmesinde de görülür.
- `logs/instructor.log`, `logs/student.log`: uygulama hataları. Beklenmeyen bir hata olursa kullanıcıya
  Türkçe bir mesaj gösterilir, ayrıntısı bu dosyalara yazılır; sorun bildirirken bu dosyayı ekleyin.

---

## .exe'yi elle derleme (geliştiriciler için)

Normalde gerek yok, GitHub Actions derler. Windows'ta kendiniz derlemek isterseniz:

```powershell
pip install -r requirements-build.txt
pyinstaller --noconfirm build_tools/LabSinav-Egitmen.spec
pyinstaller --noconfirm build_tools/LabSinav-Ogrenci.spec
dist\LabSinav-Ogrenci\LabSinav-Ogrenci.exe --smoke-test   # açılıp hemen çıkıyorsa paket sağlam
dist\LabSinav-Egitmen\LabSinav-Egitmen.exe --smoke-test   # gcc varsa küçük bir C programını da derleyip çalıştırır
```

Bulunan gcc'nin yolu `%LOCALAPPDATA%\LabSinav\logs\instructor.log` dosyasına yazılır.

Çıktı `dist/LabSinav-Egitmen/` ve `dist/LabSinav-Ogrenci/` klasörleridir. İkonu değiştirmek için
`build_tools/make_icons.py` düzenlenip `python build_tools/make_icons.py` çalıştırılır.

---

## Kod soruları (C programlama — FİNAL)

Kod sorusunda öğrenci C programı yazar; **sunucu (eğitmen bilgisayarı)** derler, test girdileriyle çalıştırır ve
zaman/bellek karmaşıklığını ölçer. Öğrenci bilgisayarında derleyici gerekmez.

**gcc gereksinimi (sadece eğitmen bilgisayarında).** Sunucu `gcc`'yi şu sırayla arar:
1. `LABSINAV_GCC` ortam değişkeni (tam yol): `$env:LABSINAV_GCC = "C:\mingw64\bin\gcc.exe"`
2. Proje (veya .exe) klasöründeki `tools/mingw/bin/gcc.exe` (taşınabilir MinGW; git'e girmez, zip'e konmaz)
3. `PATH`'teki `gcc`

Kurulumu denemek için: `gcc --version`. Bulunamazsa öğrenci "Sunucuda C derleyicisi bulunamadı" görür
(bkz. `docs/SORUN_GIDERME.md`). Kod cevapları yine kaydedilir; gcc kurulduktan sonra uygulama açılışta
puanlanmamış kâğıtları tekrar dener.

**Değerlendirme.** `gcc -std=c11 -O0 -Wall -static`. Puan: `soru_puanı × (weight_tests × p + weight_complexity × u × p)`
(`p` = geçen/toplam test, `u` = karmaşıklık uygunluğu). Öğrenci uygulamasında **Derle ve Test Et** (görünür testler,
gizli testlerde sadece geçti/kaldı) ve **Karmaşıklığı Ölç** düğmeleri vardır.

**Soru yazarken deneme.** Kod sorusu penceresindeki **Referans çözümle dene…** düğmesi, eğitmenin kendi çözümünü
sorunun testleri ve boyutlarıyla çalıştırır; ölçülen karmaşıklık beklenenden farklıysa ne yapılacağını söyler.

**Komut satırından ölçüm** (aynı iş, uygulamayı açmadan):

```bash
python -m scripts.analyze_code scripts/demo_code/s2_kadane_akis.c --generator array_n --sizes 125,250,500,1000,2000,4000,8000,16000 --expected-time "O(n)"
```

`--generator`: `int_n`, `array_n`, `sorted_array_n`, `string_n`. Örnek çözümler ve beklenen karmaşıklıkları:
`scripts/demo_code/README.md`.

**Sınırlar.**
- Test başına süre ve bellek sınırı soruda ayarlanır (varsayılan 2000 ms, 64 MB). Program çıktısı en fazla 64 000 bayt okunur.
- Öğrenci başına `run_code` arası en az 3 sn, `measure_code` arası en az 20 sn; aynı anda tek istek.
- Karmaşıklık ölçümü **tahmindir**: süre duvar saatiyle ölçülür; n ile n log n ayrılamaz (O(n) beklenirken
  O(n log n) çıkarsa puan kırılmaz), O(log n) ile O(1) da ayrılamaz (beklenenden iyi sayılır).
  Ölçülemeyen durumlarda rapor "elle kontrol edin" der.
- Windows hedef platformdur (Job Object ile bellek sınırı ve süreç kısıtı); Linux desteği "en iyi çaba"dır.

**Güvenlik notu.** Öğrenci kodu eğitmen bilgisayarında çalışır. Alınan önlemler: ASCII yollu geçici klasör,
yalnızca izin verilen başlık dosyaları (`stdio.h`, `stdlib.h`, `math.h`…), yasak çağrı listesi (`system`, `fopen`,
`socket`, `asm` …) derlemeden önce reddedilir; Windows'ta Job Object ile bellek sınırı, tek süreç sınırı ve
süre aşımında sonlandırma. Bu önlemler **atlatılabilir** (tam bir sandbox değildir); sınavı gözetim altındaki
laboratuvarda, eğitmen bilgisayarında önemli veri yokken ve ağda yalnızca sınav öğrencileri varken yapın.

---

## Yük testi (sahte öğrencilerle)

`scripts/fake_students.py`, gerçek öğrenci uygulamasıyla aynı protokolü kullanan N sahte öğrenciyi
aynı anda bağlar. Öğrenciler rastgele aralıklarla rastgele cevap kaydeder; bir kısmı erken gönderir,
bir kısmı bağlantıyı koparıp tekrar bağlanır (kayıtlı cevapların geri geldiği kontrol edilir),
bir kısmı "pencereden çıktı" (`focus_lost`) gönderir, kalanlar sürenin dolmasını bekler.

```bash
python -m scripts.seed --students 80     # A sınıfında 40 öğrenci (260101001…260101040)
python -m instructor_app.main            # egitmen / egitmen123 ile giriş yapın
python -m scripts.fake_students -n 40    # başka bir terminalde (sunucuyu ağda kendisi bulur)
```

Sahte öğrenciler bağlanınca eğitmen uygulamasında örnek sınavı **Başlat**'a basın (süreyi kısaltmak için
önce sınavı düzenleyip süreyi 2-3 dakika yapabilirsiniz). Betik sınav bitince özet yazar:

```
Bağlanan                       : 40
Kendisi gönderen               : 8
Otomatik gönderilen            : 32
Yeniden bağlanan / doğrulanan  : 8 / 8
save_answer ort. / p95 / en yavaş : 4.6 / 9.1 / 52.1 ms
Hata alan öğrenci              : 0
```

- **Hata alan öğrenci 0** olmalı. Süre dolarken yola çıkmış kayıtların aldığı `TIME_UP` "beklenen" olarak ayrı yazılır, hata sayılmaz.
- `save_answer` süreleri birkaç on milisaniyeyi geçmemeli; yüzlerce ms'lik süreler sunucu bilgisayarının zorlandığını gösterir.
- `-n` değeri sınavın sınıfındaki öğrenci sayısını geçmemeli; başka sınıftaki öğrenciler sınav başlamadığı için bekler.

### 40 öğrenciyle kod sorulu yük testi

Gerçek laboratuvardan önce, **Final Demo — Kod Sınavı** ile 40 öğrenci simüle edilir. Eğitmen bilgisayarında
`gcc` kurulu olmalıdır (yukarıdaki "Kod soruları" bölümü).

1. Veriyi hazırlayın (**mevcut veri tabanını siler**): `python -m scripts.seed --students 80`
   (A sınıfı: `260101001`–`260101040`; kod sınavı A sınıfına aittir).
2. Eğitmen uygulamasını açın: `python -m instructor_app.main` (`egitmen / egitmen123`).
   Kısa deneme için **Final Demo — Kod Sınavı**'nın süresini düzenleyip 5–10 dakika yapın.
3. Başka bir terminalde: `python -m scripts.fake_students -n 40` (sunucuyu kendisi bulur; başka bilgisayardan
   çalıştırıyorsanız `--host <eğitmen IP'si>` ekleyin). 40 öğrencinin bağlandığını Canlı Panel'de görün.
4. Eğitmen uygulamasından sınavı **Başlat**'a basın. Sahte öğrenciler demo çözümlerinden rastgele seçip
   (doğru O(n), O(n²), derleme hatası) `save_answer` ile kaydeder, ortalama dakikada `--run-rate` (4) kez
   `run_code`, yarısı (`--measure 0.5`) 1–2 kez `measure_code` gönderir.
5. Sınav bitince özeti okuyun. Beklenen: **Hata alan öğrenci 0**, **Gizli test bilgisi sızıntısı 0**
   (0'dan büyükse HATA), `run_result` p95 birkaç saniye, `save_answer` p95 onlarca ms'yi geçmiyor.
   `RUN_BUSY` beklenen bir cevaptır (bekleme süresi kuralı), hata sayılmaz.
   Ölçüm kuyruğunda en uzun bekleme 3 dakikayı aşarsa özet `shared/config.py` ayarı önerir
   (`MEASURE_COOLDOWN_SEC`, `STUDENT_MEASURE_BUDGET_SEC`).
6. Sonuçlar ekranında 40 kâğıdın puanlanmasının ne kadar sürdüğüne bakın (ve sınav sürerken uygulamayı kapatmayı
   deneyin: birkaç saniyede kapanmalı).

Kod sorusuna özel özet satırları: `run_code gönderilen`, `run_result ort. / p95 / en yavaş`, `RUN_BUSY`,
`measure_result ort. / p95 / en yavaş`, `MEASURE kuyruğunda en uzun bekleme`, `Yük altında doğru sınıflanan`
(demo çözümlerinin ölçülen karmaşıklığı `scripts/demo_code/README.md`'deki beklenenle aynı mı).
Not: S3'ün döngülü çözümü seed'deki boyutlarla (n ≤ 40) yüksüz bile O(1) ölçülür; bu yüzden zamanı sınıflamaya katılmaz.

Seçenekler (`python -m scripts.fake_students --help`):

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `-n` | 30 | öğrenci sayısı |
| `--host`, `--port` | keşif, 8765 | sunucu adresi (verilmezse UDP keşfiyle bulunur) |
| `--first` | 260101001 | ilk öğrenci numarası |
| `--min-delay`, `--max-delay` | 1, 5 | iki kayıt arası bekleme (sn); yoğun test için ör. `0.05` ve `0.3` |
| `--early`, `--reconnect`, `--focus` | 0.2, 0.2, 0.3 | erken gönderen, bağlantı koparan, pencereden çıkan oranı |
| `--seed` | — | aynı sayı verilirse aynı rastgele davranış (tekrarlanabilir test) |
| `--run-rate` | 4 | kod sorusunda öğrenci başına dakikada ortalama `run_code` (bekleme süresi 3 sn'nin altına inmez) |
| `--measure` | 0.5 | sınav boyunca 1–2 kez `measure_code` gönderen öğrencilerin oranı |

Başka bilgisayardan çalıştırmak için: `python -m scripts.fake_students -n 40 --host 192.168.1.20`

---

## Klasörler

```
shared/          ortak: mesaj protokolü, ayarlar, tema, hata yakalama
server/          veri tabanı, ağ ve iş mantığı (servisler)
instructor_app/  eğitmen arayüzü
student_app/     öğrenci arayüzü
evaluator/       C kodu derleme ve değerlendirme (final)
scripts/         seed ve yük testi betikleri
build_tools/     .exe paketleme: PyInstaller tarifleri (.spec), ikonlar
.github/         GitHub Actions: Windows .exe derlemesi
tests/           pytest testleri
data/, logs/     çalışma zamanında oluşur (git'e eklenmez)
```
