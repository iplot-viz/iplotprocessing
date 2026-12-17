# Description: Unit tests for grid_mixing — signal alignment, union, intersection helpers.

import numpy as np
import pytest

from iplotProcessing.common.errors import InvalidNDims
from iplotProcessing.core.bobject import BufferObject
from iplotProcessing.common.interpolation import InterpolationKind
from iplotProcessing.core.signal import Signal
from iplotProcessing.math.pre_processing.grid_mixing import (
    _check_alias_map_equal,
    _get_common_num_dims,
    align,
    get_coarsest_time_unit,
    get_finest_time_unit,
    intersection,
    union,
)


@pytest.fixture
def buf():
    def _make(values, unit=""):
        return BufferObject(input_arr=np.asarray(values), unit=unit)
    return _make


class TestCheckAliasMapEqual:

    def test_returns_true_for_identical_alias_maps(self):
        from iplotProcessing.core.signal import Signal
        a, b = Signal(), Signal()
        assert _check_alias_map_equal([a, b]) is True

    def test_returns_false_when_alias_maps_differ(self):
        from iplotProcessing.core.signal import Signal
        a = Signal()
        b = Signal()
        b._alias_map = {"r": {"idx": 0, "independent": True}, "data": {"idx": 1}}
        assert _check_alias_map_equal([a, b]) is False

    def test_single_signal_is_trivially_equal(self):
        from iplotProcessing.core.signal import Signal
        assert _check_alias_map_equal([Signal()]) is True


class TestGetCommonNumDims:

    def test_uniform_dims_returns_ndim(self):
        a = np.array([1, 2, 3])
        b = np.array([4, 5, 6])
        assert _get_common_num_dims([a, b]) == 1

    def test_mismatched_dims_returns_minus_one(self):
        a = np.array([1, 2, 3])
        b = np.array([[1, 2], [3, 4]])
        assert _get_common_num_dims([a, b]) == -1


class TestUnion:

    def test_returns_sorted_unique_values(self, buf):
        a = buf([0.0, 1.0, 2.0])
        b = buf([1.5, 2.0, 2.5])
        out = union([a, b])
        np.testing.assert_array_almost_equal(out, [0.0, 1.0, 1.5, 2.0, 2.5])

    def test_returns_buffer_object(self, buf):
        out = union([buf([1, 2]), buf([3, 4])])
        assert isinstance(out, BufferObject)

    def test_empty_input_returns_none(self):
        assert union([]) is None

    def test_mismatched_dimensions_returns_none(self, buf):
        a = buf([1, 2, 3])
        b = buf([[1, 2], [3, 4]])
        assert union([a, b]) is None

    def test_two_dimensional_input_raises_invalid_ndims(self, buf):
        a = buf([[1, 2], [3, 4]])
        b = buf([[5, 6], [7, 8]])
        with pytest.raises(InvalidNDims):
            union([a, b])

    def test_promotes_to_float_when_any_input_is_float(self, buf):
        out = union([buf([1, 2, 3]), buf([1.5, 2.5])])
        assert "float" in str(out.dtype)


class TestIntersection:

    def test_returns_linspace_between_overlapping_bounds(self, buf):
        a = buf([0.0, 1.0, 2.0, 3.0])
        b = buf([1.0, 2.0, 3.0, 4.0])
        out = intersection([a, b])
        assert isinstance(out, BufferObject)
        assert out[0] == 1.0
        assert out[-1] == 3.0

    def test_empty_input_returns_none(self):
        assert intersection([]) is None

    def test_mismatched_dimensions_returns_none(self, buf):
        a = buf([1, 2, 3])
        b = buf([[1, 2], [3, 4]])
        assert intersection([a, b]) is None

    def test_two_dimensional_input_raises_invalid_ndims(self, buf):
        a = buf([[1, 2], [3, 4]])
        b = buf([[5, 6], [7, 8]])
        with pytest.raises(InvalidNDims):
            intersection([a, b])

    def test_promotes_to_float_when_any_input_is_float(self, buf):
        a = buf([0, 5, 10])
        b = buf([2.0, 7.0])
        out = intersection([a, b])
        assert "float" in str(out.dtype)


