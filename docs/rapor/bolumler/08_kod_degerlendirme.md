# II. Yöntem — Kod değerlendirme

## G. C Kodunun Derlenmesi ve Çalıştırılması

Eğitmen kod sorusu oluştururken başlangıç kodunu, görünür ve gizli testleri, zaman ve bellek sınırlarını, girdi üretecini ve beklenen karmaşıklık sınıflarını belirler. Öğrenci kodunu editörde yazıp Derle ve Test Et düğmesine bastığında kod sunucuya gönderilir. Derleme hataları, geçen test sayısı ve görünür testlerin çıktıları arayüzde gösterilir. Karmaşıklığı Ölç düğmesi zaman ve bellek sınıflarını, ölçüm noktalarını ve uygunluğu öğrenciye sunar. Sunucu önce sınavın devam ettiğini, sorunun bu sınavda olduğunu ve öğrencinin kâğıdını göndermediğini kontrol eder.

Derlemeden önce başlık izin listesi ve yasak işlevler kontrol edilir. Kod ayrı bir geçici klasöre yazılarak GCC ile C11 standardında ve -O0 seçeneğiyle derlenir. Bu seçenek, derleyici optimizasyonlarının [5] algoritmik büyüme farklarını gizlemesini azaltır. Derleme için 15 saniye süre sınırı uygulanır.

Windows'ta derlenen program askıda başlatılır ve Job Object [6] içine alındıktan sonra devam ettirilir. Job Object tek süreç ve bellek sınırı uygular, kapatıldığında içindeki süreci sonlandırır. Test girdileri UTF-8 baytlar olarak standart girdiden iletilir. Standart çıktı 64.000 baytla sınırlandırılır. Süre aşıldığında program sonlandırılır. Bellek sınırına ulaşan tahsisler Windows tarafından engellenir. Bellek sınırı bildirimi, ilgili süreç çıkış kodları veya tepe belleğin sınırın %95'ine ulaşması bellek hatası olarak değerlendirilir. Program normal biterse çıktısı beklenen sonuçla karşılaştırılır. Satır sonlarındaki boşluklar ve sondaki boş satırlar karşılaştırmayı etkilemez. Gizli testlerde öğrenciye sadece test durumu ve sabit bir açıklama gösterilir.

Şekil 4 gönderim sonrasındaki değerlendirmeyi, Şekil 5 ise sınav sırasında yapılan test ve ölçüm isteklerinin mesaj sırasını gösterir. Derleme ve test işleri ayrı bir iş parçacığı havuzunda yürütülür. Karmaşıklık ölçümleri tek iş parçacığında sırayla çalışır. Böylece cevap kayıtlarını işleyen ağ döngüsü uzun bir değerlendirmeyi beklemez.

## H. Zaman ve Bellek Karmaşıklığı Tahmini

Karmaşıklık ölçümünde öğrencinin kodu giderek büyüyen girdilerle çalıştırılır. Dört girdi üreteci vardır: yalnız n, rastgele tam sayı dizisi, sıralı tam sayı dizisi ve küçük harflerden oluşan metin. Rastgele üreteçler aynı n için aynı girdiyi verir. Eğitmen sorunun yapısına uygun üreteci ve boyutları seçer. Soruyu kaydetmeden önce Referans çözümle dene penceresinde kendi çözümünü aynı testler ve boyutlarla çalıştırabilir; ölçülen sınıf beklenenden farklıysa sistem boyutların değiştirilmesini önerir.

Program açılış maliyetini hesaba katmak için önce bir sayı okuyup yazan küçük bir C programı beş kez çalıştırılır. En küçük süre ve bellek değerleri taban olarak saklanır. Asıl ölçümde ilk boyutta bir ısınma çalıştırması yapılır. Her boyut en fazla üç kez denenir ve en küçük çalışma süresi ile en büyük tepe bellek değeri alınır. Bir boyuttaki en küçük süre 0,5 saniyeyi aşarsa veya çalışma hatası oluşursa daha büyük boyutlara geçilmez. Ölçümde her çalıştırmanın süre sınırı 2 saniyedir. Öğrenci ölçümü için 8, puanlama ölçümü için 20 saniyelik toplam bütçe uygulanır; bütçe her çalıştırmadan önce kontrol edilir.

