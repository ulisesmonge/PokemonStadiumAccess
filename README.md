# Pokémon Stadium Access

Capa de accesibilidad para *Pokémon Stadium* (N64, USA) que envía el contenido
del juego a lectores de pantalla (NVDA, JAWS, SAPI) en tiempo real.

## Arquitectura

Un solo proceso de Python:

- **`memory_reader.py`** se conecta al proceso de Project64 con `pymem`,
  localiza la RDRAM del N64 dentro de su memoria, y expone primitivos
  para leer bytes, enteros, etc.
- **`screen_reader.py`** envía texto al lector de pantalla activo vía
  `accessible_output2` (auto-detecta NVDA, JAWS, SAPI). Cae a consola si
  no hay lector.
- **`main.py`** orquesta el ciclo: conectar, leer estado, hablar.
- **`config.py`** mantiene constantes y direcciones de memoria conocidas.

## Requisitos

- **Project64 Debug Edition** (recomendado) o Project64 release. La Debug
  Edition trae Cheat Search, Memory Viewer y breakpoints, indispensables
  para descubrir direcciones nuevas. UI accesible con NVDA.
- **Python 3.10+** en Windows.
- **NVDA**, **JAWS** o **SAPI** activo (opcional).

## Configuración previa de Project64

Para que la dirección de RDRAM sea fija y la conexión sea instantánea,
edita `Project64.cfg` y añade en la sección `[default]`:

```
Fixed Rdram Address=536870912
```

Esto deja la RDRAM en `0x20000000` dentro del proceso. Si no lo configuras,
`MemoryReader` recurre a un escaneo automático (más lento pero funciona).

## Instalación

```powershell
pip install -r requirements.txt
```

## Uso

1. Abre Project64 y carga la ROM de *Pokémon Stadium* (USA).
2. Lanza el script (como administrador, requerido para leer memoria
   de otros procesos):
   ```powershell
   python main.py
   ```
3. NVDA debería decir: *"Conectado a Project 64. ROM detectada: POKEMON STADIUM"*.

## Estado

Hito actual: **conexión y detección de ROM**. Los siguientes hitos —
detección de pantalla actual, cursor del menú principal, lectura de texto
en pantalla — se construyen sobre la misma base, descubriendo direcciones
con el debugger de Project64 Debug Edition.
