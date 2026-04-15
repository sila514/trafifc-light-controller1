#!/usr/bin/env python3
"""
=============================================================================
GÖMÜLÜ YAZILIM PROJESİ: Trafik Işığı Kontrol Sistemi (State Machine)
=============================================================================

Bu proje, gömülü sistemlerde yaygın olarak kullanılan Sonlu Durum Makinesi
(Finite State Machine - FSM) tasarım desenini kullanarak bir trafik ışığı
kontrol sistemini simüle eder.

Özellikler:
- State Machine (Sonlu Durum Makinesi) mimarisi
- Zamanlayıcı (Timer) tabanlı durum geçişleri
- Yaya butonu kesme (interrupt) simülasyonu
- Gece modu (sarı yanıp sönen)
- Acil durum modu (tüm kırmızı)
- Gerçek zamanlı terminal görselleştirmesi
- Loglama sistemi

Gömülü Yazılım Kavramları:
- FSM (Finite State Machine): Sistemin belirli durumlar arasında geçiş yapması
- Timer/Interrupt: Zamanlayıcı ve kesme mekanizmaları
- GPIO simülasyonu: Donanım pinlerinin yazılımla kontrolü
- Debouncing: Buton sinyali filtreleme
- Watchdog Timer: Sistem sağlık kontrolü

Yazar: Lovable AI
Tarih: 2026-04-14
=============================================================================
"""

import time
import threading
import os
import sys
from enum import Enum, auto
from datetime import datetime
from typing import Callable, Optional


# =============================================================================
# BÖLÜM 1: SABITLER VE YAPILANDIRMA
# =============================================================================
# Gömülü sistemlerde tüm sabitler genellikle başta tanımlanır.
# Bu, donanım yapılandırmasını kolayca değiştirmeyi sağlar.

class Config:
    """Sistem yapılandırma sabitleri - Gömülü sistemlerde #define benzeri"""
    
    # Durum süreleri (saniye) - Gerçek sistemde milisaniye olurdu
    GREEN_DURATION = 5       # Yeşil ışık süresi
    YELLOW_DURATION = 2      # Sarı ışık süresi
    RED_DURATION = 5         # Kırmızı ışık süresi
    PEDESTRIAN_DURATION = 4  # Yaya geçiş süresi
    
    # Gece modu
    NIGHT_FLASH_INTERVAL = 0.5  # Sarı yanıp sönme aralığı
    
    # Sistem
    TICK_INTERVAL = 0.1      # Ana döngü tick süresi (100ms)
    LOG_FILE = "traffic_log.txt"
    
    # Simülasyon hızı çarpanı (1.0 = gerçek zamanlı, 2.0 = 2x hızlı)
    SPEED_MULTIPLIER = 2.0


# =============================================================================
# BÖLÜM 2: DURUM TANIMLARI (State Definitions)
# =============================================================================
# FSM'deki her durum bir enum değeri ile temsil edilir.
# Bu, durum geçişlerini güvenli ve okunabilir kılar.

class TrafficState(Enum):
    """
    Trafik Işığı Durumları (States)
    
    Sonlu Durum Makinesi'ndeki her durum, sistemin o anki davranışını belirler.
    Geçişler (transitions) belirli koşullar sağlandığında gerçekleşir.
    
    Durum Diyagramı:
    
        ┌──────────┐     süre doldu     ┌──────────┐
        │  YEŞİL   │ ──────────────►   │   SARI   │
        └──────────┘                    └──────────┘
             ▲                               │
             │                          süre doldu
        süre doldu                           │
             │                               ▼
        ┌──────────┐                    ┌──────────┐
        │YAYA_GEÇIŞ│ ◄── buton ──────  │  KIRMIZI │
        └──────────┘                    └──────────┘
    """
    GREEN = auto()           # Yeşil - Araçlar geçebilir
    YELLOW = auto()          # Sarı - Yavaşla/Dur uyarısı
    RED = auto()             # Kırmızı - Dur
    PEDESTRIAN = auto()      # Yaya geçişi aktif
    NIGHT_MODE = auto()      # Gece modu - Sarı yanıp söner
    EMERGENCY = auto()       # Acil durum - Tüm kırmızı


