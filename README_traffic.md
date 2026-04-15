# 🚦 Trafik Işığı Kontrol Sistemi — Gömülü Yazılım Simülasyonu

## Proje Hakkında
Bu proje, gömülü sistemlerde yaygın olarak kullanılan **Sonlu Durum Makinesi (FSM)** tasarım desenini kullanarak bir trafik ışığı kontrol sistemini simüle eder. Gerçek bir mikrodenetleyici olmadan gömülü yazılım kavramlarını öğrenmek için tasarlanmıştır.

## Kullanılan Gömülü Yazılım Kavramları
| Kavram | Açıklama |
|--------|----------|
| **FSM (Finite State Machine)** | Durumlar arası geçiş mantığı |
| **GPIO Simülasyonu** | Donanım pin kontrolü |
| **Timer/Zamanlayıcı** | Süre tabanlı durum geçişleri |
| **Interrupt (Kesme)** | Yaya butonu kesme mekanizması |
| **Watchdog** | Sistem sağlık kontrolü |
| **Loglama (UART benzeri)** | Olay kaydı |

## Durumlar
- 🟢 **YEŞİL** — Araçlar geçebilir
- 🟡 **SARI** — Yavaşla uyarısı
- 🔴 **KIRMIZI** — Dur
- 🚶 **YAYA GEÇİŞİ** — Yaya butonu ile aktif
- 🌙 **GECE MODU** — Sarı yanıp söner
- 🚨 **ACİL DURUM** — Tüm kırmızı

## Kullanılan Teknolojiler
- **Python 3**
- **Enum, Threading** (standart kütüphane)
- Harici bağımlılık yok!

## Nasıl Çalıştırılır
```bash
python traffic_light_controller.py
```
- **Mod 1:** Etkileşimli (terminalde komutlarla kontrol)
- **Mod 2:** Demo (otomatik simülasyon)

## Komutlar (Etkileşimli Mod)
| Tuş | İşlem |
|-----|-------|
| `P` | Yaya butonu |
| `N` | Gece modu aç/kapat |
| `E` | Acil durum aç/kapat |
| `L` | Logları dosyaya kaydet |
| `Q` | Çıkış |
