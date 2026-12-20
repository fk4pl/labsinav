# II-F ve IV. Bölüm

## F. Dayanıklılık ve Sınav Güvenliği

Öğrenci uygulamasında cevaplar her değişiklikte sunucuya gönderilmenin yanı sıra öğrenci bilgisayarındaki bir JSON yedek dosyasına da yazılmaktadır. Dosya önce geçici bir dosyaya yazılıp tek adımda asıl dosyanın yerine konduğundan, yazma yarıda kesilse bile eski yedek bozulmamaktadır. Bağlantı koptuğunda sunucunun onaylamadığı cevaplar işaretli tutulmakta ve bağlantı yeniden kurulunca gönderilmektedir. Uygulama çöküp yeniden açıldığında yerel yedek, sunucudan gelen kayıtlı cevaplarla birleştirilir; aynı soru için iki cevap varsa değişiklik zamanı daha yeni olan kazanır. Yedek yazılamazsa öğrenci uyarılır ve sınav kesintisiz sürer. Sınav gönderildiğinde yedek silinir.

Sınav başladığında pencere tam ekrana geçer ve sınav bitene kadar kapatma ve küçültme istekleri reddedilir. Alt+Tab ve Ctrl+Alt+Del kısayolları işletim sistemi düzeyinde olduğundan engellenememektedir; bu nedenle pencereden her çıkış sunucuya `focus_lost` mesajıyla bildirilip loglanır ve pencere kısa bir süre sonra yeniden öne getirilmeye çalışılır. Sunucu çöker ve süre 15 saniyelik payla birlikte dolarsa sınav modu kilidi kendiliğinden kalkar; öğrenci kilitli kalmaz, yedek silinmez ve dosyanın yeri ekranda gösterilir.

## IV. Test ve Değerlendirme

Güncel sürümde pytest ile 646 otomatik test başarıyla tamamlanmıştır (85,32 saniye). Testler arasında soru bankası, sınav oturumu, WebSocket iletişimi, C derleyicisi, süre ve bellek sınırları, karmaşıklık sınıflandırması, kod puanlama ve rapor ekranlarına ilişkin senaryolar bulunmaktadır. Kod raporunda gizli testlerin yalnızca eğitmen tarafından görülebilmesi, soru bazında sınıf istatistikleri, seçilen boyutta öğrenci karşılaştırması ve Excel kod sayfalarının oluşturulması da otomatik testlerle doğrulanmıştır.

Ayrıca dört dakikalık daha uzun bir yük testi yapılmıştır. Bu koşuda 40 öğrenci, 3142 cevap kaydı, 532 test isteği ve 22 karmaşıklık isteği bulunur. Test yanıtı ortalama 248 ms, en uzun ölçüm bekleme süresi 2,7 sn ve sınav sonrası 40 kâğıdın puanlanması 82 sn olarak kaydedilmiştir. Bu koşuda gizli test bilgisi sızıntısı ve beklenmeyen öğrenci hatası gözlenmemiştir. Hatalı programlarla yapılan denemelerde eksik noktalı virgül ve yasak system çağrısı derleme aşamasında reddedilmiş, sonsuz döngü 2007 ms'de sonlandırılmış, aşırı bellek ayırma bellek sınırı, NULL işaretçiye yazma ise çalışma hatası olarak raporlanmıştır.

Önceki vize yük testinde 40 sahte öğrencinin normal ve yoğun kayıt senaryolarında hata alan öğrenci olmamış, ortalama kayıt yanıtı her iki koşuda 5,9 ms ölçülmüştür. Final yük testinde ise `scripts/fake_students.py` betiğiyle geçici veri tabanı üzerinde kod soruları da içeren sınav kullanılmıştır. Sunucu ve sahte öğrenciler aynı bilgisayarda çalıştırılmıştır. Bu yüzden süreler fiziksel laboratuvar ağının gecikmesini içermemektedir.

Yaklaşık bir dakikalık ilk final koşusunda 40 öğrencinin tamamı sınava girmiş, 8 öğrenci erken göndermiş ve 32 öğrenci otomatik olarak gönderilmiştir. Bağlantısı kesilen sekiz öğrencinin kayıtlı cevapları yeniden bağlanmada doğrulanmıştır. 127 test isteğinde ortalama yanıt 485,6 ms, p95 1041,2 ms ölçülmüştür. Gizli test alanı sızıntısı ve beklenmeyen hata alan öğrenci sayısı sıfırdır. Kırk kâğıdın puanlaması sınavın durdurulmasından yaklaşık 42,1 saniye sonra tamamlanmıştır.

