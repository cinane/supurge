# 🧹 Süpürge

**Windows için ücretsiz, açık kaynaklı ve ne sileceğini önceden gösteren disk temizleme uygulaması.**
Reklam yok, veri toplama yok, internete bağlanan kod yok.

[English](README.en.md) · [İndir](../../releases/latest) · [Sorun bildir](../../issues)

![Süpürge ana sayfası](docs/ana-sayfa.png)

## Neden bir temizleyici daha?

Birçok temizleyici büyük bir sayı gösterir ve tek düğmeyle sildirir. Süpürge ise
bulduklarını ikiye ayırır: güvenle silinebilecekler ve sizin karar vermeniz gerekenler.
İkinci gruptan hiçbir şey seçili gelmez.

## Neler yapar?

| Bölüm | Ne yapar? |
|---|---|
| **C temizliği** | Geçici dosyalar, tarayıcı ve uygulama önbellekleri, hata raporları. Her kategorinin dosyalarını silmeden önce görebilirsiniz |
| **Büyük dosyalar** | Büyük dosyaları bulur, başka sürücüye taşır ya da çöpe atar. Bir programa ait görünenleri işaretler |
| **Kopya dosyalar** | Ada değil içeriğe bakar. Her gruptan en az bir dosya kalır |
| **Dizin taşıma** | Klasörü başka diske taşır, eski yerine bağlantı bırakır. Geri alınabilir |
| **Hızlandır** | Windows ile başlayan programları açar ya da kapatır |
| **Bozuk kısayollar** | Hedefi artık olmayan kısayolları listeler |
| **Optimizasyon** | Windows'un kendi bakım araçlarına kısa yol, hazırda bekletme ayarı |
| **Uygulama kaldır** | Programların kendi kaldırma aracını başlatır. Visual C++, .NET ve sürücü gibi gereksinimleri varsayılan olarak gizler |

<details>
<summary>Diğer ekran görüntüleri (örnek verilerle)</summary>

![C temizliği](docs/c-temizligi.png)
![Büyük dosyalar](docs/buyuk-dosyalar.png)
![Kopya dosyalar](docs/kopya-dosyalar.png)

</details>

## Kurulum

### Hazır program

1. [Son sürümden](../../releases/latest) `Supurge.exe` dosyasını indirin.
2. Çift tıklayın. Kurulum gerekmez.

Program dijital olarak imzalı değildir, bu yüzden Windows SmartScreen uyarı gösterebilir.
İndirdiğiniz dosyayı yanındaki `.sha256` özetiyle karşılaştırabilir ya da kaynak koddan çalıştırabilirsiniz.

### Kaynak koddan

Python 3.10 veya üzeri gerekir.

```
git clone https://github.com/cinane/supurge.git
cd supurge
pip install -r requirements.txt
python main.py
```

Ya da `baslat.bat` dosyasına çift tıklayın. Kendi `.exe` dosyanızı üretmek için `exe_yap.bat` çalıştırın.

## Silmeden önce bilin

- **C temizliği kalıcı siler.** Bu dosyalar Geri Dönüşüm Kutusu'na gitmez.
- **Büyük dosya, kopya ve kısayollar Geri Dönüşüm Kutusu'na gider.** Yer, kutuyu boşaltınca açılır.
- Yönetici izni isteyen kategoriler, uygulama yönetici olarak başlatılana kadar kapalıdır.

## Güvenlik önlemleri

- Yalnızca kodda tek tek yazılı klasörler temizlenir ([listesi](core.py), `categories()`).
- Son 24 saatte oluşan ya da değişen geçici dosyalara dokunulmaz.
- Klasör bağlantılarının (junction, symlink) içine girilmez.
- Yalnızca bulutta duran OneDrive dosyaları atlanır, indirilmez.
- Kopya silinmeden önce, geride değişmemiş bir kopya kaldığı yeniden kontrol edilir.
- Taşımada önce kopyalanır ve dosya listesi ile boyutlar doğrulanır, asıl klasör en son silinir. Hata olursa işlem geri alınır.
- Sistem, program, AppData ve OneDrive klasörleri taşınamaz.

## Bilerek yapmadıkları

- **Kayıt defteri "temizliği":** kazancı yok denecek kadar az, riski gerçek. Uygulama kayıt defterinde yalnızca açılış programlarının aç/kapat ayarını değiştirir.
- **"RAM hızlandırma":** belleği zorla boşaltmak bilgisayarı genelde yavaşlatır.
- **Sanal bellek ve sistem geri yükleme noktalarını silme.**

## Katkı

Hata bildirimi, öneri ve kod katkısı memnuniyetle karşılanır. Arayüz şu an yalnızca Türkçe;
çeviri desteği iyi bir ilk katkı olur.

- `core.py`: tarama, silme ve taşıma motoru
- `main.py`: arayüz (PySide6)
- `tests/`: sahte bir kullanıcı klasöründe çalışan testler

```
python -m unittest discover -s tests -v
```

Testler her değişiklikte GitHub üzerinde gerçek bir Windows ortamında da çalışır.
Yeni bir temizlik kategorisi önerirken klasörün neden güvenle silinebileceğini de yazın.

## Lisans

[MIT](LICENSE). Garanti verilmez; önemli dosyalarınızın yedeğini tutun.

cinane tarafından, Claude ile birlikte geliştirildi.
