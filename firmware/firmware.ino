#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "board_config.h"

#if defined(TARGET_LOLIN_D32) || defined(TARGET_ESP32_C3) || defined(TARGET_ESP32_C6)
  #include <WiFi.h>
  #include <WiFiUdp.h>
  #include <ESPmDNS.h>
  #include <ArduinoJson.h>
#endif

#if defined(USE_OLED) && (USE_OLED == 1)
  Adafruit_SSD1306 oled(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);
#elif defined(USE_OLED) && (USE_OLED == 0)
  #include <SPI.h>
  #include <Adafruit_ST7789.h>
  Adafruit_ST7789 tft = Adafruit_ST7789(LCD_CS, LCD_DC, LCD_RST);
#endif

#ifndef DEFAULT_STYLE
  #define DEFAULT_STYLE "spotify"
#endif

#ifndef DEFAULT_THEME
  #define DEFAULT_THEME "classic"
#endif

#ifndef DEFAULT_MIRROR
  #define DEFAULT_MIRROR 0
#endif

#if defined(TARGET_UNO_R3)
static const char* const UNO_LINES[] = {
  "I want you",
  "to know",
  "that I'm",
  "never leavin'",
  "yeah u are",
  "my home <3"
};
static const uint8_t UNO_LINE_COUNT = sizeof(UNO_LINES) / sizeof(UNO_LINES[0]);
uint8_t unoIdx = 0;
unsigned long lastSwitchMs = 0;

void drawUnoText(const char* txt) {
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(2);
  oled.setTextWrap(true);
  oled.setCursor(4, 16);
  oled.print(txt);
  oled.display();
}
#endif

#if defined(TARGET_LOLIN_D32) || defined(TARGET_ESP32_C3) || defined(TARGET_ESP32_C6)
WiFiUDP udp;
char packetBuffer[512];
char currentTitle[64] = "";
char currentLine[256] = "Waiting...";
char currentStyle[24] = DEFAULT_STYLE;
char currentTheme[24] = DEFAULT_THEME;
bool mirrorVertical = (DEFAULT_MIRROR != 0);

int currentPage = 0;
int totalPages = 1;
unsigned long lastPageSwitchMs = 0;
const unsigned long PAGE_INTERVAL_MS = 2200;

static int wrapAllLines(const char* text, int maxCharsPerLine, char out[][64], int maxTotalLines) {
  if (!text || text[0] == '\0' || maxCharsPerLine <= 0 || maxTotalLines <= 0) {
    return 0;
  }
  int length = (int)strlen(text);
  int idx = 0;
  int lineNum = 0;

  while (idx < length && lineNum < maxTotalLines) {
    while (idx < length && text[idx] == ' ') {
      idx++;
    }
    if (idx >= length) {
      break;
    }

    int end = idx + maxCharsPerLine;
    if (end >= length) {
      end = length;
    } else {
      int lastSpace = -1;
      for (int i = idx; i <= end; i++) {
        if (text[i] == ' ') {
          lastSpace = i;
        }
      }
      if (lastSpace > idx) {
        end = lastSpace;
      }
    }

    int copyLen = end - idx;
    if (copyLen >= 64) {
      copyLen = 63;
    }
    memcpy(out[lineNum], text + idx, copyLen);
    out[lineNum][copyLen] = '\0';

    idx = end;
    lineNum++;
  }
  return lineNum;
}

static void printCenteredOnOled(const char* txt, int y, uint8_t textSize) {
  oled.setTextSize(textSize);
  int16_t x1, y1;
  uint16_t w, h;
  oled.getTextBounds(txt, 0, y, &x1, &y1, &w, &h);
  int x = ((int)OLED_WIDTH - (int)w) / 2;
  if (x < 0) x = 0;
  oled.setCursor(x, y);
  oled.print(txt);
}

#if defined(USE_OLED) && (USE_OLED == 0)
static uint16_t rgb565(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3);
}

static void printCenteredOnTft(const char* txt, int y, uint8_t textSize, uint16_t fg, uint16_t bg) {
  tft.setTextSize(textSize);
  tft.setTextColor(fg, bg);
  int16_t x1, y1;
  uint16_t w, h;
  tft.getTextBounds(txt, 0, y, &x1, &y1, &w, &h);
  int x = ((int)LCD_WIDTH - (int)w) / 2;
  if (x < 0) x = 0;
  tft.setCursor(x, y);
  tft.print(txt);
}
#endif