class LightColor(Enum):
    """GPIO pin durumlarını temsil eden ışık renkleri"""
    OFF = 0
    RED = 1
    YELLOW = 2
    GREEN = 3


# =============================================================================
# BÖLÜM 3: GPIO SİMÜLASYONU
# =============================================================================
# Gerçek gömülü sistemde bu sınıf donanım registerlarına erişir.
# Burada terminal çıktısı ile simüle ediyoruz.

class GPIOSimulator:
    """
    GPIO (General Purpose Input/Output) Simülatörü
    
    Gömülü sistemlerde GPIO pinleri, mikrodenetleyicinin dış dünya ile
    iletişim kurmasını sağlar. LED'ler, butonlar, sensörler bu pinlere bağlanır.
    
    Gerçek donanımda:
    - GPIO_SetPin(PIN_RED, HIGH)   -> Kırmızı LED yanar
    - GPIO_ReadPin(PIN_BUTTON)     -> Buton durumunu okur
    """
    
    def __init__(self):
        # Pin durumları (0: LOW/Kapalı, 1: HIGH/Açık)
        self._pins = {
            'RED_LED': False,
            'YELLOW_LED': False,
            'GREEN_LED': False,
            'PEDESTRIAN_LED': False,
            'BUZZER': False,
        }
        # Giriş pinleri
        self._inputs = {
            'PEDESTRIAN_BUTTON': False,
            'NIGHT_SENSOR': False,
            'EMERGENCY_INPUT': False,
        }
    
    def write_pin(self, pin: str, value: bool):
        """GPIO pinine değer yaz (OUTPUT) - Gerçekte register yazma"""
        if pin in self._pins:
            self._pins[pin] = value
    
    def read_pin(self, pin: str) -> bool:
        """GPIO pininden değer oku (INPUT) - Gerçekte register okuma"""
        if pin in self._inputs:
            return self._inputs[pin]
        return False
    
    def set_input(self, pin: str, value: bool):
        """Simülasyon: Giriş pini değerini ayarla (test amaçlı)"""
        if pin in self._inputs:
            self._inputs[pin] = value
    
    def set_lights(self, red: bool, yellow: bool, green: bool):
        """Trafik ışıklarını toplu ayarla"""
        self._pins['RED_LED'] = red
        self._pins['YELLOW_LED'] = yellow
        self._pins['GREEN_LED'] = green
    
    def all_off(self):
        """Tüm çıkışları kapat"""
        for pin in self._pins:
            self._pins[pin] = False
    
    def get_display(self) -> str:
        """Terminal için görsel çıktı oluştur"""
        r = "🔴" if self._pins['RED_LED'] else "⚫"
        y = "🟡" if self._pins['YELLOW_LED'] else "⚫"
        g = "🟢" if self._pins['GREEN_LED'] else "⚫"
        p = "🚶" if self._pins['PEDESTRIAN_LED'] else "  "
        
        return f"  [{r}]\n  [{y}]\n  [{g}]  {p}"


# =============================================================================
# BÖLÜM 4: ZAMANLAYICI (Timer)
# =============================================================================
# Gömülü sistemlerde donanım zamanlayıcıları kritik öneme sahiptir.
# Kesme (interrupt) mekanizması ile belirli aralıklarla işlem yapılır.

class SoftwareTimer:
    """
    Yazılım Zamanlayıcı - Donanım Timer Simülasyonu
    
    Gömülü sistemlerde Timer modülleri:
    - Belirli aralıklarla kesme (interrupt) üretir
    - PWM sinyali oluşturur
    - Olay zamanlaması yapar
    
    Bu sınıf, donanım timer'ını yazılımda simüle eder.
    """
    
    def __init__(self, duration: float, callback: Optional[Callable] = None):
        self._duration = duration / Config.SPEED_MULTIPLIER
        self._start_time = time.time()
        self._callback = callback
        self._expired = False
    
    def reset(self, new_duration: Optional[float] = None):
        """Timer'ı sıfırla ve yeniden başlat"""
        if new_duration is not None:
            self._duration = new_duration / Config.SPEED_MULTIPLIER
        self._start_time = time.time()
        self._expired = False
    
    def is_expired(self) -> bool:
        """Timer süresi doldu mu? (Polling yöntemi)"""
        if not self._expired and (time.time() - self._start_time) >= self._duration:
            self._expired = True
            if self._callback:
                self._callback()
        return self._expired
    
    def remaining(self) -> float:
        """Kalan süre (saniye)"""
        r = self._duration - (time.time() - self._start_time)
        return max(0, r * Config.SPEED_MULTIPLIER)
    
    def elapsed(self) -> float:
        """Geçen süre (saniye)"""
        return (time.time() - self._start_time) * Config.SPEED_MULTIPLIER


