# Protocolo Bluetooth de los estabilizadores Aochuan (app ACPLAY 1.6.6)

Obtenido descompilando `com.aochuan.acplay` 1.6.6, con fines de interoperabilidad con un dispositivo propio.

## Identificación del modelo

La app reconoce el modelo por el **nombre Bluetooth**. El Smart XE es el modelo interno `64`.
Dentro del grupo de modelos 2/4/8/16/64 (S1, S2, X, X Pro, XE...), el XE comparte el manejo de botones y rueda.

La app admite dos "familias" de firmware y decide cuál usar según el servicio GATT que encuentra:

| Familia (nombre interno) | Servicio | Escritura (app → estabilizador) | Notificación (estabilizador → app) | Descriptor CCCD |
|---|---|---|---|---|
| 1. "Wenbang" (文邦智能) | `0000ffe0-…` | `0000ffe1-…` | `0000ffe2-…` | `2902` |
| 2. "Yangguo" (央果) | `0000ffd0-…` | `0000ffd1-…` | `0000ffd2-…` | `3002` y `2902` |

(UUID base: `-0000-1000-8000-00805f9b34fb`)

## Familia 1: Wenbang (`FFE0`)

### Trama

```
55 | dst | src | func | len | len | payload[len] | chk
```
- `0x55`: cabecera fija.
- `dst`/`src`: la app suele enviar `02 0B` (también `02 0C` y `04 0B`/`04 0C`).
- `len` va **dos veces**.
- `chk` = suma de los bytes 1 … n-2 (todo menos la cabecera y el propio chk), módulo 256.
- Largo total = `len + 7`.

### Eventos que envía el estabilizador

| func | Significado | Payload |
|---|---|---|
| `0x84` | Botón | `[6]` = id del botón, `[7]` = estado (1 = clic, 2 = doble clic, 3 = triple clic, 6 = pulsación larga) |
| `0x86` | Rueda / zoom | `[6]` = 0 → **enfoque**, 1 → **zoom**; `[7]` = `0xFD` → un sentido (acercar), `0x00` → parar, otro valor → sentido contrario |
| `0x81` | Batería | |
| `0x51` | Estado del sistema | modo de seguimiento, etc. |
| `0x00`/`0x01` | ACK / NACK | |

En los modelos del grupo del XE, la app hace esto con los botones:
- id **3**, estado 1 → disparar (foto, o iniciar/detener video); estado 2 → cambiar de cámara.
- id **4**, estado 1 → disparar; estado 2 → acción de seguimiento; estado 3 → cambiar de cámara.
- id **2**, estado 2 → cambiar de cámara; estado 6 (largo) → alterna una opción del menú.

### Comandos útiles (app → estabilizador)

| func | Acción | Payload | Ejemplo completo |
|---|---|---|---|
| `0x51` | Consultar estado | — | `55 02 0B 51 00 00 5E` |
| `0x30` | Recentrar | `00` | `55 02 0B 30 01 01 00 3F` |
| `0x25` | Horizontal/vertical | `00` / `01` | `55 02 0B 25 01 01 00 34` |
| `0x61` | Modo del estabilizador | `00 m 00 00 00 00` (dst/src `02 0C`) | |
| `0x23` | Seguimiento centrado (x, y en ±1000, LE) | `xx xx yy yy v` | |
| `0x50` | Versión de firmware | — | |

## Familia 2: Yangguo (`FFD0`)

### Trama

```
A5 5A | tipo | dir | func_hi func_lo | len_hi len_lo | payload | sum_hi sum_lo
```
- `tipo` normalmente `03`; `dir` `01` (o `04`).
- La suma es de **solo el payload**, en 16 bits big-endian.

### Funciones

| func | Significado |
|---|---|
| `0x401A` | Botón foto/video |
| `0x401B` | Cambiar de cámara |
| `0x4026` | Seguimiento centrado |
| `0x4005` | Recentrar |
| `0x400C` | Rueda: `payload[0]` = 0 enfoque / 1 zoom, `payload[1]` con signo (<0 un sentido, 0 parar) |
| `0x800F` | Estado del sistema (consulta: payload `00`) |
| `0x8018` | Batería |
| `0x400B` | Modo |

Ejemplo de consulta de estado: `A5 5A 03 01 80 0F 00 01 00 00 00`.