İkinci koşuda aynı anda 40 gerçek WebSocket bağlantısı kurularak S2 sorusuna 40 cevap kaydı, 40 test isteği ve bunlarla birlikte 20 karmaşıklık ölçümü gönderilmiştir. Tüm cevaplar alınmış ve bütün kâğıtlar puanlanmıştır. Ortalama ölçüm yanıtı 22,2 saniye, en uzun ölçüm yanıtı 41,8 saniyedir. Bu süre, tek ölçüm iş parçacığındaki kuyruk beklemesini de içerir. Ölçüm isteği beklerken kayıt yanıtı ortalama 11,9 ms olarak ölçülmüştür. Başlatmadan puanlamanın tamamlanmasına kadar 52,4 saniye, son öğrencinin gönderimi sonrasında ise 10,1 saniye geçmiştir.

**Tablo II.** 40 öğrenciyle final yük testi

| Ölçüt | 1 dk, test | Eşzamanlı ölçüm |
|---|---|---|
| Bağlanan öğrenci | 40 | 40 |
| Kaydedilen cevap | 769 | 40 |
| Ortalama kayıt (ms) | 20,2 | 11,9 |
| Kayıt p95 (ms) | 33,0 | 16,9 |
| run_code isteği | 127 | 40 |
| Ortalama run_result (ms) | 485,6 | 1411,9 |
| measure_code isteği | 0 | 20 |
| Ortalama measure_result (ms) | — | 22213,0 |
| Gizli test alanı sızıntısı | 0 | 0 |
| Hata alan öğrenci | 0 | 0 |
| Puanlanan kâğıt | 40/40 | 40/40 |

Yedi C örneği `analyze_code --json` aracıyla ayrı ayrı ölçülmüştür. Şekil 7 log-log süre grafiğini, Şekil 8 boyuta göre tepe belleği gösterir. Tablo III'te teorik ve ölçülen sınıflar, beş testin geçme oranı ve 20 puan üzerinden hesaplanan sonuçlar karşılaştırılmıştır. Test ağırlığı %70, karmaşıklık ağırlığı %30'dur.

S1 formül çözümü sabit süreli görünürken döngünün ölçülen eğimi 0,99'dur. S2'de akış Kadane çözümü O(n log n) olarak sınıflandırılmıştır. Bu, gerçek O(n) algoritmanın ölçüm gürültüsüyle karışabileceği bir örnektir. O(n) beklenirken bu sınıf puanı düşürmemektedir. Dizili Kadane'nin bellek eğimi 1,03, kaba kuvvetin zaman eğimi 1,96 olarak ölçülmüştür. Kaba kuvvet belleğinin belirlenememesinin nedeni yalnızca iki geçerli bellek ölçüm noktasına ulaşılmasıdır.

S3'ün döngülü çözümü n = 20–40 aralığında süre eşiğinin altında kaldığı için O(1) görünmüştür. Özyinelemeli çözüm ise O(2ⁿ) olarak sınıflandırılmış ve n = 40 için 972 ms ölçülmüştür. Bu örnekler, ölçülen sınıfın seçilen girdi aralığına bağlı olduğunu göstermektedir.

Özyinelemeli Fibonacci büyük gizli girdide yığın taşması nedeniyle başarısız olmuştur. Diğer altı çözüm bütün testleri geçmiştir. Bu sonuç, kodun doğruluğu ve karmaşıklığının puana birlikte yansıtıldığını göstermektedir.

## Demo ölçüm sonuçları

| Çözüm | Teorik / ölçülen zaman | Teorik / ölçülen bellek | Test | Puan |
|---|---|---|---|---|
| S1 Formül | O(1) / O(1) | O(1) / O(1) | 5/5 | 20 |
| S1 Döngü | O(n) / O(n) | O(1) / O(1) | 5/5 | 17 |
| S2 Kadane akış | O(n) / O(n log n) | O(1) / O(1) | 5/5 | 20 |
| S2 Kadane dizi | O(n) / O(n) | O(n) / O(n) | 5/5 | 18,5 |
| S2 Kaba kuvvet | O(n²) / O(n²) | O(n) / belirsiz | 5/5 | 15,5 |
| S3 Döngü | O(n) / O(1) | O(1) / O(1) | 5/5 | 20 |
| S3 Özyineleme | O(2ⁿ) / O(2ⁿ) | O(n) / O(1) | 4/5 | 13,6 |


---

## Ölçüm kayıtları

Ham analiz JSON dosyaları ve yük testi çıktıları `docs/rapor/olcumler/` klasöründedir. Ölçümler aynı Windows bilgisayarda Python 3.14 ve GCC 16.2 ile yapılmıştır. Fiziksel cihazlar arası LAN denemesi bu koşulara dahil değildir.
