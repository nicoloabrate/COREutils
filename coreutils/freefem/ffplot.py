"""
Author: N. Abrate.

File: ffplot.py

Description: Set of methods to plot FreeFEM++ output, based on ffmatlib.

"""
import os
import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt

from matplotlib.tri import Triangulation as tri
from matplotlib.patches import Polygon
from matplotlib.collections import PolyCollection
from serpentTools.utils import formatPlot, normalizerFactory, addColorbar


class mesh:
    """
    Read mesh file created with savemesh(Th,"2dmesh.msh").

    Parameters
    ----------
    fname : str
        Path to file containing FF++ mesh.

    Returns
    -------
    None.

    """

    def __init__(self, fname, verbosity=False):

        """Read FreeFEM vertices, triangles, boundaries and their labels.

        Parameters
        ----------
        fname : str or pathlib.Path
            FreeFEM ``savemesh`` filename. Only the two-dimensional FF++ format is implemented.
        verbosity : bool, optional
            Compatibility argument; currently unused.
        """
        lines = []
        linesapp = lines.append
        if os.path.exists(fname):
            # read each line
            with open(fname) as f:
                for i, line in enumerate(f):
                    linesapp(line.split("\n")[0])

            # check format
            meshformat = None
            if 'MeshVersionFormatted' in lines[0]:
                meshformat = 'MEDIT'
            else:
                tests = lines[0].split(' ')
                if len(tests) > 0:
                    tests = [int(i) for i in tests]
                    if len(tests) == 3:
                        meshformat = 'FF++'

            # readmesh
            if meshformat == 'FF++':

                dimension = len(lines[1].split(' '))-1
                if dimension != 2:
                    raise OSError('Only 2D meshes are supported!')

                nv, nt, nbe = tests
                # verteces
                p = np.zeros((3, nv))*np.nan
                idx = 0
                for i in range(1, nv+1):
                    idx = idx + 1
                    p[:, i-1] = [float(j) for j in lines[idx].split(' ')]

                # triangles
                t = np.zeros((4, nt), dtype=np.int64)
                for i in range(1, nt+1):
                    idx = idx + 1
                    t[:, i-1] = [int(j) for j in lines[idx].split(' ')]

                # boundaries
                b = np.zeros((3, nbe), dtype=np.int64)
                for i in range(1, nbe+1):
                    idx = idx + 1
                    b[:, i-1] = [int(j) for j in lines[idx].split(' ')]

                # look for labels
                labels = np.unique(b[2, :])
                nlabels = len(labels)
                # look for regions
                regions = np.unique(t[3, :])
                nregions = len(regions)

            elif meshformat == 'MEDIT':
                print('Under development!')
            else:
                raise OSError('mesh format unknown!')

        else:
            raise OSError('%s not found!' % fname)

        self.points, self.triangles, self.boundaries = p, t, b
        self.nv, self.nbe, self.nt = nv, nbe, nt
        self.labels, self.regions = labels, regions


class ffdata:
    """Gather pde data for plotting."""

    def __init__(self, vhname, ffnames=None):

        """Load a finite-element mapping and optional solution files.

        Parameters
        ----------
        vhname : str or pathlib.Path
            Text file containing integer finite-element degree-of-freedom indices.
        ffnames : list of str, optional
            Real or complex numeric solution files, stored by filename stem.
        """
        if os.path.exists(vhname):
            vh = np.loadtxt(vhname, dtype=np.int64)
        else:
            raise OSError('%s not found!' % vhname)

        if ffnames is not None:
            datadict = {}
            for f in ffnames:
                if os.path.exists(f):
                    try:
                        data = np.loadtxt(f)
                        if len(data.shape) == 1:
                            data = data[:, np.newaxis]
                    except ValueError:
                        tmp = {0: lambda s: complex(s.decode().replace('+-', '-'))}
                        data = np.loadtxt(f, dtype=complex,
                                          converters=tmp)
                    f = f.split(os.path.sep)[-1].split('.txt')[0]
                    datadict[f] = data
                else:
                    raise OSError('%s not found!' % f)
            # add dict with names in ffnames!
            self.data = datadict
        self.vh = vh


