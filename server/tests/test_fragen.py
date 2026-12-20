"""Frage des Tages: gemischt, abwechselnd nach Abschnitten, ohne Wiederholung."""

import datetime as dt
from pathlib import Path

from smb_server.fragen import Frage, frage_des_tages, lade_fragen

TAG = dt.date(2026, 12, 20)


def _reihe(fragen, tag=TAG):
    return [frage_des_tages(fragen, tag, n) for n in range(len(fragen))]


def _fragen(**abschnitte):
    return [Frage(f"{a}{i}", f"{a} {i}?", a, False) for a, n in abschnitte.items() for i in range(n)]


def test_jede_frage_einmal_und_abschnitte_wechseln():
    fragen = _fragen(Kindheit=8, Schule=8, Beruf=8)
    reihe = _reihe(fragen)
    assert sorted(f.id for f in reihe) == sorted(f.id for f in fragen)
    assert all(a.abschnitt != b.abschnitt for a, b in zip(reihe, reihe[1:]))
    # Nach der letzten geht es von vorn los
    assert frage_des_tages(fragen, TAG, len(fragen)) == reihe[0]


def test_am_selben_tag_gleich_am_naechsten_anders():
    fragen = _fragen(Kindheit=8, Schule=8, Beruf=8)
    assert _reihe(fragen) == _reihe(fragen)
    assert _reihe(fragen) != _reihe(fragen, TAG + dt.timedelta(days=1))


def test_vorstellung_zuerst_und_danach_keine_ausgelassen():
    vorab = Frage("v", "Stell dich vor.", "Über mich", True)
    reihe = _reihe(_fragen(Kindheit=3, Schule=3) + [vorab])
    assert reihe[0] == vorab and len({f.id for f in reihe}) == 7


def test_keine_offene_frage():
    assert frage_des_tages([], TAG) is None


def test_mitgelieferter_katalog_beginnt_abwechslungsreich():
    fragen = lade_fragen(Path(__file__).parents[2] / "fragen")
    rest = [f for f in fragen if not f.zuerst]
    n = len({f.abschnitt for f in rest})
    assert len({f.abschnitt for f in _reihe(rest)[:n]}) == n
