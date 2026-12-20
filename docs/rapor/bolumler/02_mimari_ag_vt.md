# II. Yöntem — A, B, C

## A. Sistem Mimarisi

LabSınav, istemci-sunucu modeline göre tasarlanmıştır. Şekil 1'de görüldüğü gibi sistem, sunucu görevini de üstlenen eğitmen uygulaması ile ona yerel ağ üzerinden bağlanan öğrenci uygulamalarından oluşur. Sunucu, arayüzün donmaması için kendi asyncio olay döngüsüyle ayrı bir thread'de çalıştırılmaktadır. Sunucu thread'inde oluşan olaylar `ServerBridge` sınıfındaki Qt sinyalleri üzerinden yayımlanır; Qt bu sinyallere bağlı fonksiyonları ana thread'de çalıştırdığı için arayüz güvenli biçimde güncellenir. Veri tabanı işlemleri `asyncio.to_thread` ile ayrıca arka plana aktarıldığından sunucunun mesaj alma döngüsü bu işlemlerin bitmesini beklemez. Öğrenci tarafında Qt'nin `QWebSocket` sınıfı kullanılmakta olup bu sınıf Qt olay döngüsüyle çalıştığından ayrı thread gerektirmemektedir.

Arayüz (`instructor_app`, `student_app`), servisler (`server/services`) ve veri tabanı (`server/db`) ayrı tutulur. Arayüz kodu veri tabanına doğrudan sorgu yazmaz. Şekil 1 genel mimariyi gösterir. Servis katmanından çağrılan kod değerlendirme işleri ayrı `evaluator` paketindedir ve ayrıntıları Bölüm II-G'de açıklanmıştır. Sunucu, derleme ve testleri ayrı bir iş havuzunda, karmaşıklık ölçümünü ise tek iş parçacığında yürütür.

Eğitmen ve öğrenci ayrı giriş ekranlarını kullanır. Kimlik doğrulamada kullanıcı adı, şifre ve kullanıcının rolü kontrol edilir. Eğitmen, soru bankasında kategoriye göre arama yapabilir, soru oluşturabilir, düzenleyebilir ve farklı sınavlarda tekrar kullanabilir. Sınavda çoktan seçmeli, klasik ve C kod soruları birlikte yer alabilir.

Kullanılan teknolojiler ve seçilme nedenleri şunlardır:

- **Python 3.11+:** Ekibin ortak bildiği, ağ ve veri tabanı kütüphaneleri zengin bir dildir.
- **PySide6 (≥ 6.10) [1]:** Aynı kodla çok platformlu masaüstü arayüzü ve thread'ler arası güvenli sinyal mekanizması sağlar.
- **websockets (≥ 13):** asyncio tabanlı olduğundan çok sayıda eş zamanlı bağlantı az kodla yönetilebilir.
- **SQLAlchemy (≥ 2.0) + SQLite:** Tablolar Python sınıflarıyla tanımlanır, SQL elle yazılmaz; SQLite ayrı kurulum gerektirmez.
- **pydantic (≥ 2.6):** Gelen her mesajın alanları ve tipleri otomatik olarak doğrulanır.
- **bcrypt (≥ 4.1):** Şifreler geri çevrilemeyen, tuzlanmış özetler olarak saklanır.
- **openpyxl (≥ 3.1):** Öğrenci listeleri Excel'den içe aktarılır ve sonuçlar Excel'e aktarılır.
- **GCC ve Windows Job Object:** C11 programlarını derlemek ve süreçlerin çalışma, bellek ve alt süreç sınırlarını uygulamak için kullanılır.

## B. Ağ İletişimi ve Protokol

Öğrenci uygulaması açıldığında sunucu UDP broadcast ile aranır: 50555 numaralı porta `LABSINAV_DISCOVER` içerikli bir paket gönderilir. Eğitmen bilgisayarında çalışan keşif dinleyicisi `{"service": "labsinav", "host": ..., "port": 8765}` biçiminde cevap verir; öğrenci uygulaması, cevabın geldiği IP adresini ve cevaptaki portu sunucu adresi olarak kullanır. Her denemede cevap 2 saniye beklenir; sunucu bulunamazsa arama 3 saniyede bir otomatik olarak tekrarlanır. Ağ broadcast'e izin vermiyorsa eğitmen bilgisayarının IP adresi giriş ekranına elle yazılabilir.

Bağlantı, 8765 numaralı port üzerinde WebSocket [2] ile kurulur. HTTP'de istemci sormadan sunucu mesaj gönderemez; bu sistemde ise sunucunun sınıftaki tüm öğrencilere aynı anda mesaj itebilmesi (sınav başladı, süre uzatıldı, sınav bitti) gerekmektedir. WebSocket tek ve sürekli açık bir bağlantı üzerinden iki yönlü iletişim sağladığı için tercih edilmiştir.