# =============================================================================
# BÖLÜM 5: LOGLAMA SİSTEMİ
# =============================================================================

class Logger:
    """Sistem olay kaydedici - Gömülü sistemlerde UART/Serial log benzeri"""
    
    def __init__(self, filename: str = Config.LOG_FILE):
        self._filename = filename
        self._entries = []
    
    def log(self, level: str, message: str):
        """Olay kaydet"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        entry = f"[{timestamp}] [{level:5s}] {message}"
        self._entries.append(entry)
    
    def info(self, message: str):
        self.log("INFO", message)
    
    def warn(self, message: str):
        self.log("WARN", message)
    
    def error(self, message: str):
        self.log("ERROR", message)
    
    def get_recent(self, count: int = 5) -> list:
        return self._entries[-count:]
    
    def save(self):
        """Logları dosyaya kaydet"""
        with open(self._filename, 'w', encoding='utf-8') as f:
            f.write("=== Trafik Işığı Kontrol Sistemi - Olay Günlüğü ===\n\n")
            for entry in self._entries:
                f.write(entry + "\n")


# =============================================================================
# BÖLÜM 6: ANA DURUM MAKİNESİ (Finite State Machine)
# =============================================================================
# Bu, projenin kalbidir. FSM, gömülü yazılımın en temel tasarım desenidir.

class TrafficLightFSM:
    """
    Trafik Işığı Sonlu Durum Makinesi (FSM)
    
    FSM Nedir?
    ----------
    Sonlu Durum Makinesi, bir sistemin sonlu sayıda durumdan birinde
    bulunabildiği ve belirli olaylar (events) ile durumlar arası geçiş
    yaptığı bir hesaplama modelidir.
    
    Gömülü sistemlerde FSM kullanım alanları:
    - Motor kontrol sistemleri
    - İletişim protokolleri (UART, SPI, I2C)
    - Kullanıcı arayüzü menüleri
    - Güç yönetimi
    - Trafik ışığı kontrolü (bu proje!)
    
    FSM Bileşenleri:
    1. Durumlar (States): GREEN, YELLOW, RED, PEDESTRIAN, NIGHT, EMERGENCY
    2. Olaylar (Events): Timer dolması, buton basılması, sensör verisi
    3. Geçişler (Transitions): Durum A → Olay → Durum B
    4. Eylemler (Actions): Geçiş sırasında yapılan işlemler (LED aç/kapat)
    """
    
    def __init__(self):
        self.gpio = GPIOSimulator()
        self.logger = Logger()
        self.timer = SoftwareTimer(Config.GREEN_DURATION)
        
        # Başlangıç durumu
        self._current_state = TrafficState.GREEN
        self._previous_state = None
        
        # Yaya butonu isteği (interrupt flag benzeri)
        self._pedestrian_request = False
        
        # Gece modu flash durumu
        self._flash_on = True
        
        # Durum sayacı (watchdog için)
        self._state_count = 0
        self._total_cycles = 0
        
        # Çalışma durumu
        self._running = False
        
        # Başlangıç durumunu uygula
        self._enter_state(TrafficState.GREEN)
        
        self.logger.info("Sistem başlatıldı - FSM hazır")
        self.logger.info(f"Başlangıç durumu: {self._current_state.name}")
    
    # ----- Durum Giriş Fonksiyonları (State Entry Actions) -----
    # Her duruma girildiğinde çalışan fonksiyonlar
    
    def _enter_state(self, new_state: TrafficState):
        """
        Durum geçiş fonksiyonu - FSM'in kalbi
        
        Gömülü sistemlerde bu fonksiyon:
        1. Eski durumdan çıkış eylemlerini yapar (exit actions)
        2. Yeni duruma giriş eylemlerini yapar (entry actions)
        3. Donanım registerlarını günceller
        """
        self._previous_state = self._current_state
        self._current_state = new_state
        self._state_count += 1
        
        self.logger.info(f"Durum geçişi: {self._previous_state.name} → {new_state.name}")
        
        # Her duruma özel giriş eylemleri
        state_entry_map = {
            TrafficState.GREEN: self._on_enter_green,
            TrafficState.YELLOW: self._on_enter_yellow,
            TrafficState.RED: self._on_enter_red,
            TrafficState.PEDESTRIAN: self._on_enter_pedestrian,
            TrafficState.NIGHT_MODE: self._on_enter_night,
            TrafficState.EMERGENCY: self._on_enter_emergency,
        }
        
        handler = state_entry_map.get(new_state)
        if handler:
            handler()
    
    def _on_enter_green(self):
        """YEŞİL duruma giriş: Araçlar geçebilir"""
        self.gpio.set_lights(red=False, yellow=False, green=True)
        self.timer.reset(Config.GREEN_DURATION)
    
    def _on_enter_yellow(self):
        """SARI duruma giriş: Yavaşla uyarısı"""
        self.gpio.set_lights(red=False, yellow=True, green=False)
        self.timer.reset(Config.YELLOW_DURATION)
    
    def _on_enter_red(self):
        """KIRMIZI duruma giriş: Araçlar durmalı"""
        self.gpio.set_lights(red=True, yellow=False, green=False)
        self.timer.reset(Config.RED_DURATION)
    
    def _on_enter_pedestrian(self):
        """YAYA GEÇİŞİ duruma giriş"""
        self.gpio.set_lights(red=True, yellow=False, green=False)
        self.gpio.write_pin('PEDESTRIAN_LED', True)
        self.gpio.write_pin('BUZZER', True)
        self.timer.reset(Config.PEDESTRIAN_DURATION)
        self._pedestrian_request = False
        self.logger.info("🚶 Yaya geçişi aktif - Buzzer açık")
    
    def _on_enter_night(self):
        """GECE MODU: Sarı yanıp söner"""
        self.gpio.all_off()
        self.timer.reset(Config.NIGHT_FLASH_INTERVAL)
        self.logger.info("🌙 Gece modu aktif")
    
    def _on_enter_emergency(self):
        """ACİL DURUM: Tüm yönler kırmızı"""
        self.gpio.set_lights(red=True, yellow=False, green=False)
        self.gpio.write_pin('BUZZER', True)
        self.logger.warn("🚨 ACİL DURUM - Tüm yönler KIRMIZI")
    
    # ----- Durum Güncelleme Fonksiyonları (State Update/Tick) -----
    
    def update(self):
        """
        Ana güncelleme fonksiyonu - Her tick'te çağrılır
        
        Gömülü sistemlerde bu, ana döngüdeki (main loop) veya
        timer interrupt'taki işlem fonksiyonuna karşılık gelir.
        
        while(1) {
            FSM_Update();    // Durum makinesini güncelle
            GPIO_Update();   // Donanımı güncelle
            WDT_Reset();     // Watchdog timer'ı sıfırla
        }
        """
        state_update_map = {
            TrafficState.GREEN: self._update_green,
            TrafficState.YELLOW: self._update_yellow,
            TrafficState.RED: self._update_red,
            TrafficState.PEDESTRIAN: self._update_pedestrian,
            TrafficState.NIGHT_MODE: self._update_night,
            TrafficState.EMERGENCY: self._update_emergency,
        }
        
        handler = state_update_map.get(self._current_state)
        if handler:
            handler()
    
    def _update_green(self):
        """YEŞİL durum güncelleme: Süre dolunca SARI'ya geç"""
        if self.timer.is_expired():
            self._enter_state(TrafficState.YELLOW)
    
    def _update_yellow(self):
        """SARI durum güncelleme: Süre dolunca KIRMIZI'ya geç"""
        if self.timer.is_expired():
            self._enter_state(TrafficState.RED)
    
    def _update_red(self):
        """KIRMIZI durum güncelleme: Yaya isteği varsa yaya geçişi, yoksa YEŞİL"""
        if self.timer.is_expired():
            if self._pedestrian_request:
                self._enter_state(TrafficState.PEDESTRIAN)
            else:
                self._total_cycles += 1
                self._enter_state(TrafficState.GREEN)
    
    def _update_pedestrian(self):
        """YAYA durum güncelleme: Süre dolunca YEŞİL'e geç"""
        if self.timer.is_expired():
            self.gpio.write_pin('PEDESTRIAN_LED', False)
            self.gpio.write_pin('BUZZER', False)
            self._total_cycles += 1
            self._enter_state(TrafficState.GREEN)
    
    def _update_night(self):
        """GECE MODU güncelleme: Sarı yanıp söner"""
        if self.timer.is_expired():
            self._flash_on = not self._flash_on
            self.gpio.write_pin('YELLOW_LED', self._flash_on)
            self.timer.reset(Config.NIGHT_FLASH_INTERVAL)
    
    def _update_emergency(self):
        """ACİL DURUM güncelleme: Manuel çıkış bekler"""
        pass  # Kullanıcı müdahalesi gerekir
    
    # ----- Dış Olaylar (External Events / Interrupts) -----
    
    def pedestrian_button_press(self):
        """
        Yaya butonu kesme işleyicisi (Interrupt Handler)
        
        Gömülü sistemlerde buton basımı genellikle bir donanım kesmesi
        (hardware interrupt) tetikler. ISR (Interrupt Service Routine)
        içinde bayrak (flag) set edilir ve ana döngüde işlenir.
        
        void EXTI0_IRQHandler(void) {  // STM32 kesme örneği
            pedestrian_flag = 1;
            EXTI->PR |= (1 << 0);      // Kesme bayrağını temizle
        }
        """
        if self._current_state in (TrafficState.GREEN, TrafficState.YELLOW, TrafficState.RED):
            self._pedestrian_request = True
            self.logger.info("🔘 Yaya butonu basıldı - İstek kaydedildi")
            return True
        else:
            self.logger.warn("Yaya butonu şu an geçersiz")
            return False
    
    def toggle_night_mode(self):
        """Gece modunu aç/kapat"""
        if self._current_state == TrafficState.NIGHT_MODE:
            self.logger.info("Gece modu kapatılıyor")
            self._enter_state(TrafficState.GREEN)
        else:
            self._enter_state(TrafficState.NIGHT_MODE)
    
    def toggle_emergency(self):
        """Acil durumu aç/kapat"""
        if self._current_state == TrafficState.EMERGENCY:
            self.logger.info("Acil durum kaldırılıyor")
            self.gpio.write_pin('BUZZER', False)
            self._enter_state(TrafficState.RED)
        else:
            self._enter_state(TrafficState.EMERGENCY)
    
    # ----- Durum Bilgisi -----
    
    @property
    def state(self) -> TrafficState:
        return self._current_state
    
    @property
    def state_name_tr(self) -> str:
        names = {
            TrafficState.GREEN: "🟢 YEŞİL - Geçiniz",
            TrafficState.YELLOW: "🟡 SARI - Yavaşlayın",
            TrafficState.RED: "🔴 KIRMIZI - Durun",
            TrafficState.PEDESTRIAN: "🚶 YAYA GEÇİŞİ",
            TrafficState.NIGHT_MODE: "🌙 GECE MODU",
            TrafficState.EMERGENCY: "🚨 ACİL DURUM",
        }
        return names.get(self._current_state, "Bilinmeyen")
    
    def get_status(self) -> dict:
        return {
            'state': self._current_state.name,
            'state_tr': self.state_name_tr,
            'remaining': f"{self.timer.remaining():.1f}s",
            'cycles': self._total_cycles,
            'pedestrian_waiting': self._pedestrian_request,
            'transitions': self._state_count,
        }


