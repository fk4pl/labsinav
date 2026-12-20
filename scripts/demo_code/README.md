# LabSınav – Demo C programları

Çözüm dosyaları C11 ile derlenir, girdiyi standart girdiden okur ve sonucu tek bir tam sayı olarak, satır sonuyla birlikte standart çıktıya yazar. Hata örnekleri değerlendirme sisteminin hata durumlarını göstermek için hazırlanmıştır.

## Beklenen karmaşıklıklar

| Dosya | Zaman | Ek bellek | Beklenen davranış |
| --- | --- | --- | --- |
| `s1_toplam_formul.c` | O(1) | O(1) | Toplam formülü |
| `s1_toplam_dongu.c` | O(n) | O(1) | Elemanları sırayla toplar |
| `s2_kadane_akis.c` | O(n) | O(1) | Elemanlar okunurken Kadane algoritması |
| `s2_kadane_dizi.c` | O(n) | O(n) | Dizi üzerinde Kadane algoritması |
| `s2_kaba_kuvvet.c` | O(n²) | O(n) | Olası bütün boş olmayan alt dizileri inceler |
| `s3_fib_dongu.c` | O(n) | O(1) | Modüler Fibonacci hesabı |
| `s3_fib_ozyineleme.c` | O(2ⁿ) | O(n) | Bellekleme olmadan düz özyineleme |
| `hata_derleme.c` | — | — | Derleme hatası |
| `hata_sonsuz_dongu.c` | Sınırsız | O(1) | Zaman sınırı aşımı |
| `hata_bellek.c` | Sınırsız¹ | Sınırsız¹ | Bellek sınırı aşımı |
| `hata_cokme.c` | O(1)² | O(1)² | NULL işaretçiye yazma, çalışma zamanı hatası |
| `hata_yasak.c` | — | — | Yasaklı `system` çağrısı |

¹ Her yineleme 100 MiB (104857600 bayt) ayırır ve `memset` ile doldurur. Bellek dolana veya işlem durdurulana kadar büyür.

² Çökmeden önce gerçekleştirilen işlemler sabittir. NULL işaretçiye yazma C11'de tanımsız davranıştır.

Özyinelemeli Fibonacci için O(2ⁿ) üst sınırdır. Daha sıkı zaman karmaşıklığı Θ(φⁿ), çağrı yığını karmaşıklığı ise O(n)'dir. Bellek örneğini yalnızca bellek sınırı uygulanan ortamda çalıştırın.

## S1 – 1'den n'e toplam

Girdi tek bir `n` sayısıdır (1 ≤ n ≤ 300000000). Toplam için `long long` kullanılır.

| Test | Görünürlük | Girdi | Beklenen çıktı |
| --- | --- | --- | --- |
| 1 | Görünür | `1` | `1` |
| 2 | Görünür | `10` | `55` |
| 3 | Gizli | `2` | `3` |
| 4 | Gizli | `65536` | `2147516416` |
| 5 | Gizli | `300000000` | `45000000150000000` |

Beşinci test, döngülü çözüm için 2 saniyelik zaman sınırında değerlendirilir.

## S2 – En büyük alt dizi toplamı

Girdi önce `n`, ardından [-1000, 1000] aralığında `n` tam sayı içerir. Boş alt dizi seçilemez. Bütün sayılar negatifse sonuç en büyük elemandır.

| Test | Görünürlük | Girdi | Beklenen çıktı |
| --- | --- | --- | --- |
| 1 | Görünür | `1 -7` | `-7` |
| 2 | Görünür | `9 -2 1 -3 4 -1 2 1 -5 4` | `6` |
| 3 | Gizli | `5 -8 -3 -6 -2 -5` | `-2` |
| 4 | Gizli | `4 0 0 0 0` | `0` |
| 5 | Gizli | `8 -1000 1000 1000 -1000 1000 -1000 1000 1000` | `3000` |

Kadane çözümleri ve kaba kuvvet çözümü bu beş testin tamamında aynı sonucu üretmelidir.

## S3 – Fibonacci mod 1000000007

Girdi tek bir `n` sayısıdır (0 ≤ n ≤ 100000000). F₀ = 0, F₁ = 1 ve Fₙ = (Fₙ₋₁ + Fₙ₋₂) mod 1000000007.

| Test | Görünürlük | Girdi | Beklenen çıktı |
| --- | --- | --- | --- |
| 1 | Görünür | `0` | `0` |
| 2 | Görünür | `10` | `55` |
| 3 | Gizli | `1` | `1` |
| 4 | Gizli | `30` | `832040` |
| 5 | Gizli | `100000000` | `908460138` |

Düz özyineleme ilk dört testi tamamlayabilir. Beşinci testin çağrı yığını, çalışma zamanı veya zaman sınırı nedeniyle başarısız olması beklenir.

Tablolardaki girdilere ve beklenen çıktılara birer satır sonu eklenir. S2 girdilerindeki boşluklar yerine satır sonu da kullanılabilir.

## analyze_code için önerilen boyutlar

| Soru | Girdi üretici | n değerleri |
| --- | --- | --- |
| S1 | `int_n` | 1000000, 2000000, 4000000, 8000000, 16000000, 32000000, 64000000, 128000000, 256000000 |
| S2 | `array_n` | 125, 250, 500, 1000, 2000, 4000, 8000, 16000, 32000, 64000, 128000, 256000, 512000, 1024000 |
| S3 | `int_n` | 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40 |

S2'nin kaba kuvvet çözümü ve S3'ün özyinelemeli çözümü büyük analiz boyutlarında zaman sınırına ulaşabilir.

## Derleme ve çalıştırma

Örnek olarak `demo_code` klasöründe şu komutla S1 çözümünü derleyebilirsiniz. Sistem de aynı ayarları kullanır;
`-O0` şarttır: daha yüksek optimizasyonda gcc toplama döngüsünü formüle çevirip O(n) çözümü O(1) gösterebilir.

```powershell
gcc -std=c11 -O0 -Wall -static s1_toplam_dongu.c -o s1_toplam_dongu.exe -lm
python -c "import subprocess; print(subprocess.check_output(['./s1_toplam_dongu.exe'], input=b'300000000\n').decode(), end='')"
```

Beklenen test çıktıları Python ile S1'de toplam formülü, S2'de bütün alt dizilerin toplamı ve S3'te hızlı Fibonacci ikileme yöntemi kullanılarak hesaplanır.

Hata örnekleri, kontrollü bir değerlendirme ortamında kendi hata türleriyle doğrulanır. `hata_derleme.c` için GCC'nin derleme hatası vermesi, `hata_yasak.c` için yasaklı çağrı denetiminin çalıştırma öncesinde devreye girmesi beklenir.
