# Firmware Instrumentation Patterns

Copy-paste snippets that make serial output **diagnosable by the capture tools**. Keep the
tag format `[TAG] key=value` — `serial_capture.py` recognises `[BOOT]` (boot-loop detection)
and `[ERR]/[ERROR]/[FATAL]/[FAIL]` (reported as warnings). Use a unique, greppable success
marker (e.g. `[READY]`) so a run can be verified with `--until "\[READY\]"`.

## Contents
1. Boot banner + reset reason
2. Leveled debug macros (compile-time removable)
3. Checkpoints to locate hangs
4. Memory monitoring (ESP and AVR)
5. I2C scanner
6. Serial command shell for `--send`
7. Non-blocking timing and watchdog-safe loops
8. ISR rules

---

## 1. Boot banner + reset reason (first lines of `setup()`)

```cpp
void setup() {
  Serial.begin(115200);
#if defined(ARDUINO_USB_CDC_ON_BOOT) || defined(USBCON) || defined(ARDUINO_ARCH_RP2040)
  while (!Serial && millis() < 3000) {}   // native USB: give the host time to open the port
#endif
  Serial.println();
  Serial.println(F("[BOOT] fw=" __DATE__ " " __TIME__));
#if defined(ESP32)
  Serial.printf("[BOOT] reset_reason=%d heap=%u\n", (int)esp_reset_reason(), ESP.getFreeHeap());
#elif defined(ESP8266)
  Serial.printf("[BOOT] reset_reason=%s heap=%u\n", ESP.getResetReason().c_str(), ESP.getFreeHeap());
#elif defined(__AVR__)
  Serial.print(F("[BOOT] MCUSR=0x")); Serial.println(MCUSR, HEX);  // bit2=BOR, bit3=WDT, bit1=EXT, bit0=PWR
  MCUSR = 0;
#endif
  // ... init ...
  Serial.println(F("[READY]"));
}
```
AVR caveat: Optiboot (Uno) clears `MCUSR` before the sketch runs, so it often reads 0 there.

`__DATE__ __TIME__` proves the board runs the **new** build — check it after every upload.
`esp_reset_reason()` values: 1 POWERON, 3 SW, 4 PANIC, 5 INT_WDT, 6 TASK_WDT, 7 WDT, 8 DEEPSLEEP, 9 BROWNOUT.

## 2. Leveled debug macros

```cpp
// debug.h
#pragma once
#ifndef DEBUG_LEVEL
#define DEBUG_LEVEL 3   // 0 off, 1 error, 2 warn, 3 info, 4 verbose  (override: build_flags = -DDEBUG_LEVEL=4)
#endif
#define _DLOG(lvl, tag, fmt, ...) do { if (DEBUG_LEVEL >= lvl) { \
    Serial.print('['); Serial.print(tag); Serial.print("] "); \
    char _b[128]; snprintf(_b, sizeof(_b), fmt, ##__VA_ARGS__); Serial.println(_b); } } while (0)
#define LOGE(tag, fmt, ...) _DLOG(1, "ERR", tag ": " fmt, ##__VA_ARGS__)
#define LOGW(tag, fmt, ...) _DLOG(2, "WARN", tag ": " fmt, ##__VA_ARGS__)
#define LOGI(tag, fmt, ...) _DLOG(3, tag, fmt, ##__VA_ARGS__)
#define LOGV(tag, fmt, ...) _DLOG(4, tag, fmt, ##__VA_ARGS__)
```
AVR: `snprintf` has no `%f` — print floats with `Serial.print(x, 2)` or `dtostrf`.
ESP32 core logs: `build_flags = -DCORE_DEBUG_LEVEL=5` shows Wi-Fi/I2C driver errors (`[E]`).

## 3. Checkpoints to locate a hang

