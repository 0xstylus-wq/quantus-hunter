#!/usr/bin/env python3
"""Regresión de lab.diagnose.calmar_interval y _path_metrics."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab.diagnose import calmar_interval, _path_metrics


def test_path_metrics_basic():
    # Curva con subida, caída conocida y recuperación.
    rets = [0.01]*50 + [-0.10] + [0.01]*49
    cagr, dd = _path_metrics(rets)
    assert cagr is not None and dd is not None
    # eq final ~ 1.01^50 * 0.90 * 1.01^49; dd al menos ~9% desde el pico antes de la caída.
    assert dd > 0.08, f'dd esperado >8%, obtenido {dd:.4f}'
    print('[OK] _path_metrics: cagr=%.4f dd=%.4f' % (cagr, dd))


def test_identical_series_zero_excess():
    book = [dict(date=f'd{i}', ret=0.001) for i in range(300)]
    res = calmar_interval(book, book, draws=200, block=21)
    lo, hi = res['calmar_ci']
    assert abs(lo) < 1e-9 and abs(hi) < 1e-9, f'exceso no cero: {lo}, {hi}'
    dlo, dhi = res['dd_reduction_ci']
    assert abs(dlo) < 1e-9 and abs(dhi) < 1e-9, f'reducción dd no cero: {dlo}, {dhi}'
    print('[OK] series idénticas -> exceso Calmar y dd reduction exactamente cero')


def test_worse_series_negative():
    import random
    rng = random.Random(7)
    book_b = [dict(date=f'd{i}', ret=0.0005) for i in range(400)]  # drift plano, sin dd real
    book_a = []
    for i in range(400):
        r = rng.gauss(0.0003, 0.025)  # A muy volátil -> dd grande
        book_a.append(dict(date=f'd{i}', ret=r))
    res = calmar_interval(book_a, book_b, draws=300, block=21)
    dlo, dhi = res['dd_reduction_ci']
    # A tiene más dd que B -> reducción (B-A) debería ser negativa en la mayoría de draws.
    assert dhi < 0 or dlo < 0, f'se esperaba reducción dd negativa, CI={dlo},{dhi}'
    print('[OK] serie peor -> dd reduction CI [%+.3f, %+.3f]' % (dlo, dhi))


def test_calendar_mismatch_raises():
    a = [dict(date=f'd{i}', ret=0.001) for i in range(100)]
    b = [dict(date=f'e{i}', ret=0.001) for i in range(100)]  # fechas distintas
    try:
        calmar_interval(a, b, draws=50, block=21)
        assert False, 'debería haber lanzado ValueError'
    except ValueError as e:
        assert 'sesiones' in str(e).lower() or 'mismas' in str(e).lower()
        print('[OK] calendario distinto -> ValueError:', e)


def test_short_window_raises():
    a = [dict(date=f'd{i}', ret=0.001) for i in range(30)]  # < 2*block
    try:
        calmar_interval(a, list(a), draws=50, block=21)
        assert False, 'debería haber lanzado ValueError'
    except ValueError as e:
        print('[OK] ventana corta -> ValueError:', e)


if __name__ == '__main__':
    test_path_metrics_basic()
    test_identical_series_zero_excess()
    test_worse_series_negative()
    test_calendar_mismatch_raises()
    test_short_window_raises()
    print('\nTODOS LOS TESTS DE CALMAR BOOTSTRAP PASAN')
