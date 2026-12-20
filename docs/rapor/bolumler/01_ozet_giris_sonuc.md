# Özet, I. Giriş, V. Sonuç

## Özet

Programlama laboratuvarı sınavlarında kâğıt üzerinde yazılan kod doğrudan çalıştırılamamakta ve yalnızca doğru çıktıya göre yapılan değerlendirmelerde algoritmaların verimliliği gözden kaçmaktadır. LabSınav, bu sorunlar için internet gerektirmeden yerel ağda çalışan bir masaüstü sınav sistemi sunmaktadır. Eğitmen bilgisayarı sunucu olarak çalışırken öğrenciler istemci uygulamasıyla sınava katılmaktadır. Her iki uygulama Python ve PySide6 ile geliştirilmiş, haberleşme WebSocket ve veri saklama SQLite ile sağlanmıştır. Çoktan seçmeli ve klasik soruların yanında C programlama soruları da desteklenmektedir. Öğrenci kodu sunucuda GCC ile derlenip test senaryolarında çalıştırılmakta, çalışma süresi ve tepe bellek değerleri büyüyen girdiler üzerinden ölçülmektedir. Puan, geçen test oranı ve beklenen karmaşıklığa uygunluk üzerinden hesaplanmaktadır. Sonuçlar öğrenci ve sınıf bazında incelenebilmekte, Excel'e aktarılabilmektedir. Sistemin otomatik test koşusunda 785 test başarıyla tamamlanmıştır. Yedi örnek C çözümünün ölçümleri, doğrusal ve karesel algoritmaların ayrılabildiğini göstermiştir. Aynı bilgisayarda 40 eş zamanlı öğrenci bağlantısıyla yapılan yük testinde tüm cevaplar kaydedilmiş, test ve ölçüm istekleri tamamlanmış, kırk kâğıdın tamamı puanlanmıştır. Ölçüm gürültüsü, giriş boyutları ve Windows süreç sınırları sonuçların yorumlanmasında dikkate alınmıştır.

**Anahtar Kelimeler—** elektronik sınav, C programlama, karmaşıklık analizi, yerel ağ, otomatik puanlama

## I. Giriş

Programlama derslerinde yalnızca kodun yazılması, programın doğru çalıştığını göstermek için yeterli değildir. Kâğıt üzerinde çözülen sınavlarda program derlenemediğinden sözdizimi hataları ve yanlış çıktılar sonradan fark edilebilir. Bir çözüm bütün testleri geçse bile aynı problemi daha verimli çözen başka bir algoritmayla aynı puanı alabilir. Örneğin O(n²) ve O(n log n) zaman karmaşıklığına sahip iki algoritmanın büyük girdilerdeki çalışma süreleri arasında önemli fark oluşmaktadır.

İnternete bağımlı değerlendirme araçlarında bağlantı kesintileri, kurum dışındaki veri saklama koşulları ve hizmet maliyetleri laboratuvar derslerinde dikkate alınmalıdır. Üniversitenin kendi bilgisayarları üzerinde çalışabilen bir sistemle soru bankası, sınav dağıtımı ve sonuç takibi aynı uygulamada toplanabilir.

LabSınav'da eğitmen uygulaması hem arayüz hem sunucu görevini üstlenir. Öğrenci uygulaması sunucuyu yerel ağda bulur, giriş yapar ve sınavı çözer. PySide6 [1] masaüstü arayüzü, WebSocket [2] ise tek bağlantı üzerinden iki yönlü mesajlaşma için kullanılmıştır. Sınav süresi sunucuda belirlenmekte ve bağlantı koptuğunda öğrenci cevaplarının yerel yedeği tutulmaktadır.

Vize aşamasında giriş, ağ iletişimi, soru bankası, sınav oluşturma, cevap toplama ve klasik puanlama işlemleri geliştirilmiştir. Final aşamasında C kodu derleme, görünür ve gizli testler, süre ve bellek ölçümü, karmaşıklık karşılaştırması ve kod raporları sisteme eklenmiştir. Bu çalışmada iki aşama birlikte ele alınmaktadır.

Bölüm II'de sistemin mimarisi, verileri, sınav akışı ve kod değerlendirme yöntemi anlatılmaktadır. Bölüm III'te akış ve UML diyagramları, Bölüm IV'te otomatik test ve ölçüm sonuçları, Bölüm V'te ise elde edilen sonuçlar ve sınırlamalar verilmektedir.

## V. Sonuç

LabSınav ile yerel ağ üzerinden sınav hazırlama, dağıtma, cevap toplama ve puanlama işlemleri tek sistemde birleştirilmiştir. Final aşamasında öğrencinin C kodunu çalıştırabilmesi ve test sonuçlarını sınav sırasında görebilmesi sağlanmıştır. Zaman ve bellek karmaşıklığı da puanlamaya katılarak aynı doğrulukta çalışan algoritmaların verimlilik farklarının değerlendirilmesi mümkün olmuştur.

Örnek çözümlerde toplam formülü ile döngülü çözümün, Kadane algoritması ile kaba kuvvet yönteminin ve döngülü Fibonacci ile özyinelemeli Fibonacci'nin ölçümleri farklı büyüme eğilimleri göstermiştir. Kod raporları bu sonuçların öğrenci ve sınıf bazında incelenmesini sağlar.

Karmaşıklık tahmini deneysel bir yöntemdir. Küçük sürelerde süreç açılış maliyeti baskın olabilir. O(1) ile O(log n) ve O(n) ile O(n log n) sınıfları her durumda ayırt edilemez. Yavaş bir programda bellek farkının gözlenebileceği boyutlara ulaşılamayabilir. Bu nedenle yetersiz ölçüm elle kontrol edilmek üzere işaretlenir. Girdi boyutları eğitmen tarafından referans çözümle denenerek seçilmelidir.

Windows Job Object, yasak başlık ve işlev kontrolü ile süre ve çıktı sınırları okul ortamına yönelik temel koruma sağlar. Bunlar işletim sistemi düzeyinde eksiksiz bir kod yalıtımı sağlamaz. Ayrıca yerel ağın gerçek gecikmesi, birden fazla fiziksel bilgisayarla yapılacak laboratuvar denemesinde değerlendirilmelidir. Bir sonraki çalışma olarak farklı donanımlarda ölçüm eşiklerinin karşılaştırılması ve daha geniş girdi üreteçlerinin denenmesi düşünülebilir.
