"""
Author: N. Abrate.

File: FreeFEM++.py

Description: Set of methods related to FreeFEM++ code.

"""

import numpy as np
import pandas as pd


def readfeinput(fname, datamap, NG, matrixfmt=False):
    """Read group-wise FreeFEM input on a square assembly grid.

    Parameters
    ----------
    fname : str or pathlib.Path
        Input table with a leading element count.
    datamap : iterable of str
        Ordered parameter names; names containing ``scatt`` use NG-by-NG groups.
    NG : int
        Number of energy groups.
    matrixfmt : bool, optional
        Keep each assembly field as a square matrix when true; otherwise flatten it in C order.

    Returns
    -------
    dict
        Group-suffixed parameter names mapped to assembly arrays.
    """
    # TODO: read list of files and convert in dict their content
    lines = []
    linesapp = lines.append
    with open(fname) as f:
        for i, line in enumerate(f):
            if i == 0:
                n_elem = int(line)
            else:
                linesapp(line.split("\n"))

    data = pd.DataFrame([string[0].split() for string in lines]).to_numpy()
    data = data.reshape((data.size, ), order='C')
    data = data[0:n_elem]
    data = data.astype(float)

    idx = 0
    for key in datamap:

        if 'scatt' in key.lower():
            for g in range(0, NG):
                idx = idx+NG
        else:
            idx = idx+NG

    # index sanity check
    nass = int(n_elem/idx)
    if nass != n_elem/idx:
        raise OSError("%s maybe incomplete. No. of assembly and data mismatch"
                      % fname)

    parameters = {}
    skip = 1
    for key in datamap:

        for g in range(0, NG):

            if 'scatt' in key.lower():
                for ge in range(0, NG):
                    dictkey = key+"%d%d" % (g+1, ge+1)
                    tmp = data[0+nass*(skip-1):skip*nass]
                    # reshape to make FF lexicographic order consistent with ours
                    Nx = int(np.sqrt(nass))
                    tmp = tmp.reshape((Nx, Nx), order='F')
                    if matrixfmt is False:
                        tmp = tmp.flatten(order='C')
                    parameters[dictkey] = tmp
                    skip = skip+1

            else:
                dictkey = key+"%d" % (g+1)
                tmp = data[0+nass*(skip-1):skip*nass]
                # reshape to make FF lexicographic order consistent with ours
                Nx = int(np.sqrt(nass))
                tmp = tmp.reshape((Nx, Nx), order='F')
                if matrixfmt is False:
                    tmp = tmp.flatten(order='C')

                parameters[dictkey] = tmp
                skip = skip+1

    return parameters


def readfearray(fname, datamap):
    """Read and flatten a numeric FreeFEM text table.

    Parameters
    ----------
    fname : str or pathlib.Path
        Text file containing numeric values.
    datamap : object
        Compatibility argument; currently unused.

    Returns
    -------
    numpy.ndarray
        One-dimensional floating-point values in row-major order.
    """
    # TODO: read list of files and convert in dict their content
    lines = []
    linesapp = lines.append
    with open(fname) as f:
        for i, line in enumerate(f):
            linesapp(line.split("\n"))

    data = pd.DataFrame([string[0].split() for string in lines]).to_numpy()
    data = data.reshape((data.size, ), order='C')
    data = data.astype(float)

    return data


def makesnapshot(parameters, which=None, ismat=False):
    """Concatenate selected parameter arrays and record their slices.

    Parameters
    ----------
    parameters : dict
        Parameter names mapped to arrays of equal flattened length.
    which : iterable of str, optional
        Names in concatenation order; all keys when omitted.
    ismat : bool, optional
        Compatibility argument; two-dimensional inputs are always flattened in C order.

    Returns
    -------
    data : numpy.ndarray
        Concatenated one-dimensional snapshot.
    datamap : dict
        Parameter names mapped to ``[start, stop]`` half-open index pairs.
    """
    if which is None:
        which = parameters.keys()

    data = []
    datamap = {}
    idx = 0
    for ikey, key in enumerate(which):

        v = parameters[key]
        if v.ndim == 2:
            v = v.flatten(order='C')

        if ikey == 0:
            nel = len(v)

        data = np.concatenate((data, v))
        datamap[key] = [idx, idx+nel]
        idx = idx + nel

    return data, datamap


def rot(v, angle, ismat=True):
    """Rotate each square parameter field clockwise in 90-degree increments.

    Parameters
    ----------
    v : dict
        Parameter arrays to rotate; modified and returned in place.
    angle : float
        Clockwise angle in degrees, truncated to an integer number of quarter turns.
    ismat : bool, optional
        Whether inputs are already matrices. Flattened arrays are reshaped to square matrices when false.

    Returns
    -------
    dict
        The input dictionary with rotated matrix values.
    """
    for ik, key in enumerate(v.keys()):

        mat = v[key]
        # convert in matrix
        if ismat is False:
            if ik == 0:
                Nx = int(np.sqrt(len(mat)))

            mat = mat.reshape((Nx, Nx))

        nn = int(angle/90)
        mat = np.rot90(mat, k=-nn)
        v[key] = mat

    return v