# =============================================================================
# BÖLÜM 7: TERMINAL ARAYÜZÜ
# =============================================================================

class TerminalUI:
    """Terminal tabanlı görsel arayüz"""
    
    @staticmethod
    def clear_screen():
        os.system('cls' if os.name == 'nt' else 'clear')
    
    @staticmethod
    def render(fsm: TrafficLightFSM):
        """Ana ekranı çiz"""
        status = fsm.get_status()
        logs = fsm.logger.get_recent(4)
        
        display = f"""
╔══════════════════════════════════════════════════════════╗
║        🚦 TRAFİK IŞIĞI KONTROL SİSTEMİ v1.0 🚦         ║
║           Gömülü Yazılım Simülasyonu (FSM)              ║
╠══════════════════════════════════════════════════════════╣
║                                                          ║
║   Durum: {status['state_tr']:<38s}     ║
║   Kalan Süre: {status['remaining']:<10s}                          ║
║   Döngü: {status['cycles']:<5d}  Geçiş: {status['transitions']:<5d}                ║
║   Yaya Bekliyor: {'EVET ⏳' if status['pedestrian_waiting'] else 'Hayır':<10s}                         ║
║                                                          ║
║   Trafik Işığı:                                          ║
{_indent_display(fsm.gpio.get_display())}
║                                                          ║
╠══════════════════════════════════════════════════════════╣
║  Komutlar:                                               ║
║  [P] Yaya Butonu   [N] Gece Modu   [E] Acil Durum       ║
║  [Q] Çıkış         [L] Logları Kaydet                    ║
╠══════════════════════════════════════════════════════════╣
║  Son Olaylar:                                            ║"""
        
        for log_entry in logs:
            # Kısalt
            short = log_entry[:56]
            display += f"\n║  {short:<56s}  ║"
        
        # Boş satırları doldur
        for _ in range(4 - len(logs)):
            display += f"\n║  {'':56s}  ║"
        
        display += "\n╚══════════════════════════════════════════════════════════╝"
        
        print(display)


