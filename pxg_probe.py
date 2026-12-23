
from pathlib import Path
import struct

SPR = Path(
    r"C:\Users\iago_\AppData\Local\Programs\PokeXGames"
    r"\assets\things\things14.spr"
)

BEFORE = Path(
    r"C:\Users\iago_\AppData\Local\Programs\PokeXGames"
    r"\Saidas\pxg_sprite_correlate"
    r"\sprite_000001_id_145360_before.bin"
)

# Offset encontrado no KIDX para o sprite 145360.
KIDX_OFFSET = 20490537

def find_all(data, pattern):
    positions = []
    start = 0

    while True:
        pos = data.find(pattern, start)
        if pos < 0:
            break

        positions.append(pos)
        start = pos + 1

    return positions

def main():
    if not SPR.exists():
        print("[ERRO] SPR nao encontrado:", SPR)
        return

    if not BEFORE.exists():
        print("[ERRO] BEFORE nao encontrado:", BEFORE)
        return

    data = SPR.read_bytes()
    encrypted = BEFORE.read_bytes()

    print("=" * 65)
    print("SPRITE 145360 - LOCALIZACAO NO ARQUIVO")
    print("=" * 65)
    print("Arquivo:", SPR)
    print("Tamanho SPR:", len(data))
    print("Tamanho payload:", len(encrypted))
    print("Offset KIDX:", KIDX_OFFSET)
    print("Offset KIDX hex:", hex(KIDX_OFFSET))

    print("\n[1] Procurando payload completo...")
    positions = find_all(data, encrypted)

    if positions:
        for pos in positions:
            print("[ENCONTRADO] Offset:", pos, hex(pos))
            print("Bytes anteriores:", data[max(0, pos - 16):pos].hex(" "))
            print("Bytes posteriores:", data[pos + len(encrypted):pos + len(encrypted) + 16].hex(" "))
    else:
        print("[NAO ENCONTRADO] Payload completo nao aparece diretamente.")

    print("\n[2] Verificando KIDX offset...")
    start = max(0, KIDX_OFFSET - 32)
    end = min(len(data), KIDX_OFFSET + 64)

    print("Regiao:", start, "-", end)
    print(data[start:end].hex(" "))

    print("\n[3] Procurando os primeiros 16 bytes...")
    prefix = encrypted[:16]
    prefix_positions = find_all(data, prefix)

    if prefix_positions:
        for pos in prefix_positions:
            print("[PREFIXO] Offset:", pos, hex(pos))
    else:
        print("[PREFIXO] Nenhuma ocorrencia encontrada.")

    print("\n[4] Interpretando possivel cabecalho no offset KIDX...")
    if KIDX_OFFSET + 12 <= len(data):
        raw = data[KIDX_OFFSET:KIDX_OFFSET + 12]
        print("12 bytes:", raw.hex(" "))
        print("u16:", struct.unpack("<HH", raw[:4]))
        print("u32:", struct.unpack("<I", raw[4:8])[0])

    print("\nFim da analise.")

if __name__ == "__main__":
    main()