Her mesaj `{type, id, payload}` alanlarından oluşan bir JSON zarfıdır. Öğrenci uygulamasının ürettiği `id`, sunucu cevabında aynen döndürülür; böylece cevap hangi isteğe aitse onunla eşleştirilir:

```json
{"type": "save_answer", "id": "a1b2c3d4",
 "payload": {"exam_id": 3, "question_id": 12, "selected_option_id": 41}}
```

Güvenlik için üç önlem alınmıştır. Birincisi, öğrenciye giden sorular ayrı bir `QuestionForStudent` modeliyle gönderilir; bu modelde doğru şık, kabul edilen cevaplar ve gizli test girdisi veya beklenen çıktısı gibi alanlar bulunmaz ve modele tanımsız alan eklenmesi engellenmiştir. İkincisi, süreyi sunucu belirler (bkz. Bölüm II-D). Üçüncüsü, şifreler bcrypt [3] ile özetlenerek saklanır. Tablo I'de temel mesajlar verilmiştir.

**Tablo I. Temel protokol mesajları**

| Mesaj | Yön | Açıklama |
|---|---|---|
| `login` | İ → S | Öğrenci numarası ve şifreyle giriş isteği |
| `login_ok` | S → İ | Giriş başarılı; öğrenci adı ve sınıfı |
| `exam_start` | S → İ | Sorular, bitiş zamanı ve kayıtlı cevaplar |
| `save_answer` | İ → S | Değişen cevabın otomatik kaydı (2 sn gecikmeli) |
| `submit` | İ → S | Öğrencinin sınavı bitirmesi |
| `exam_end` | S → İ | Süre doldu veya eğitmen sınavı durdurdu |
| `exam_update` | S → İ | Eğitmen süre ekledi; yeni bitiş zamanı |
| `error` | S → İ | Hata kodu ve Türkçe açıklama |
| `run_code` | İ → S | Kodu derle ve testleri çalıştır |
| `run_result` | S → İ | Derleme ve test durumları |
| `measure_code` | İ → S | Karmaşıklık ölçümü isteği |
| `measure_result` | S → İ | Karmaşıklık ve ölçüm noktaları |

## C. Veri Tabanı Tasarımı

Veri tabanı olarak SQLite seçilmiştir; ayrı bir veri tabanı sunucusu kurulumu gerektirmez, ana veri tabanı `data/labsinav.db` dosyasında tutulur. WAL modunda veri tabanı açıkken ek günlük dosyaları da bulunduğundan yedek, dosya elle kopyalanarak değil, Ayarlar menüsündeki yedekleme komutuyla alınır; bu komut uygulama açıkken de tutarlı bir kopya üretir.

Veri modeli Bölüm III'te sınıf diyagramı olarak verilmiştir. `users` tablosu eğitmen ve öğrencileri rolleriyle tutar; öğrenciler `classes` tablosundaki bir sınıfa bağlıdır. Sorular `questions` tablosunda tutulur ve `categories` tablosundaki bir kategoriye bağlanabilir; çoktan seçmeli soruların şıkları `question_options`, klasik sorularda kabul edilen cevaplar ise `classic_accepted_answers` tablosunda bulunur. `exams` tablosu bir sınıfa ait sınavları, `exam_questions` ise sınavla soruları sıra ve puan bilgisiyle eşleştirir. Her öğrencinin bir sınavdaki kâğıdı `submissions`, soru bazındaki cevapları `answers` tablosunda tutulur; bir öğrenci aynı sınav için tek kâğıda sahip olabilir. Giriş, sınav başlatma, öğrenci gönderimi, otomatik gönderim ve bağlantı kesintisi olayları zaman bilgisiyle `event_logs` tablosuna yazılır; eğitmen bunları sınav ve öğrenciye göre filtreleyebilir ve dışa aktarabilir. Kod sorularının ölçüm ayarları `code_questions`, görünür ve gizli testleri `test_cases` tablosunda saklanır. Kod sonuçları `code_results` içinde, cevapla ilişkili derleme, test ve ölçüm kayıtları olarak tutulur. Sınavdaki test ve karmaşıklık ağırlıkları `exams` tablosundadır.

Veri tabanı WAL modunda açılır; böylece yazma sürerken okuma yapılabilir [4]. Ayrıca yazan tüm işlemler `write_session()` ile tek bir kilit altında sırayla yapılır; bu yöntem eş zamanlı yazma çakışmasını önler. 40 öğrencilik yük testlerinde veri tabanı kilidi hatası gözlenmemiştir. Bir sınavda kullanılmış soru silinmez, `is_archived` ile arşivlenir; böylece eski sınav sonuçları bozulmaz.
