# Demo videosu çekim metni – Türkçe sesli anlatım (3 dakika)

Video: **Türkçe sesli anlatım + İngilizce altyazı.** Sahneler, ekranda yapılacaklar ve hazırlık listesi
`docs/demo_script.md` ile aynı; altyazı metni oradaki İngilizce "Narration" sütunudur. Bu dosya sadece sesli anlatım
içindir. İki metin aynı şeyi söyler, böylece altyazı sesle örtüşür.

**Arayüz dili:** Çekimi arayüz **İngilizce** (üst çubukta EN) iken yap. Böylece ekran İngilizce altyazıyla, README
görüntüleriyle ve İngilizce Power BI raporuyla aynı olur. 6. sahnede bir kez TR'ye geçip dil seçeneğini göster.

**Süre:** Türkçe konuşma İngilizceden biraz daha uzun sürer. Metin yaklaşık 330 kelime; sakin bir hızla 3 dakikaya
sığar. Bir sahne uzarsa parantez içindeki kısımları atlayabilirsin.

**Altyazı ipucu:** Clipchamp'te önce Türkçe sesi kaydet, sonra "Altyazılar" ile otomatik altyazı oluşturup metni
`demo_script.md`'deki İngilizce cümlelerle değiştir. Altyazıyı videoya göm (export), çünkü LinkedIn ve GitHub ayrı
altyazı dosyasını her zaman göstermez.

| Süre | Ekran | Türkçe anlatım |
|---|---|---|
| 0:00–0:15 | Filo özeti, 77. gün | "Bu NABIZ: uçak motoru bakımı için bir karar destek aracı. Filo simüle edilmiş: motorlar NASA'nın N-CMAPSS veri setinden geliyor; üsler, uçaklar ve yedek parçalar üretilmiş. Üç soruyu cevaplıyor: ne kadar hazırız, sırada ne bozulacak ve ne yapmalıyız?" |
| 0:15–0:45 | **Senaryo 1.** Üs kartları, riskli motor listesi, aralık çubukları, "Why" sütunu | "Bakım planlama uzmanı güne buradan başlar. Filo hazırlığı yüzde 94, yüzde 80'lik talebin üstünde. Üç motorun bir hafta içinde sökülmesi gerekiyor. Her çubuk bir kalan ömür aralığı ve kararlar aralığın temkinli ucuna göre veriliyor, çünkü arızayı geç tahmin etmek pahalı hatadır. 'Neden' sütunu SHAP'tan geliyor: burada LPT çıkış sıcaklığı yükseliyor." |
| 0:45–1:15 | **Senaryo 2.** ESN-35118 motoru: aralık, grafik, SHAP, teşhis, sensör trendi | "Bir motora tıklayınca kalan ömrü belirsizliğiyle görünüyor: dört ile kırk dört gün arası. Arıza ilerledikçe bant daralıyor. Model tahminini sensör diliyle açıklıyor. İkinci bir model de bozulan modülü sadece sensörlerden teşhis ediyor: LPC ve HPC. Yani HPC ve LPC kitleri gerekiyor ve stokta var." |
| 1:15–1:45 | **Senaryo 3.** Bakım planı, hangar zaman çizelgesi, "Rule-based" düğmesi, "Does optimization pay off?" | "Uzman; hangar, yedek motor ve kit kısıtlarına uyan, her hafta yeniden hesaplanan bir söküm planı alıyor. Bu plan basit, kural tabanlı bir planla karşılaştırılabiliyor. Dürüst olmak gerekirse normal koşullarda optimizasyon iyi tasarlanmış bir kuraldan daha iyi değil ve ekran da bunu söylüyor." |
| 1:45–2:00 | İki kez **+1 week** | "Zamanı ileri alabiliyoruz. Bütün filo gün gün simüle ediliyor, böylece uzman risklerin nasıl geliştiğini görüyor." |
| 2:00–2:25 | **Senaryo 4.** Senaryo laboratuvarı: tempo 1.3×, kit teslim süresi 2×, çalıştır | "Filo yöneticisi 'ya şöyle olursa' diye soruyor: yüzde 30 daha fazla uçuş ve kitler iki kat geç geliyor. On simüle yıl, iki politikayla, aynı rastgele tohumlarla çalışıyor. Hazırlık yaklaşık on puan düşüyor. Burada önerilen politika dört puan önde, çünkü motor sökülmeden önce tahmin edilen arızanın kitlerini sipariş ediyor." |
| 2:25–2:45 | **Senaryo 5.** Power BI: Fleet Readiness, sonra Scenario Comparison | "Haftalık raporlama için aynı veritabanı bir Power BI raporunu besliyor: üslere göre hazırlık ve talep, yıl boyunca risk dağılımı ve az önce çalıştırdığımız dahil bütün senaryoların karşılaştırması." |
| 2:45–2:55 | **Senaryo 6.** Telefon görünümü (Ctrl+Shift+M), üst çubukta **TR**, sonra tekrar **EN** | "Operasyon ekranı telefonda da çalışıyor, hangar sahası için; Türkçe ya da İngilizce." |
| 2:55–3:00 | GitHub sayfası veya README'deki mimari diyagram | "Python, SQL Server, FastAPI, React ve Power BI; test edilmiş ve tek bir Docker komutuyla çalışıyor. İzlediğiniz için teşekkürler." |

## Telaffuz notları
- **N-CMAPSS:** "en-si-maps"
- **SHAP:** "şap"
- **LPT, LPC, HPC:** harf harf, İngilizce: "el-pi-ti", "el-pi-si", "eyç-pi-si"
- **Power BI:** "pavır bi-ay"