def ffplot(mesh, Vh, ffdata=None, surf=False, showmesh=False,
           showboundary=True, clevels=10, contour=False, interp=True,
           cmap='Spectral_r', levels=25, figname=None, regions=None, **kwargs):

    # fig = plt.figure()
    # ax = fig.add_subplot(111)
    """Draw a supported FreeFEM field and optional domain boundaries.

    Parameters
    ----------
    mesh : mesh
        Loaded two-dimensional FreeFEM mesh.
    Vh : numpy.ndarray
        Finite-element degree-of-freedom mapping.
    ffdata : numpy.ndarray, optional
        Field values to contour; required for a field plot.
    surf : bool, optional
        Surface plotting switch; only false is implemented.
    showmesh : bool, optional
        Use a triangulation of all points when true.
    showboundary : bool, optional
        Draw the mesh boundary edges.
    clevels : int, optional
        Compatibility argument; currently unused.
    contour : bool, optional
        Contour-line switch; only false (filled contours) is implemented.
    interp : bool, optional
        Interpolation switch; only true is implemented.
    cmap : str, optional
        Matplotlib colormap name.
    levels : int or array_like, optional
        Number or positions of filled-contour levels.
    figname : str, optional
        Output figure filename; no figure is saved when omitted.
    regions : list of int, optional
        Mesh region labels to include.
    **kwargs : dict
        Compatibility keyword arguments; currently unused.

    Notes
    -----
    The completed field paths support P0/P1 data. Other plotting modes are marked under development in the implementation.
    """
    xp, yp, xmsh, ymsh = PrepareMesh(mesh.points, mesh.triangles)

    if ffdata is not None:
        xyrawdata = rowvec(ffdata)
        elementType, xydata = ConvertPdeData(mesh, Vh, xyrawdata)
        # # Create meshes for plotting and interpolation according to FEtype
        # xdata, ydata, xdataz, ydataz = PrepareCoordinates(elementType, xmsh,
        #                                                   ymsh)
        # # Convert the color data according to xdata, xdataz and interpolation
        # cdata, cdataz, cdatainterpn = PrepareData(elementType,
        #                                           mesh.triangles,
        #                                           xydata, xmsh, ymsh)

        if contour is False:

            if surf is False:

                if interp is True:

                    if showmesh is False:

                        if elementType in ['P0', 'P1']:
                            fig = plt.figure()
                            tri1=mesh.triangles[0:3,:].T-1
                            triang = tri(xp, yp, tri1)
                            if regions is None:
                                cax = plt.tricontourf(triang, np.squeeze(ffdata),
                                                      cmap=cmap, levels=levels)
                                fig.colorbar(cax)
                            else:
                                mask = np.zeros((len(tri1), ))
                                for r in regions:
                                    tmp = np.where(mesh.triangles[-1, :] == r,
                                                   1, 0)
                                    mask = mask+tmp
                                mask[mask == 0] = 2
                                mask[mask == 1] = 0
                                mask[mask == 2] = 1
                                triang.set_mask(mask)

                            cax = plt.tricontourf(triang, np.squeeze(ffdata),
                                                  cmap=cmap, levels=levels)
                            plt.axis('off')
                            fig.colorbar(cax)

                        else:
                            raise OSError('Unknown FE-space order!')

                    else:
                        fig = plt.figure()
                        triang = tri(xp, yp)
                        cax = plt.tricontourf(triang, np.squeeze(ffdata),
                                              cmap=cmap, levels=levels)
                        fig.colorbar(cax)

                else:
                    print('Under develop')

            else:
                print('Under develop')

        else:
            print('Under develop')

    else:
        # plot Vh mesh
        print('Under develop')

    if showboundary is True:
        boundary = rowvec(mesh.boundaries)
        x = np.array([xp[boundary[0, :]-1], xp[boundary[1, :]-1]])
        y = np.array([yp[boundary[0, :]-1], yp[boundary[1, :]-1]])
        plt.plot(x, y, color='k', linewidth=1)
        plt.gca().set_aspect('equal', adjustable='box')
        # matplotlib.lines(xp, yp)

    if figname is not None:
        fig.savefig(figname, bbox_inches='tight', dpi=250)


def PrepareMesh(points, triangles):
    """Extract vertex coordinates and triangle corner coordinates.

    Parameters
    ----------
    points : numpy.ndarray
        Mesh vertices with x and y coordinates in the first two rows.
    triangles : numpy.ndarray
        Triangle connectivity with one-based vertex indices in the first three rows.

    Returns
    -------
    xp : numpy.ndarray
        Vertex x coordinates.
    yp : numpy.ndarray
        Vertex y coordinates.
    xmsh : numpy.ndarray
        Triangle x coordinates with shape (3, nTriangles).
    ymsh : numpy.ndarray
        Triangle y coordinates with shape (3, nTriangles).
    """
    xp, yp = points[0, :], points[1, :]
    xmsh = np.array([xp[triangles[0, :]-1],
                     xp[triangles[1, :]-1],
                     xp[triangles[2, :]-1]])
    ymsh = np.array([yp[triangles[0, :]-1],
                     yp[triangles[1, :]-1],
                     yp[triangles[2, :]-1]])

    return xp, yp, xmsh, ymsh
    return xp, yp, xmsh, ymsh


def rowvec(S):
    """Transpose a two-dimensional array when it has more rows than columns.

    Parameters
    ----------
    S : numpy.ndarray
        Input array; one-dimensional arrays are returned unchanged.

    Returns
    -------
    numpy.ndarray
        Input array or its transpose.
    """
    try:
        s1, s2 = S.shape
        if s1 > s2:
            S = S.T
    except ValueError:
        S = S
    return S