Süre, süreç devam ettirildikten sonraki duvar saatiyle ölçülür. Bellek için Windows Job Object'in tepe süreç belleği kullanılır. Taban değerleri çıkarıldıktan sonra zaman için 20 ms, bellek için 32 KB eşik kullanılır. Zaman eşiğini geçen yalnızca bir veya iki nokta varsa güncel sürüm bu noktaları 5 ms eşiğiyle tamamlamaya çalışır. Böylece hızlı bilgisayarda doğru algoritma daha az kez ölçümsüz kalır.

Algoritma 3'te görüldüğü gibi her aday karmaşıklık fonksiyonu için ölçülen değerin aday fonksiyona oranının logaritması hesaplanır. Bu logaritmaların standart sapması küçükse oran boyutlar arasında daha sabittir. Zaman için O(1), O(log n), O(n), O(n log n), O(n²), O(n³), O(2ⁿ); bellek için O(1), O(n), O(n²) adayları denenir. Skoru en iyi skorun 1,1 katını aşmayan adaylar arasından en basit sınıf seçilir. Log-log eğim de raporlanır. Sınıflandırma için en az üç geçerli nokta gerekir. En az üç ölçüm alınmış, bütçe dolmamış ve bütün noktalar eşik altında kalmışsa O(1) kabul edilir. Diğer yetersiz ölçümlerde program hatası, aşırı yavaşlık veya genel ölçüm yetersizliği ayrı kaydedilir.

## I. Kod Sorularının Puanlanması

Puanlama iki ölçüte dayanır: geçen test oranı p ve karmaşıklık uygunluğu u. Soru puanı P, test ağırlığı w_test ve karmaşıklık ağırlığı w_karm olmak üzere puan P × p × (w_test + w_karm × u) biçiminde hesaplanır. Ağırlıkların toplamı 1'dir ve eğitmen sınavı oluştururken test ağırlığını seçer.

Zaman ve bellek için uygunluk ayrı ayrı 1, 0,5 veya 0 olabilir. Ölçülen sınıf beklenenle aynı ya da daha iyiyse 1, bir sınıf kötüyse 0,5, daha kötüyse 0 verilir. Ölçümde O(n) ile O(n log n) güvenilir biçimde ayrılamadığı için O(n) beklenirken O(n log n) ölçümü de 1 kabul edilir. Program hatasına bağlı ölçülemeyen sınıfa 0, ölçüm yetersizliğinde 0,5 verilir ve eğitmene kontrol uyarısı gösterilir. İki uygunluğun ortalaması u değeridir. Bellek puanlaması ayarlardan kapatılmışsa yalnızca zaman uygunluğu kullanılır.

Algoritma 4'te önce program derlenir ve bütün testler uygulanır. Boş kod, başlangıç koduyla aynı cevap, derlenmeyen kod veya hiç test geçmeyen cevap 0 puan alır. Aynı soru ve kod özeti için önceden alınmış karmaşıklık ölçümü varsa puanlama sırasında bu ölçüm kullanılır. Uzun derleme, test ve ölçüm işlemleri veri tabanı yazma kilidi dışında yapılır.

Örneğin 20 puanlık bir soruda test ağırlığı 0,7, karmaşıklık ağırlığı 0,3 ve test oranı 1 ise u = 0,75 için sonuç 18,5 puandır. Test oranı yarıya düşerse aynı uygunlukla puan da yarıya iner. Böylece hızlı fakat yanlış çıktı üreten kodun karmaşıklık puanı doğruluğuyla orantılı kalır.

## J. Öğrenci ve Sınıf Bazlı Raporlama