class TestTimeUnitHelpers:

    def test_get_finest_time_unit_picks_ns_over_ms(self, buf):
        out = get_finest_time_unit([buf([1, 2], unit="ms"), buf([3, 4], unit="ns")])
        assert out == "ns"

    def test_get_finest_time_unit_handles_unknown_unit(self, buf):
        out = get_finest_time_unit([buf([1, 2], unit="unknown")])
        assert out == "ns"

    def test_get_coarsest_time_unit_picks_ms_over_ns(self, buf):
        out = get_coarsest_time_unit([buf([1, 2], unit="ms"), buf([3, 4], unit="ns")])
        assert out == "ms"

    def test_get_coarsest_time_unit_with_only_seconds(self, buf):
        out = get_coarsest_time_unit([buf([1, 2], unit="s")])
        assert out == "s"

    def test_get_coarsest_time_unit_skips_arrays_without_unit_attr(self):
        plain = np.array([1, 2, 3])
        out = get_coarsest_time_unit([plain])
        assert out == "ns"


def _signal(label, axes, values, alias_map=None):
    """A signal with the given independent axes (in order) and dependent values."""
    sig = Signal()
    sig.label, sig.envelope = label, False
    if alias_map:
        sig.alias_map.clear()
        sig.alias_map.update(alias_map)
    sig.data_store.clear()
    sig.data_store.extend(BufferObject(np.asarray(a, dtype=float)) for a in [*axes, values])
    return sig


CONTOUR = {'r': {'idx': 0, 'independent': True}, 'z': {'idx': 1, 'independent': True}, 'psi': {'idx': 2}}


class TestAlign:

    def test_1d_signals_on_the_union_of_their_time_bases(self):
        a = _signal('a', [[0, 2, 4]], [0, 20, 40])
        b = _signal('b', [[1, 3]], [100, 300])
        result = align([a, b], curr_signal=a, kind=InterpolationKind.LINEAR)
        np.testing.assert_allclose(result['self']['time'], [0, 1, 2, 3, 4])
        np.testing.assert_allclose(result['self']['data'], [0, 10, 20, 30, 40])
        np.testing.assert_allclose(result['b']['data'], [0, 100, 200, 300, 400])
        np.testing.assert_allclose(a.data, [0, 10, 20, 30, 40])
        np.testing.assert_allclose(b.data, [100, 300])

    def test_2d_profiles_are_interpolated_along_time(self):
        # A time base and data of shape (time, radius), as an IMAS profile.
        radius = [0.0, 0.5, 1.0]
        a = _signal('a', [[0, 2]], np.outer([0, 2], [1, 2, 3]))
        b = _signal('b', [[1, 3]], np.outer([1, 3], [1, 1, 1]))
        result = align([a, b], curr_signal=a, kind=InterpolationKind.LINEAR)
        np.testing.assert_allclose(result['self']['time'], [0, 1, 2, 3])
        np.testing.assert_allclose(result['self']['data'], np.outer([0, 1, 2, 3], [1, 2, 3]))
        np.testing.assert_allclose(result['b']['data'], np.outer([0, 1, 2, 3], [1, 1, 1]))
        assert a.data.shape == (4, len(radius))

    @pytest.mark.parametrize('kind', [InterpolationKind.LINEAR, InterpolationKind.PREVIOUS])
    def test_2d_contours_are_interpolated_on_both_axes(self, kind):
        # psi = r + 10 z on two grids: linear interpolation reproduces it exactly.
        def contour(label, r, z):
            return _signal(label, [r, z], np.add.outer(r, 10 * np.asarray(z)), CONTOUR)
        a = contour('a', [0.0, 2.0], [0.0, 1.0])
        b = contour('b', [1.0, 2.0], [0.0, 0.5, 1.0])
        result = align([a, b], curr_signal=a, kind=kind)
        assert result is not None
        np.testing.assert_allclose(a.r, [0, 1, 2])
        np.testing.assert_allclose(a.z, [0, 0.5, 1])
        expected = {InterpolationKind.LINEAR: np.add.outer([0, 1, 2], [0, 5, 10]),
                    InterpolationKind.PREVIOUS: np.add.outer([0, 0, 2], [0, 0, 10])}[kind]
        np.testing.assert_allclose(a.psi, expected)
        np.testing.assert_allclose(result['self']['data'], expected)
