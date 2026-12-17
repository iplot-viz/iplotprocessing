from collections import defaultdict

from scipy.interpolate import interp1d
import numpy as np
import typing

from iplotProcessing.common.errors import InvalidNDims
from iplotProcessing.common.interpolation import InterpolationKind
from iplotProcessing.common.grid_mixing import GridAlignmentMode
from iplotProcessing.common.units import DATE_TIME_PRECISE
from iplotProcessing.core import Signal, BufferObject

from iplotLogging import setupLogger


logger = setupLogger.get_logger(__name__, "INFO")


def _check_alias_map_equal(signals: typing.List[Signal]) -> bool:
    for sig1, sig2 in zip(signals[:-1], signals[1:]):
        if not (sig1.alias_map == sig2.alias_map):
            return False
    return True


def _get_common_num_dims(arrays: typing.List[np.ndarray]) -> int:
    ar_iterator = iter(arrays)
    ndim = next(ar_iterator).ndim

    for arr in arrays[:-1]:
        ndim = arr.ndim
        if ndim != next(ar_iterator).ndim:
            return -1

    return ndim


def align(signals: typing.List[Signal], curr_signal: Signal, mode=GridAlignmentMode.UNION,
          kind=InterpolationKind.PREVIOUS):
    # all signals must have same alias_map.
    if not _check_alias_map_equal(signals):
        return

    num_signals = len(signals)
    indep_ids = signals[0].independent_accessors
    num_independent = len(indep_ids)
    common_bases = [BufferObject()] * num_independent
    dict_result = defaultdict(dict)

    if not num_signals or not num_independent:
        return

    for i in indep_ids:
        i_bases = [sig.data_store[i] for sig in signals]

        if mode == GridAlignmentMode.INTERSECTION:
            common_bases[i] = intersection(i_bases)
        elif mode == GridAlignmentMode.UNION:
            common_bases[i] = union(i_bases)
        else:
            logger.warning(f"Unsupported alignment mode: {mode}")
            return

        if i_bases[0].unit in DATE_TIME_PRECISE:  # handle time units. a little special
            common_bases[i].unit = get_finest_time_unit(i_bases)

    # rebase every signal's dependent array onto the common independent arrays
    for sig in signals:
        try:
            # interpolate from old base
            for i in sig.dependent_accessors:
                y_data = BufferObject(input_arr=_rebase(sig, sig.data_store[i], indep_ids, common_bases, kind),
                                      unit=sig.data_store[i].unit)
                if sig.label == curr_signal.label:
                    sig.data_store[i] = y_data
                key = sig.label.split(":")[0] if sig.label != curr_signal.label else 'self'
                if sig.envelope:
                    dict_result[key][list(sig.alias_map.keys())[i]] = y_data
                else:
                    dict_result[key]["data"] = y_data

            for i in indep_ids:
                if sig.label == curr_signal.label:
                    sig.data_store[i] = common_bases[i]
                key = sig.label.split(":")[0] if sig.label != curr_signal.label else 'self'
                dict_result[key]["time"] = common_bases[i]

        except AttributeError:
            continue

    return dict_result


def _rebase(sig: Signal, values: np.ndarray, indep_ids: typing.List[int], common_bases: typing.List[BufferObject],
            kind: str) -> np.ndarray:
    """The values of a dependent array of a signal on the common bases. Axis k of the array follows the k-th independent
    array of the signal: a profile (time, radius) follows time on axis 0, a contour psi(r, z) follows r on axis 0 and z on
    axis 1. The array is interpolated along each of those axes in turn, as 1-D signals are, so every interpolation kind
    works and values outside a base are extrapolated."""
    for axis, i in enumerate(indep_ids[:np.ndim(values)]):
        values = interp1d(sig.data_store[i], values, kind=kind, axis=axis, fill_value='extrapolate')(common_bases[i])
    return values


def get_finest_time_unit(arrays: typing.List[BufferObject]) -> str:
    idx = -1
    for arr in arrays:
        try:
            idx = max(DATE_TIME_PRECISE.index(arr.unit), idx)
        except (ValueError, AttributeError) as _:
            continue

    return DATE_TIME_PRECISE[idx]


def get_coarsest_time_unit(arrays: typing.List[BufferObject]) -> str:
    idx = len(DATE_TIME_PRECISE) - 1
    for arr in arrays:
        try:
            idx = min(DATE_TIME_PRECISE.index(arr.unit), idx)
        except (ValueError, AttributeError) as _:
            continue

    return DATE_TIME_PRECISE[idx]


def intersection(arrays: typing.List[BufferObject]):
    if not len(arrays):
        return

    ndim = _get_common_num_dims(arrays)
    if ndim < 0:
        return

    if ndim == 1:
        num_points = 0
        vmin = np.iinfo(np.int64).min
        vmax = np.iinfo(np.int64).max
        vdtype = np.int64

        for arr in arrays:
            try:
                vmin = max(min(arr), vmin)
                vmax = min(max(arr), vmax)
                num_points = max(arr.size, num_points)
                if 'float' in str(arr.dtype):
                    vdtype = np.float64
            except AttributeError:
                continue

        return np.linspace(vmin, vmax, num_points + 1, dtype=vdtype).view(BufferObject)
    else:
        raise InvalidNDims(ndim)


def union(arrays: typing.List[BufferObject]):
    if not len(arrays):
        return

    ndim = _get_common_num_dims(arrays)
    if ndim < 0:
        return

    if ndim == 1:
        tvec = []
        vdtype = np.int64
        for arr in arrays:
            try:
                tvec.extend(arr.tolist())
                if 'float' in str(arr.dtype):
                    vdtype = np.float64
            except AttributeError:
                continue
        return np.unique(np.array(tvec, dtype=vdtype)).view(BufferObject)
    else:
        raise InvalidNDims(ndim)