Gönderilen her kod cevabının derleme sonucu, test durumları, çalışma süreleri ve tepe bellek değerleri saklanır. Tekil kod raporu bu bilgileri ölçülen ve beklenen karmaşıklıklarla, uygunluk değerleriyle ve puan dökümüyle birlikte gösterir.

Genel sonuç ekranında sınıf puan ortalaması ve öğrenci bazında doğru cevap sayıları gösterilir. Eğitmen Kod Analizi sekmesinde soru bazında zaman ve bellek karmaşıklığı dağılımını, geçen test oranlarını ve öğrenci sonuçlarını karşılaştırabilir. Ölçüm noktaları arasından bir girdi boyutu seçilerek öğrencilerin süre ve bellek değerleri incelenebilir. Excel dışa aktarımında Özet, Öğrenciler ve Soru Analizi sayfalarına ek olarak kod soruları bulunan sınavlarda Kod Sonuçları ve Kod Özeti sayfaları oluşturulur. Öğrenciye gizli test ayrıntıları ve nihai puan gönderilmez; eğitmen sonuç ekranından değerlendirme raporuna erişir. Gerektiğinde eğitmenin elle verdiği puan yeniden puanlama sırasında korunur.

---

## Algoritma 3. Karmaşıklık tahmini

### Açıklamalı sürüm

```
Algoritma 3. Karmaşıklık tahmini
GİRDİ: exe, üreteç, boyutlar, bütçe
ÇIKTI: zaman, bellek, ölçüm noktaları
 1 taban ← TABAN_ÖLÇ()   ▷ 5 kez, en küçük süre ve bellek
 2 noktalar ← []
 3 HER n İÇİN artan sırada
 4   EĞER bütçe dolduysa DÖNGÜDEN ÇIK
 5   girdi ← ÜRET(üreteç, n)
 6   İlk boyutsa ISINMA ÇALIŞTIR
 7   En fazla 3 tekrar ÇALIŞTIR
 8   noktaya min(süre), max(bellek) yaz
 9   EĞER hata veya süre > 500 ms İSE
10     DÖNGÜDEN ÇIK
11   BİTİR
12 BİTİR
13 HER tür İÇİN (zaman, bellek)
14   geçerli ← taban çıkar ve eşik uygula
     (gerekirse zaman için 5 ms eşiği)
15   EĞER geçerli sayısı < 3 İSE
16     O(1), program_error veya insufficient
17   DEĞİLSE
18     HER aday f İÇİN
19       skor ← STD(log(değer) - log(f(n)))
20     BİTİR
21     en düşük skorlu sınıfı seç
22     yakın skorda daha basit sınıfı seç
23   BİTİR
24   log-log eğimi hesapla
25 BİTİR
26 DÖNDÜR zaman, bellek, noktalar
```

### Açıklama (rapor metni)

Ölçüm ve sınıflandırma ayrı fonksiyonlardır. Bu ayrım sayesinde algoritmanın davranışı gerçek program çalıştırmadan yapay ölçümlerle de test edilebilir. Zaman aşımına uğrayan nokta zaman sınıflandırmasına girmez ancak ölçülen tepe belleği bellek sınıflandırmasında kullanılabilir.

### Word için düz metin

```
Algoritma 3. Karmaşıklık tahmini
GİRDİ: exe, üreteç, boyutlar, bütçe
ÇIKTI: zaman, bellek, ölçüm noktaları
 1 taban ← TABAN_ÖLÇ()
 2 noktalar ← []
 3 HER n İÇİN artan sırada
 4   EĞER bütçe dolduysa DÖNGÜDEN ÇIK
 5   girdi ← ÜRET(üreteç, n)
 6   İlk boyutsa ISINMA ÇALIŞTIR
 7   En fazla 3 tekrar ÇALIŞTIR
 8   noktaya min(süre), max(bellek) yaz
 9   EĞER hata veya süre > 500 ms İSE
10     DÖNGÜDEN ÇIK
11   BİTİR
12 BİTİR
13 HER tür İÇİN (zaman, bellek)
14   geçerli ← taban çıkar ve eşik uygula
     (gerekirse zaman için 5 ms eşiği)
15   EĞER geçerli sayısı < 3 İSE
16     O(1), hata veya yetersiz olarak ayır
17   DEĞİLSE
18     HER aday f İÇİN
19       skor ← STD(log(değer) - log(f(n)))
20     BİTİR
21     en düşük skorlu sınıfı seç
22     yakın skorda basit sınıfı seç
23   BİTİR
24   log-log eğimi hesapla
25 BİTİR
26 DÖNDÜR zaman, bellek, noktalar
```