void renderEspScreen() {
  Serial.print("Style: ");
  Serial.print(currentStyle);
  Serial.print(" | Theme: ");
  Serial.print(currentTheme);
  Serial.print(" | Page: ");
  Serial.println(currentPage);

#if defined(USE_OLED) && (USE_OLED == 1)
  oled.setRotation(mirrorVertical ? 2 : 0);
  oled.clearDisplay();
  oled.setTextWrap(false);
  oled.setTextColor(SSD1306_WHITE);

  bool isSmall = (OLED_WIDTH <= 72);
  bool bigLayout = (strcmp(currentStyle, "spotify") == 0 || strcmp(currentStyle, "lyric_only") == 0);

  uint8_t txtSize = bigLayout ? (isSmall ? 1 : 2) : 1;
  int charW = (txtSize == 2) ? 12 : 6;
  int maxChars = max(4, ((int)OLED_WIDTH - 4) / charW);
  int stepY = (txtSize == 2) ? 18 : (isSmall ? 9 : 10);

  int topReserve = 0;
  if (!bigLayout && currentTitle[0] != '\0') {
    topReserve = (strcmp(currentStyle, "title_lyric") == 0) ? (stepY + 5) : (stepY + 2);
  }

  int availH = max(stepY, (int)OLED_HEIGHT - topReserve - 2);
  int linesPerPage = max(1, availH / stepY);

  char allLines[16][64];
  int totalLines = wrapAllLines(currentLine, maxChars, allLines, 16);
  if (totalLines <= 0) totalLines = 1;

  totalPages = (totalLines + linesPerPage - 1) / linesPerPage;
  if (currentPage >= totalPages) currentPage = totalPages - 1;
  if (currentPage < 0) currentPage = 0;

  int startLine = currentPage * linesPerPage;
  int endLine = min(totalLines, startLine + linesPerPage);
  int shownLines = endLine - startLine;

  if (!bigLayout && currentTitle[0] != '\0') {
    char shortTitle[32];
    strlcpy(shortTitle, currentTitle, min((int)sizeof(shortTitle), maxChars + 1));
    if (strcmp(currentStyle, "centered") == 0) {
      printCenteredOnOled(shortTitle, 1, 1);
    } else {
      oled.setTextSize(1);
      oled.setCursor(2, 1);
      oled.print(shortTitle);
      if (strcmp(currentStyle, "title_lyric") == 0) {
        oled.drawFastHLine(2, stepY + 1, OLED_WIDTH - 4, SSD1306_WHITE);
      }
    }
  }

  int yStart = topReserve + max(0, (availH - shownLines * stepY) / 2);
  bool centerText = (strcmp(currentStyle, "spotify") == 0 || strcmp(currentStyle, "centered") == 0);

  for (int i = startLine; i < endLine; i++) {
    int y = yStart + (i - startLine) * stepY;
    if (centerText) {
      printCenteredOnOled(allLines[i], y, txtSize);
    } else {
      oled.setTextSize(txtSize);
      oled.setCursor(2, y);
      oled.print(allLines[i]);
    }
  }

  oled.display();

#elif defined(USE_OLED) && (USE_OLED == 0)
  tft.setRotation(mirrorVertical ? 2 : 0);
  tft.setTextWrap(false);

  uint16_t bg = rgb565(0, 0, 0);
  uint16_t titleCol = rgb565(56, 189, 248);
  uint16_t lyricCol = rgb565(255, 255, 255);
  uint16_t lineCol  = rgb565(71, 85, 105);

  if (strcmp(currentTheme, "amber") == 0) {
    titleCol = rgb565(250, 204, 21);
    lyricCol = rgb565(251, 146, 60);
    lineCol  = rgb565(113, 63, 18);
  } else if (strcmp(currentTheme, "neon") == 0) {
    titleCol = rgb565(74, 222, 128);
    lyricCol = rgb565(232, 121, 249);
    lineCol  = rgb565(162, 28, 175);
  }

  tft.fillScreen(bg);

  int padX = 10;
  int padY = 10;
  bool bigLayout = (strcmp(currentStyle, "spotify") == 0 || strcmp(currentStyle, "lyric_only") == 0);
  uint8_t txtSize = 2;
  int charW = 12;
  int maxChars = max(6, ((int)LCD_WIDTH - 2 * padX) / charW);
  int stepY = 22;

  int topReserve = 0;
  if (!bigLayout && currentTitle[0] != '\0') {
    topReserve = (strcmp(currentStyle, "title_lyric") == 0) ? (stepY + 14) : (stepY + 8);
  }

  int availH = max(stepY, (int)LCD_HEIGHT - topReserve - 2 * padY);
  int linesPerPage = max(1, availH / stepY);

  char allLines[16][64];
  int totalLines = wrapAllLines(currentLine, maxChars, allLines, 16);
  if (totalLines <= 0) totalLines = 1;

  totalPages = (totalLines + linesPerPage - 1) / linesPerPage;
  if (currentPage >= totalPages) currentPage = totalPages - 1;
  if (currentPage < 0) currentPage = 0;

  int startLine = currentPage * linesPerPage;
  int endLine = min(totalLines, startLine + linesPerPage);
  int shownLines = endLine - startLine;

  if (!bigLayout && currentTitle[0] != '\0') {
    char shortTitle[32];
    strlcpy(shortTitle, currentTitle, min((int)sizeof(shortTitle), maxChars + 1));
    if (strcmp(currentStyle, "centered") == 0) {
      printCenteredOnTft(shortTitle, padY, 2, titleCol, bg);
    } else {
      tft.setTextSize(2);
      tft.setTextColor(titleCol, bg);
      tft.setCursor(padX, padY);
      tft.print(shortTitle);
      if (strcmp(currentStyle, "title_lyric") == 0) {
        tft.drawFastHLine(padX, padY + stepY + 2, (int)LCD_WIDTH - 2 * padX, lineCol);
      }
    }
  }

  int yStart = padY + topReserve + max(0, (availH - shownLines * stepY) / 2);
  bool centerText = (strcmp(currentStyle, "spotify") == 0 || strcmp(currentStyle, "centered") == 0);

  for (int i = startLine; i < endLine; i++) {
    int y = yStart + (i - startLine) * stepY;
    if (centerText) {
      printCenteredOnTft(allLines[i], y, txtSize, lyricCol, bg);
    } else {
      tft.setTextSize(txtSize);
      tft.setTextColor(lyricCol, bg);
      tft.setCursor(padX, y);
      tft.print(allLines[i]);
    }
  }
#endif
}
#endif

