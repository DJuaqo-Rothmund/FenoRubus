"""Dictado en vivo: el texto del reconocedor del teléfono, listo para la planilla."""
import voice


def test_normalize_live_codes_and_decimals():
    t = voice.normalize_live("te 3 erre 2 largo 12.5 cañas 8 T 0 R 1 calibre 18 coma 5 te cero erre dos 7")
    assert t == "T3R2 largo 12,5 cañas 8 T0R1 calibre 18,5 T0R2 7"
    assert [n[2] for n in voice.numbers(t)] == ["12,5", "8", "18,5", "7"]
    assert not voice.Live.available()            # en el PC no hay reconocedor del teléfono