def ConvertPdeData(mesh, Vh, xyrawdata):
    """Infer the finite-element type and arrange field values by triangle.

    Parameters
    ----------
    mesh : mesh
        Loaded mesh providing vertex and triangle counts.
    Vh : numpy.ndarray
        Finite-element index mapping. Implemented return paths support P0 and P1.
    xyrawdata : numpy.ndarray
        Field components by degree of freedom, with shape (nComponents, nDof).

    Returns
    -------
    eltype : str
        Finite-element type inferred from mapping length.
    xydata : numpy.ndarray
        Data for the last field component, arranged by triangle.

    Notes
    -----
    P1b, P2 and missing-mapping branches are incomplete and do not produce a valid return value.
    """
    nt = mesh.nt
    ndim, ndof = xyrawdata.shape
    nv = mesh.nv
    # xydata = []
    # xydatapp = xydata.append
    nel = len(Vh)
    t = mesh.triangles

    if Vh is not None:

        if nel == nt:
            eltype = 'P0'
            for i in range(0, ndim):
                cCols = xyrawdata[i, :]
                tmp = cCols[Vh]
                tmp = np.array([tmp, tmp, tmp])
                xydata = tmp

        elif nel == 3*nt:
            eltype = 'P1'
            for i in range(0, ndim):
                cCols = xyrawdata[i, :]
                tmp = np.reshape(cCols[Vh], (3, nt))
                xydata = tmp

        elif nel == 4*nt:
            eltype = 'P1b'
            for i in range(0, ndim):
                cCols = xyrawdata[i, :]
                tmp = np.reshape(cCols[Vh], (4, nt))
                # xydatapp([tmp])

        elif nel == 6*nt:
            eltype = 'P2'
            for i in range(0, ndim):
                cCols = xyrawdata[i, :]
                tmp = np.array([cCols[t[0, :]],
                                cCols[t[1, :]],
                                cCols[t[2, :]]])
                # xydatapp([tmp])
        else:
            raise OSError('Unknown Lagrangian FE: Vh does not match with no.' +
                          ' of mesh triangles')

    else:

        if ndof == nv:
            eltype = 'P1'
            for i in range(0, ndim):
                cCols = xyrawdata[i, :]
                tmp = np.reshape(cCols(Vh), (6, nt))
                # xydatapp([tmp])

        else:
            raise OSError('Unknown FE-space order: No Vh and NDOF != NV')

    return eltype, xydata


def PrepareCoordinates(eltype, xmsh, ymsh, doz=True):

    """Prepare triangle coordinates for P0/P1 or bubble-enriched P1 fields.

    Parameters
    ----------
    eltype : str
        Element type: ``P0``, ``P1`` or ``P1b``; P2 is incomplete.
    xmsh : numpy.ndarray
        Triangle x coordinates with shape (3, nTriangles).
    ymsh : numpy.ndarray
        Triangle y coordinates with shape (3, nTriangles).
    doz : bool, optional
        Retain original triangle coordinates as auxiliary coordinates for P1b.

    Returns
    -------
    tuple
        ``(xdata, ydata, xdataz, ydataz)``. Auxiliary coordinates are empty lists
        for P0/P1, or for P1b when ``doz=False``.
    """
    if eltype in ['P0', 'P1']:

        xdata, ydata = xmsh, ymsh
        xdataz, ydataz = [], []

    elif eltype == 'P1b':

        px4, py4 = np.sum(xmsh, axis=0)/3, np.sum(ymsh, axis=0)/3
        # refine mesh
        xmsh124 = np.array([xmsh[0, :], xmsh[1, :], px4]).T
        ymsh124 = np.array([ymsh[0, :], ymsh[1, :], py4]).T
        xmsh234 = np.array([xmsh[1, :], xmsh[2, :], px4]).T
        ymsh234 = np.array([ymsh[1, :], ymsh[2, :], py4]).T
        xmsh143 = np.array([xmsh[0, :], px4, xmsh[2, :]]).T
        ymsh143 = np.array([ymsh[0, :], py4, ymsh[2, :]]).T
        # assemble the refined mesh
        xdata = np.array([xmsh124, xmsh234, xmsh143])
        ydata = np.array([ymsh124, ymsh234, ymsh143])
        if doz:
            xdataz, ydataz = xmsh, ymsh
        else:
            xdataz, ydataz = [], []

    elif eltype == 'P2':

        print('Under development!')

    else:
        raise OSError('Unknown FE-space order: No Vh and NDOF != NV')

    return xdata, ydata, xdataz, ydataz


def PrepareData(eltype, triangles, xydata, xmsh, ymsh):

    """Return plot data for the implemented P0/P1 element paths.

    Parameters
    ----------
    eltype : str
        Element type; only ``P0`` and ``P1`` return valid data.
    triangles : numpy.ndarray
        Compatibility argument; currently unused.
    xydata : numpy.ndarray
        Field values arranged by triangle.
    xmsh : numpy.ndarray
        Compatibility argument; currently unused.
    ymsh : numpy.ndarray
        Compatibility argument; currently unused.

    Returns
    -------
    tuple
        ``(xydata, None, None)`` for P0/P1. P1b and P2 paths are incomplete.
    """
    ndim = len(xydata)
    if eltype in ['P0', 'P1']:

        cdata = xydata
        cdataz, cdatainterp = None, None

    elif eltype == 'P1b':

        print('Under development!')

    elif eltype == 'P2':

        print('Under development!')

    else:
        raise OSError('Unknown FE-space order: No Vh and NDOF != NV')

    return cdata, cdataz, cdatainterp