def _indent_display(display: str) -> str:
    """GPIO görselini kutuya hizala"""
    lines = display.split('\n')
    result = ""
    for line in lines:
        result += f"║   {line:<55s}  ║\n"
    return result.rstrip('\n')


# =============================================================================
# BÖLÜM 8: ANA PROGRAM (Main Loop)
# =============================================================================

def run_simulation():
    """
    Ana simülasyon döngüsü
    
    Gömülü sistemlerdeki ana döngü yapısı:
    
    int main(void) {
        System_Init();       // Başlatma
        while(1) {           // Sonsuz döngü
            FSM_Update();    // Durum güncelle
            IO_Process();    // Giriş/Çıkış işle
            Display_Update();// Ekranı güncelle
            WDT_Reset();     // Watchdog sıfırla
        }
    }
    """
    print("\n🚦 Trafik Işığı Kontrol Sistemi Başlatılıyor...")
    print("=" * 50)
    
    fsm = TrafficLightFSM()
    
    # Klavye girişi için thread
    input_buffer = []
    stop_event = threading.Event()
    
    def input_thread():
        """Klavye girişi dinleyici (Interrupt simülasyonu)"""
        import select
        while not stop_event.is_set():
            try:
                if sys.stdin in select.select([sys.stdin], [], [], 0.1)[0]:
                    key = sys.stdin.readline().strip().upper()
                    if key:
                        input_buffer.append(key)
            except:
                # Windows veya select desteklenmeyen ortam
                try:
                    key = input().strip().upper()
                    if key:
                        input_buffer.append(key)
                except EOFError:
                    break
    
    # Input thread'i başlat
    input_t = threading.Thread(target=input_thread, daemon=True)
    input_t.start()
    
    try:
        while True:
            # 1. Ekranı temizle ve çiz
            TerminalUI.clear_screen()
            TerminalUI.render(fsm)
            
            # 2. Kullanıcı girişini kontrol et (Interrupt polling)
            while input_buffer:
                cmd = input_buffer.pop(0)
                
                if cmd == 'P':
                    fsm.pedestrian_button_press()
                elif cmd == 'N':
                    fsm.toggle_night_mode()
                elif cmd == 'E':
                    fsm.toggle_emergency()
                elif cmd == 'L':
                    fsm.logger.save()
                    fsm.logger.info(f"Loglar kaydedildi: {Config.LOG_FILE}")
                elif cmd == 'Q':
                    raise KeyboardInterrupt
            
            # 3. FSM güncelle (ana işlem)
            fsm.update()
            
            # 4. Tick bekle (CPU zamanı bırak)
            time.sleep(Config.TICK_INTERVAL)
            
    except KeyboardInterrupt:
        stop_event.set()
        fsm.logger.info("Sistem kapatılıyor...")
        fsm.logger.save()
        print("\n\n✅ Sistem güvenli şekilde kapatıldı.")
        print(f"📝 Loglar kaydedildi: {Config.LOG_FILE}")
        print(f"📊 Toplam döngü: {fsm._total_cycles}, Toplam geçiş: {fsm._state_count}")


