# Proje durumu (20 Aralık 2026)

Yeni bir sohbet bu dosyayı okuyarak kaldığı yerden devam eder. Plan ve kurallar: `docs/PROMPTLAR_FINAL.md`
(özellikle K0 kapsam kuralı), proje kuralları: `CLAUDE.md`. Teslim: 20 Aralık 23:59.

## Biten adımlar (hepsi commit'li, 646 test geçiyor)
| Adım | Ne |
|---|---|
| F0–F3 | Ortak sözleşme, derleyici/çalıştırıcı, karmaşıklık, kod sorusu + seed |
| F4–F6 | Sunucu + puanlama, öğrenci ekranı, kod raporu + Kod Analizi + Excel |
| F7–F8 | 40 öğrencilik yük testi (hata 0, sızıntı 0), açık tema + Evet/Hayır |
| F9 | Final Demo tek bilgisayarda iki uygulamayla baştan sona çözüldü (82,5 puan, beklenen gibi); çıkan görünüm hataları düzeltildi |
| F10 | Demo senaryosu, modül anlatımları ve soru-cevaplar: `docs/DEMO.md` |
| F11 | Kod sorusu penceresinde "Referans çözümle dene" |
| F12 | İki .exe paketi derlendi; `tools/mingw` içindeki gcc ile paketten C programı derlenip çalıştırıldı |
| Rapor | `docs/rapor/LabSinav_Rapor.pdf` ve `.docx`, 11 sayfa, test sayısı güncel |

Bilerek bırakılan: yavaş ağda başlat/durdur sırasında kısa bekleme (K0).

## Kalanlar (ekibin yapacağı)
- **İki ayrı bilgisayarla aynı ağda deneme yapılmadı.** Önce eğitmen bilgisayarında güvenlik duvarı kuralı eklenir
  (uygulama soruyor, yönetici izni gerekir). Yapılırsa sonucu rapora eklenir.
- GitHub'a yükleme: kullanıcı onay verene kadar push yapılmaz; adres kullanıcıdan alınacak.

## Her değişiklikten sonra kontrol yöntemi
1. `git status`, tüm `pytest`, değişikliği oku, K0 kapsam kontrolü (fazla da eksik de olmasın).
2. Gerçek gcc ile demo puanları: S1 formül 20, döngü 17 · S2 akış 20, dizi 18,5, kaba kuvvet 15,5 · S3 döngü 20,
   özyineleme 13,6.
3. Süre ölçen testler başka iş çalışırken yapılmaz. Arayüz değiştiyse ekran görüntüsüyle bakılır.
4. Commit. `PROMPTLAR_FINAL.md` veya `AGENTS.md` değişirse masaüstü kopyası da güncellenir.
5. Teslim zip'i yeniden üretilir: `git archive --format=zip --prefix=LabSinav/ -o dist/LabSinav_Teslim.zip HEAD`

## Bilinmesi gerekenler
- O(n) beklenirken O(n log n) ölçülürse puan kırılmaz; ölçüm ikisini ayıramıyor (`docs/OLCUM_NOTLARI.md`).
- S2 kaba kuvvetin belleği bazen "belirlenemedi", bazen O(n) çıkar; puan ikisinde de 15,5.
- Raporu yeniden üretmek için python-docx, grafik için matplotlib gerekir (projenin `.venv`'inde yok). Sıra:
  `plot_complexity.py` → `build_rapor.py` → Word'den PDF'ye aktarma.
