"""Reference values from docs/PV_PRIMER.md (computed independently). Must match to 4 dp."""
import pytest

from src.disproportionality import chi2_yates, compute_all, information_component, prr, ror

TOL = dict(abs=5e-5)


class TestCase1:
    a, b, c, d = 20, 980, 200, 98_800

    def test_prr(self):
        r = prr(self.a, self.b, self.c, self.d)
        assert r.value == pytest.approx(9.9000, **TOL)
        assert r.ci_low == pytest.approx(6.2784, **TOL)
        assert r.ci_high == pytest.approx(15.6107, **TOL)

    def test_ror(self):
        r = ror(self.a, self.b, self.c, self.d)
        assert r.value == pytest.approx(10.0816, **TOL)
        assert r.ci_low == pytest.approx(6.3393, **TOL)
        assert r.ci_high == pytest.approx(16.0332, **TOL)

    def test_chi2(self):
        assert chi2_yates(self.a, self.b, self.c, self.d) == pytest.approx(137.7180, **TOL)

    def test_ic(self):
        r = information_component(self.a, self.b, self.c, self.d)
        assert r.expected == pytest.approx(2.2000, **TOL)
        assert r.ic == pytest.approx(2.9246, **TOL)
        assert r.ic025 == pytest.approx(2.2232, **TOL)
        assert r.ic975 == pytest.approx(3.4873, **TOL)

    def test_signals(self):
        res = compute_all(self.a, self.b, self.c, self.d)
        assert res.n == 100_000
        assert res.evans_signal is True
        assert res.ic_signal is True


class TestCase2ZeroCell:
    a, b, c, d = 0, 500, 300, 99_200

    def test_prr_ror_undefined(self):
        for est in (prr(self.a, self.b, self.c, self.d), ror(self.a, self.b, self.c, self.d)):
            assert est.value is None and est.ci_low is None and est.ci_high is None

    def test_ic(self):
        r = information_component(self.a, self.b, self.c, self.d)
        assert r.expected == pytest.approx(1.5000, **TOL)
        assert r.ic == pytest.approx(-2.0000, **TOL)
        assert r.ic025 == pytest.approx(-11.9919, **TOL)

    def test_signals(self):
        res = compute_all(self.a, self.b, self.c, self.d)
        assert res.evans_signal is False
        assert res.ror_signal is False
        assert res.ic_signal is False


def test_negative_cell_rejected():
    with pytest.raises(ValueError):
        compute_all(5, -1, 10, 100)


def test_evans_requires_three_cases():
    # Huge PRR from tiny a must not count as an Evans signal.
    res = compute_all(2, 0, 1, 100_000)
    assert res.prr.value is not None and res.prr.value >= 2
    assert res.evans_signal is False