```cpp
#define CP(n) do { Serial.print(F("[CP")); Serial.print(n); Serial.println(F("]")); Serial.flush(); } while (0)
CP(1); sensor.begin(); CP(2); wifiConnect(); CP(3);
```
`Serial.flush()` makes sure the line leaves before a crash. The last checkpoint printed brackets
the hang. Remove checkpoints after the fix (or keep them behind `DEBUG_LEVEL >= 4`).

## 4. Memory monitoring

```cpp
#if defined(ESP32)
  Serial.printf("[MEM] heap=%u min=%u maxblk=%u stack_hw=%u\n", ESP.getFreeHeap(),
      ESP.getMinFreeHeap(), ESP.getMaxAllocHeap(), uxTaskGetStackHighWaterMark(NULL));
#elif defined(ESP8266)
  Serial.printf("[MEM] heap=%u maxblk=%u frag=%u%%\n", ESP.getFreeHeap(),
      ESP.getMaxFreeBlockSize(), ESP.getHeapFragmentation());
#elif defined(__AVR__)
  extern int __heap_start, *__brkval; int v;
  int freeRam = (int)&v - (__brkval == 0 ? (int)&__heap_start : (int)__brkval);
  Serial.print(F("[MEM] free=")); Serial.println(freeRam);
#endif
```
Print every few seconds; a steadily falling value = leak; `maxblk` much smaller than `heap` =
fragmentation (usually `String` concatenation). AVR: < ~200 bytes free = trouble.

## 5. I2C scanner (temporary sketch or function)

```cpp
#include <Wire.h>
void i2cScan() {
  uint8_t found = 0;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    uint8_t e = Wire.endTransmission();
    if (e == 0) { Serial.print(F("[I2C] found 0x")); Serial.println(a, HEX); found++; }
    else if (e == 4) { Serial.print(F("[I2C] error at 0x")); Serial.println(a, HEX); }
  }
  Serial.print(F("[I2C] scan done, devices=")); Serial.println(found);
}
// ESP32: Wire.begin(SDA_PIN, SCL_PIN); before scanning if pins are non-default.
```
Capture with `--until "scan done"`.

## 6. Serial command shell (drive tests with `--send`)

```cpp
void handleCommand(const char* cmd) {
  if (!strcmp(cmd, "status"))      { Serial.println(F("[STATUS] ok")); }
  else if (!strcmp(cmd, "mem"))    { /* print [MEM] line */ }
  else if (!strcmp(cmd, "reboot")) { Serial.println(F("[INFO] rebooting")); delay(50);
#if defined(ESP32) || defined(ESP8266)
    ESP.restart();
#endif
  }
  else { Serial.print(F("[ERR] unknown cmd: ")); Serial.println(cmd); }
}
void pollSerial() {                       // call from loop(); non-blocking
  static char buf[48]; static uint8_t n = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') { buf[n] = 0; if (n) handleCommand(buf); n = 0; }
    else if (n < sizeof(buf) - 1) buf[n++] = c;
  }
}
```
Test: `serial_capture.py --send status --until "\[STATUS\]" --duration 5`.

## 7. Non-blocking timing, watchdog-safe loops

```cpp
uint32_t lastRead = 0;
void loop() {
  pollSerial();
  if (millis() - lastRead >= 2000) {   // unsigned subtraction: rollover-safe
    lastRead = millis();
    readSensors();
  }
}
```
- Never `while (!condition) {}` without a timeout and `yield()`/`delay(1)`.
- Network/I2C waits need explicit timeouts (`client.setTimeout`, `Wire.setTimeOut`).
- ESP32 tasks: `vTaskDelay(pdMS_TO_TICKS(10))` inside loops.

## 8. ISR rules

- ESP32/ESP8266: ISR functions `void IRAM_ATTR onEdge()`; no `Serial`, `delay`, `malloc`, or
  long work inside — set a `volatile` flag and handle it in `loop()`.
- Variables shared with an ISR: `volatile`; multi-byte reads on AVR wrapped in
  `noInterrupts(); copy = shared; interrupts();`.
- Use `attachInterrupt(digitalPinToInterrupt(pin), isr, FALLING)`, not a raw interrupt number.
