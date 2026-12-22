<div align="center">

<img src="assets/icon.png" width="84" height="84" alt="Lyripts 2.0 logo" />

# Lyripts 2.0

**Компактная игровая утилита для Windows 10/11 в стиле Material Design 3 Expressive**  
Мгновенное переключение разрешения с фиксацией герцовки + нативный `SendInput` автокликер + игровые профили.

<p>
  <a href="https://github.com/Lobpua/Lyripts/releases/latest">
    <img src="https://img.shields.io/github/v/release/Lobpua/Lyripts?style=for-the-badge&color=6989FF&label=Release" alt="Latest Release" />
  </a>
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-1E1F27?style=for-the-badge&logo=windows11&logoColor=B7C4FF" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Win32_API-No_QRes.exe-065F46?style=for-the-badge" alt="Native Win32" />
  <img src="https://img.shields.io/badge/License-MIT-374475?style=for-the-badge" alt="MIT License" />
</p>

**[Скачать Lyripts.exe](https://github.com/Lobpua/Lyripts/releases/latest)** • [Возможности](#возможности) • [Скриншоты](#скриншоты) • [Сборка из исходников](#сборка-из-исходников)

</div>

---

## Что нового в 2.0

Полная переработка старой версии на PyQt5:
- **Ноль внешних бинарников** — `QRes.exe` полностью удалён, переключение идёт через нативный Win32 API (`EnumDisplayDevicesW`, `EnumDisplaySettingsW`, `ChangeDisplaySettingsExW`).
- **Material Design 3 Expressive** — компактное окно `720×560`, тёмные тональные поверхности, shape morphing на активных плитках, плавная работа на **Edge WebView2** (100% оффлайн, без CDN).
- **Все функции в одном месте** — пресеты разрешений, кастомные режимы с 10-секундным откатом, умный автокликер с защитой от самотриггера, авто-профили для игр, глобальные хоткеи и системный трей.

---

## Возможности

### Разрешение экрана
- Автоопределение всех активных мониторов (игнорирует отключённые и виртуальные адаптеры).
- **Фиксация максимальной герцовки (`Max Hz`)** — переключай на `1280×960` или `1440×1080`, оставаясь на своих **200 / 180 / 240+ Hz**.
- Фильтры по соотношению сторон: `Все` · `4:3` · `16:9` · `16:10` · `5:4`.
- **Закрепление избранных разрешений (`★`)** — клик по звёздочке или ПКМ по плитке закрепляет её вверху списка и добавляет в быстрое меню трея.
- Поддержка кастомных разрешений, сохранение своих пресетов (`+`), **безопасный 10-секундный откат**.
- Опция сохранения режима в реестр Windows (`CDS_UPDATEREGISTRY`).

### Автокликер
- Нативная эмуляция кликов через **Win32 `SendInput`**.
- Фильтрация `LLMHF_INJECTED` — привязка триггера к `Mouse 1–3` никогда не зацикливает сама себя.
- Любой триггер (`Mouse 1–5` или клавиша клавиатуры) с удобным захватом в 1 клик.
- Режимы **Удержание** и **Переключение**, кнопки `ЛКМ` / `ПКМ` / `СКМ`.
- Настройка скорости (`15–250 мс` с живым расчётом **CPS**) и **рандомизация ±15%**.
- Экстренная остановка в любой момент по **`F8`**.

### Профили игр, хоткеи и трей
- Авто-слежение за запущенными `.exe` через `CreateToolhelp32SnapshotW` (без `psutil`).
- Запустил `cs2.exe` — экран сам перешёл в `1280×960`, вышел — вернулся в Native.
- Глобальные хоткеи (`Ctrl+Alt+C` — кликер, `Ctrl+Alt+0` — Native, `Ctrl+Alt+1` — быстрый `4:3`).
- Сворачивание в системный трей с быстрым меню.

---

## Скриншоты

<p align="center">
  <img src="docs/screenshot-resolution.png" width="700" alt="Вкладка Разрешение" />
</p>

<p align="center">
  <img src="docs/screenshot-autoclicker.png" width="700" alt="Вкладка Автокликер" />
</p>

<p align="center">
  <img src="docs/screenshot-profiles.png" width="700" alt="Вкладка Профили" />
</p>

---

## Быстрый старт

1. Перейди в [последний релиз](https://github.com/Lobpua/Lyripts/releases/latest) и выбери подходящую сборку:
   - **`Lyripts.exe`** — один автономный файл, скачал и запустил.
   - **`Lyripts-portable.zip`** — папка (`--onedir`), меньше ложных срабатываний антивирусов.
   - **`SHA256SUMS.txt`** — контрольные суммы, собранные в GitHub Actions.
2. Запусти `Lyripts.exe` — установка не требуется. *(На Windows 11 WebView2 уже встроен в систему.)*
3. Настройки автоматически сохраняются в `%APPDATA%\Lyripts\config.json`.

> **Примечание:** GitHub Actions собирает все релизные файлы напрямую из открытого кода в этом репозитории и генерирует provenance-аттестацию. Предупреждение SmartScreen/Defender при первом запуске — стандартная реакция на неподписанные `.exe` от PyInstaller («Подробнее» → «Выполнить в любом случае»).

---

## Сборка из исходников

```bash
git clone https://github.com/Lobpua/Lyripts.git
cd Lyripts
pip install -r requirements.txt pyinstaller
python build.py --all
```

Готовые файлы появятся в `dist/` (`Lyripts.exe`, `Lyripts-portable.zip`, `SHA256SUMS.txt`).

---

## Структура проекта

```text
Lyripts/
├── main.py              # Точка входа (DPI-aware, WebView2 shell)
├── build.py             # Сборка single-file Lyripts.exe через PyInstaller
├── lyripts/
│   ├── config.py        # Настройки (%APPDATA%\Lyripts\config.json) и пресеты
│   ├── display.py       # Нативный Win32 API для мониторов и Hz
│   ├── clicker.py       # SendInput автокликер + F8 kill-switch
│   ├── profiles.py      # Авто-переключение по запущенным .exe
│   ├── hotkeys.py       # Глобальные горячие клавиши
│   ├── tray.py          # Системный трей (pystray)
│   └── api.py           # Мост Python ↔ JS для pywebview
├── ui/                  # 100% оффлайн MD3 Expressive интерфейс
│   ├── index.html
│   ├── styles.css
│   └── app.js
└── assets/              # Иконки icon.png / icon.ico
```

---

## Лицензия и кредиты

- **MIT License** — см. [LICENSE](LICENSE).
- *навайбкожено Lobpua, Gemini 4 Neon 99% работы взял на себя.*
