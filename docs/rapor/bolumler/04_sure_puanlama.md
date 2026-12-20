# II. Yöntem — D, E

## D. Sınav Yürütme ve Süre Yönetimi

Eğitmen sınavı başlattığında sınavın durumu "running" yapılır ve bitiş zamanı (`ends_at`), başlangıç anına sınav süresi eklenerek veri tabanına yazılır. Ardından sınavın atandığı sınıfta o anda bağlı olan tüm öğrencilere `exam_start` mesajı gönderilir. Sınav başladıktan sonra giriş yapan öğrenciye de aynı mesaj giriş sırasında iletilir.

Cevaplar her değişiklikte otomatik olarak kaydedilir. Kayıt isteği 2 saniyelik gecikmeyle (debounce) gönderilir: her yeni değişiklikte zamanlayıcı baştan başlatılır ve istek, öğrenci 2 saniye boyunca değişiklik yapmadığında gönderilir. Soru değiştirildiğinde ve sınav bitirilirken bekleyen kayıtlar beklenmeden gönderilir.

Süre sunucuda tutulur ve süresi dolan sınavlar saniyede bir kontrol edilir. Süre geçtikten sonra gelen kayıt ve gönderim istekleri `TIME_UP` hatasıyla reddedilir. Öğrenci uygulaması, sunucudan gelen `server_now` değerini kendi monotonik saatiyle birlikte saklar; böylece geri sayım öğrenci bilgisayarının saatinden bağımsız olarak sunucu saatine göre gösterilir.

Süre dolduğunda sınavı göndermemiş öğrencilerin kâğıtları kayıtlı cevaplarıyla otomatik olarak gönderilir, `auto_submitted` olarak işaretlenir ve arka planda puanlanır; öğrencilere `exam_end` mesajı yollanır (Algoritma 1). Bitiş zamanı veri tabanında tutulduğundan, eğitmen uygulaması kapalıyken süresi dolan sınav uygulama açıldığında ilk kontrolde bitirilir.

Bağlantısı kopan öğrenci tekrar giriş yaptığında `exam_start` kayıtlı cevaplarla (`saved_answers`) yeniden gönderilir ve öğrenci kaldığı yerden devam eder. Aynı hesapla ikinci bir yerden giriş yapılırsa eski bağlantı kapatılır ve `duplicate_session` olayı loglanır. Şekil 2 sınavın genel akışını, Şekil 3 ise istemci ve sunucu arasındaki mesaj sırasını gösterir.

## E. Otomatik Puanlama

Kâğıtlar, öğrenci sınavı gönderdiğinde ya da sınav otomatik olarak bitirildiğinde puanlanır. Çoktan seçmeli sorularda seçilen şık doğruysa sorunun sınavdaki puanı, değilse 0 verilir. Klasik sorularda öğrenci cevabı ve kabul edilen cevaplar önce normalize edilir: metin Unicode NFC biçimine getirilir, Türkçe kurallarına göre küçük harfe çevrilir, baştaki, sondaki ve tekrarlanan boşluklar temizlenir, sondaki noktalama işaretleri atılır. Örneğin "  İSTANBUL.  " cevabı "istanbul" biçimine dönüştürülür. Normalize edilmiş cevap kabul edilen cevaplardan biriyle eşleşirse tam puan verilir (Algoritma 2).

Ayrı bir normalize işlemine gerek duyulmasının nedeni, Python'un `str.lower()` fonksiyonunun Türkçe harfleri doğru çevirmemesidir: "İ" harfi, üzerinde ayrı bir birleşik nokta işareti kalan bir "i" olarak (iki karakter), "I" harfi ise "ı" yerine "i" olarak çevrilir. Bu durumda "İSTANBUL" cevabı "istanbul" ile eşleşmez. Bu nedenle önce "I" → "ı" ve "İ" → "i" dönüşümü yapılmakta, ardından `lower()` uygulanmaktadır.

Eğitmen, klasik ve kod sorularının puanını sonuç ekranından elle değiştirebilir. Elle verilen puan `is_manual` alanıyla işaretlenir ve yeniden puanlamada korunur. Çoktan seçmeli soruların puanı elle değiştirilemez. Kod sorularının değerlendirilmesi Bölüm II-I'de açıklanmıştır.