---

## Algoritma 4. Kod sorusu puanlama

### Açıklamalı sürüm

```
Algoritma 4. Kod sorusu puanlama
GİRDİ: cevap, soru, ağırlıklar
ÇIKTI: puan, test ve ölçüm raporu
 1 EĞER cevap.elle İSE DÖNDÜR mevcut puan
 2 EĞER boş veya başlangıç kodu İSE
 3   DÖNDÜR 0 puan
 4 BİTİR
 5 derleme ← DERLE(kod)   ▷ yasak kontrolü dahil
 6 EĞER derleme başarısız İSE DÖNDÜR 0
 7 testler ← TEST_ET(derleme.exe, soru)
 8 p ← geçen / toplam
 9 EĞER p = 0 İSE DÖNDÜR 0
10 analiz ← ÖNBELLEK(soru, kod özeti)
11 EĞER analiz yok İSE
12   analiz ← KARMAŞIKLIK_TAHMİNİ(...)
13   ÖNBELLEĞE_KOY(analiz)
14 BİTİR
15 ut ← UYGUNLUK(zaman, beklenen)
16 ub ← UYGUNLUK(bellek, beklenen)
17 u ← (ut + ub) / 2
18 EĞER bellek puanı kapalıysa u ← ut
19 testPuan ← P × w_test × p
20 karmPuan ← P × w_karm × u × p
21 puan ← YUVARLA(testPuan + karmPuan, 2)
22 DÖNDÜR puan, testler, analiz
23 ÇAĞIRAN: sonucu yazma kilidiyle kaydet
```

### Açıklama (rapor metni)

Test puanı ve karmaşıklık puanı aynı doğruluk oranıyla çarpılır. Ölçüm yetersizliği ile programın çalışma hatası farklı değerlendirilir. Sonuç kaydedilirken elle puan verilmiş cevaplar korunur ve öğrencinin toplam puanı güncellenir.

### Word için düz metin

```
Algoritma 4. Kod sorusu puanlama
GİRDİ: cevap, soru, ağırlıklar
ÇIKTI: puan, test ve ölçüm raporu
 1 EĞER cevap.elle İSE DÖNDÜR mevcut puan
 2 EĞER boş veya başlangıç kodu İSE
 3   DÖNDÜR 0 puan
 4 BİTİR
 5 derleme ← DERLE(kod)
 6 EĞER derleme başarısız İSE DÖNDÜR 0
 7 testler ← TEST_ET(derleme.exe, soru)
 8 p ← geçen / toplam
 9 EĞER p = 0 İSE DÖNDÜR 0
10 analiz ← ÖNBELLEK(soru, kod özeti)
11 EĞER analiz yok İSE
12   analiz ← KARMAŞIKLIK_TAHMİNİ(...)
13   ÖNBELLEĞE_KOY(analiz)
14 BİTİR
15 ut ← UYGUNLUK(zaman, beklenen)
16 ub ← UYGUNLUK(bellek, beklenen)
17 u ← (ut + ub) / 2
18 EĞER bellek puanı kapalıysa u ← ut
19 testPuan ← P × w_test × p
20 karmPuan ← P × w_karm × u × p
21 puan ← YUVARLA(testPuan + karmPuan, 2)
22 DÖNDÜR puan, testler, analiz
23 ÇAĞIRAN: sonucu yazma kilidiyle kaydet
```
