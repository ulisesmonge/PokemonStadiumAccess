# Pokémon Stadium Access

Capa de accesibilidad para *Pokémon Stadium* (N64, USA) que envía el contenido
del juego a lectores de pantalla (NVDA, JAWS, SAPI) en tiempo real.

## Arquitectura

```
┌─────────────────────┐   UDP 127.0.0.1:27800   ┌─────────────────────┐
│ BizHawk + Lua       │ ──────────────────────▶ │ Python daemon       │
│ lua/stadium_access  │  {"type":"...",...}     │ bridge/daemon.py    │
│  - lee RDRAM        │                         │  - escucha UDP      │
│  - detecta cambios  │                         │  - habla a NVDA vía │
│  - envía eventos    │                         │    accessible_      │
│                     │                         │    output2          │
└─────────────────────┘                         └─────────────────────┘
```

El Lua corre dentro de BizHawk y tiene acceso directo a la memoria del N64,
por lo que evita la fragilidad de leer la memoria del proceso del emulador.
El daemon Python es la única pieza que habla con el lector de pantalla.

## Requisitos

- **BizHawk** (release reciente) con el core N64 (Mupen64Plus o Ares).
- **Python 3.10+** en Windows.
- **NVDA, JAWS o SAPI** activo (opcional; sin lector se imprime a consola).

## Instalación

```powershell
pip install -r requirements.txt
```

## Uso

1. Abre BizHawk y carga la ROM de *Pokémon Stadium* (USA).
2. En otra terminal, lanza el daemon:
   ```powershell
   python -m bridge.daemon
   ```
3. En BizHawk: `Tools > Lua Console > Open Script` y selecciona
   `lua/stadium_access.lua`.
4. Si todo está bien, NVDA dirá "BizHawk bridge connected".

## Estado

Hito actual: **puente hello-world**. La detección de pantallas, cursores y
texto del juego se irá añadiendo a medida que se descubran las direcciones
de memoria correspondientes con el RAM Search de BizHawk.