void setup() {
  Serial.begin(115200);

#if defined(USE_OLED) && (USE_OLED == 1)
  #if defined(I2C_SDA) && defined(I2C_SCL)
    Wire.begin(I2C_SDA, I2C_SCL);
  #else
    Wire.begin();
  #endif

  if (!oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    for (;;) {}
  }
  oled.clearDisplay();
  oled.display();
#elif defined(USE_OLED) && (USE_OLED == 0)
  pinMode(LCD_BL, OUTPUT);
  digitalWrite(LCD_BL, HIGH);
  SPI.begin(LCD_SCLK, -1, LCD_MOSI, LCD_CS);
  tft.init(LCD_WIDTH, LCD_HEIGHT);
  tft.setRotation(0);
#endif

#if defined(TARGET_UNO_R3)
  drawUnoText(UNO_LINES[0]);
  lastSwitchMs = millis();
#elif defined(TARGET_LOLIN_D32) || defined(TARGET_ESP32_C3) || defined(TARGET_ESP32_C6)
  snprintf(currentLine, sizeof(currentLine), "Connecting...");
  renderEspScreen();

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
  }

  if (MDNS.begin("lyrics-display")) {
  }
  udp.begin(UDP_PORT);

  String ipStr = WiFi.localIP().toString();
  Serial.print("IP: ");
  Serial.println(ipStr);
  snprintf(currentLine, sizeof(currentLine), "%s", ipStr.c_str());
  renderEspScreen();
  delay(2500);

  snprintf(currentLine, sizeof(currentLine), "Ready");
  renderEspScreen();
  lastPageSwitchMs = millis();
#endif
}

void loop() {
#if defined(TARGET_UNO_R3)
  if (millis() - lastSwitchMs >= 1500) {
    lastSwitchMs = millis();
    unoIdx = (unoIdx + 1) % UNO_LINE_COUNT;
    drawUnoText(UNO_LINES[unoIdx]);
  }
#elif defined(TARGET_LOLIN_D32) || defined(TARGET_ESP32_C3) || defined(TARGET_ESP32_C6)
  int packetSize = udp.parsePacket();
  if (packetSize > 0) {
    int len = udp.read(packetBuffer, sizeof(packetBuffer) - 1);
    if (len > 0) {
      packetBuffer[len] = '\0';
      StaticJsonDocument<512> doc;
      if (!deserializeJson(doc, packetBuffer)) {
        if (doc.containsKey("style")) {
          strlcpy(currentStyle, doc["style"] | DEFAULT_STYLE, sizeof(currentStyle));
        }
        if (doc.containsKey("theme")) {
          strlcpy(currentTheme, doc["theme"] | DEFAULT_THEME, sizeof(currentTheme));
        }
        if (doc.containsKey("mirror")) {
          mirrorVertical = ((int)(doc["mirror"] | DEFAULT_MIRROR) != 0);
        }
        if (doc.containsKey("title")) {
          strlcpy(currentTitle, doc["title"] | "", sizeof(currentTitle));
        }
        const char* incoming = doc["line"] | "";
        if (incoming[0] != '\0' && strcmp(incoming, currentLine) != 0) {
          size_t oldLen = strlen(currentLine);
          size_t newLen = strlen(incoming);
          bool isProgressiveExtension =
            (newLen > oldLen && oldLen > 0 && strncmp(incoming, currentLine, oldLen) == 0);

          strlcpy(currentLine, incoming, sizeof(currentLine));
          if (!isProgressiveExtension) {
            currentPage = 0;
            lastPageSwitchMs = millis();
          }
        }
        renderEspScreen();
      }
    }
  }

  if (currentPage < totalPages - 1 && (millis() - lastPageSwitchMs >= PAGE_INTERVAL_MS)) {
    lastPageSwitchMs = millis();
    currentPage++;
    renderEspScreen();
  }
#endif
}