def run_demo():
    """
    Etkileşimsiz demo modu - Otomatik simülasyon
    Terminale erişim olmayan ortamlarda çalışır.
    """
    print("\n🚦 TRAFİK IŞIĞI KONTROL SİSTEMİ - DEMO MODU")
    print("=" * 55)
    print("Bu demo, FSM durum geçişlerini otomatik olarak gösterir.\n")
    
    fsm = TrafficLightFSM()
    
    steps = [
        ("Başlangıç (YEŞİL)", None, Config.GREEN_DURATION),
        ("YEŞİL → SARI geçişi", None, Config.YELLOW_DURATION),
        ("SARI → KIRMIZI geçişi", None, Config.RED_DURATION),
        ("Yaya butonu basılıyor", "pedestrian", 0.5),
        ("KIRMIZI → YAYA GEÇİŞİ", None, Config.PEDESTRIAN_DURATION),
        ("YAYA → YEŞİL geçişi", None, 2),
        ("Gece modu aktif", "night", 3),
        ("Gece modu kapatılıyor", "night", 1),
        ("Acil durum aktif", "emergency", 3),
        ("Acil durum kaldırılıyor", "emergency", 2),
    ]
    
    for i, (desc, action, wait) in enumerate(steps):
        print(f"\n{'─' * 55}")
        print(f"  Adım {i+1}: {desc}")
        print(f"{'─' * 55}")
        
        if action == "pedestrian":
            fsm.pedestrian_button_press()
        elif action == "night":
            fsm.toggle_night_mode()
        elif action == "emergency":
            fsm.toggle_emergency()
        
        # Simülasyon çalıştır
        end_time = time.time() + (wait / Config.SPEED_MULTIPLIER)
        last_state = fsm.state
        
        while time.time() < end_time:
            fsm.update()
            if fsm.state != last_state:
                status = fsm.get_status()
                print(f"  ➤ {status['state_tr']}")
                print(fsm.gpio.get_display())
                last_state = fsm.state
            time.sleep(Config.TICK_INTERVAL)
        
        status = fsm.get_status()
        print(f"  Durum: {status['state_tr']}")
        print(fsm.gpio.get_display())
    
    # Logları kaydet
    fsm.logger.save()
    
    print(f"\n{'=' * 55}")
    print("✅ Demo tamamlandı!")
    print(f"📊 Toplam durum geçişi: {fsm._state_count}")
    print(f"📝 Loglar kaydedildi: {Config.LOG_FILE}")
    print(f"{'=' * 55}")


# =============================================================================
# BÖLÜM 9: PROGRAM GİRİŞ NOKTASI
# =============================================================================

if __name__ == "__main__":
    print("╔══════════════════════════════════════════╗")
    print("║  🚦 Trafik Işığı Kontrol Sistemi        ║")
    print("║  Gömülü Yazılım Simülasyonu (FSM)       ║")
    print("╠══════════════════════════════════════════╣")
    print("║  [1] Etkileşimli Mod (Terminal)          ║")
    print("║  [2] Demo Modu (Otomatik)                ║")
    print("╚══════════════════════════════════════════╝")
    
    try:
        choice = input("\nSeçiminiz (1/2): ").strip()
    except EOFError:
        choice = "2"
    
    if choice == "1":
        run_simulation()
    else:
        run_demo()
