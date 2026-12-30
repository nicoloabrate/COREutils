"""Read and plot versioned FRENETIC thermal-hydraulics output."""

import os
import re
import json
from warnings import catch_warnings
from copy import deepcopy as cp
import shutil as sh
import h5py as h5
import numpy as np
import itertools
import logging
from pathlib import Path
from numbers import Real
from numpy.linalg import norm
import matplotlib.pyplot as plt
from matplotlib.patches import RegularPolygon
from matplotlib.collections import PatchCollection
from serpentTools.utils import formatPlot, normalizerFactory, addColorbar
from coreutils.tools.plot import RadialMap
from coreutils.core import Core
from coreutils.tools.units import convert_units
from matplotlib import rcParams
rcParams['text.usetex']= True if sh.which('latex') else False

pwd = Path(__file__).parent
inp_json_map = pwd.joinpath("THversion.json")

logging.basicConfig(filename="coreutils_read.log",
                    filemode='a',
                    format='%(asctime)s %(levelname)s  %(funcName)s: %(message)s',
                    datefmt='%H:%M:%S',
                    level=logging.INFO)
logger = logging.getLogger(__name__)

class THoutput:
    """Read and plot thermal-hydraulic output for a FRENETIC case.

    Parameters
    ----------
    path : str or pathlib.Path
        Case directory containing core.h5 and the TH output directory.

    Attributes
    ----------
    casepath : str or pathlib.Path
        Case path as supplied by the caller.
    THpath : str
        Thermal-hydraulics output directory.
    core : Core
        Restored core model.
    mapHAType : dict
        Heat-transfer type identifiers mapped to one-based FRENETIC assembly lists.
    version : str
        Detected output format version.
    MapVersion : dict
        Dataset layout and metadata for that version.
    HDF5_path : list of str
        Dataset paths generated for version 2.0 output.
    dupl : list of str
        Repeated dataset names requiring qualified paths in version 2.0 output.

    Notes
    -----
    Version 1.0 uses legacy attributes and a metadata initializer that are not
    fully initialized by the current constructor. Version 2.0 is the completed
    reader path; text output is unsupported.
    """
    def __init__(self, path):
        """Load the core and output-version metadata for a FRENETIC case.

        Parameters
        ----------
        path : str or pathlib.Path
            Case directory containing ``core.h5`` and the ``TH`` output directory.
        """
        self.casepath = path
        self.THpath = os.path.join(path, 'TH')
        # looking for core file
        self.core = Core(os.path.join(path, 'core.h5'))
        if hasattr(self.core, "FreneticNamelist"):
            isSym = self.core.FreneticNamelist["PRELIMINARY"]["isSym"]
        else:
            isSym = 0

        self.nhex = int((self.core.nAss-1)/6*isSym)+1 if isSym else self.core.nAss

        if hasattr(self.core, "TH"):
            self.mapHAType = {}
            # map HA type to the number of assemblies
            for nchan, chan in self.core.TH.HTassemblytypes.items():
                # loop over time
                whichHex = self.core.getassemblylist(nchan, self.core.TH.HTconfig[0], isfren=True)
                self.mapHAType[nchan] = whichHex

        else:
            raise THOutputError("Object core.h5 does not contain any TH object.")

        # get FRENETIC version map
        try:
            with open(inp_json_map) as f:
                try:
                    MapOutput = json.load(f)
                except json.JSONDecodeError as err:
                    print(err.args[0])
                    logger.critical(err.args[0])
                    raise THOutputError(f"{err.args[0]} in {inp}")
        except FileNotFoundError:
            raise THOutputError(f"File {inp_json_map} not found!")

        # get FRENETIC output version
        self.version = THoutput.get_output_version(self.THpath, MapOutput)
        if self.version not in MapOutput["MapVersion"].keys():
            if self.version != "0.0":
                raise THOutputError(f"output version {self.version} not supported!")
            else:
                self.MapVersion = MapOutput["MapVersion"]["1.0"]
        else:
            self.MapVersion = MapOutput["MapVersion"][self.version]

        vers = float(self.version)
        if vers <= 1.0:
            THoutput._fill_deprec_vers_metadata(self.MapVersion)
        elif vers == 2.0:
            self.HDF5_path = THoutput.build_HDF5_path(self.MapVersion["data"])
            dupl_dist = self.MapVersion["data"]["distributions"]
            dupl_inout = self.MapVersion["data"]["inlet_outlet"]
            dupl_peak = self.MapVersion["data"]["peak"]
            self.dupl = dupl_dist + dupl_inout + dupl_peak + ["time"]
        else:
            pass

    def get(self, what, t=None, z=None, hex=None, metadata=False, unit=None):
        """Get profile from output.

        Parameters
        ----------
        what : string
            Name of the variable to be parsed
        t : float or list of float, optional
            Times in seconds; nearest available samples are selected, or all samples when omitted.
        z : float or list of float, optional
            Axial coordinates in m; nearest available nodes are selected, or all nodes when omitted.
        hex : integer or iterable, optional
            Number of assembly, by default None.
        metadata : bool, optional
            Return descriptive metadata together with the profile when true.
        unit : str, optional
            Target unit for supported conversions; omitted to keep the stored unit.

        Returns
        -------
        profile : numpy.ndarray or scalar
            Requested data with dimensions determined by the dataset and selections.
            When ``metadata=True``, returns ``(profile, description, unit, colormap)``.

        Notes
        -----
        Text output (version 0.0) is not supported. Unit conversion is applied after selecting the profile.
        """
        if unit is not None and not metadata:
            profile, _, _, _ = self.get(what, t=t, z=z, hex=hex, metadata=True, unit=unit)
            return profile

        # select getter method according to the output version
        if self.version == "0.0":
            raise OSError("Old txt TH output not supported!")
        elif self.version == "1.0":
            if metadata:
                profile, descr, uom, color = self.get_v1(what, t=t, z=z, hex=hex, metadata=metadata)
            else:
                profile = self.get_v1(what, t=t, z=z, hex=hex, metadata=metadata)

        elif self.version == "2.0":

            if metadata:
                profile, descr, uom, color = self.get_v2(what, t=t, z=z, hex=hex, metadata=metadata)
            else:
                profile = self.get_v2(what, t=t, z=z, hex=hex, metadata=metadata)

        else:
            raise THOutputError(f"v{self.version} unknown!")

        if unit is not None:
            profile, uom = convert_units(profile, uom, unit)

        if metadata:
            return profile, descr, uom, color
        else:
            return profile

    def get_v1(self, which, hex=None, t=None, z=None, metadata=False):
        """Get profile from output.

        Parameters
        ----------
        which : string
            Name of the variable to be parsed
        hex : integer or iterable, optional
            Number of assembly, by default ``None``.
        t : float or list of float, optional
            Times in seconds; nearest available samples are selected, or all samples when omitted.
        z : float or list of float, optional
            Axial coordinates in m; nearest available nodes are selected, or all nodes when omitted.
        metadata : bool, optional
            Compatibility flag; currently ignored by this legacy reader.

        Returns
        -------
        numpy.ndarray
            Requested profile. This legacy reader currently ignores ``metadata``.
        """
        if hasattr(self.core, "FreneticNamelist"):
            isSym = self.core.FreneticNamelist["PRELIMINARY"]["isSym"]
        else:
            isSym = 0
        nhex = int((self.core.nAss-1)/6*isSym)+1 if isSym else self.core.nAss
        # check if which is an alias
        for key, alias_list in self.aliases.items():
            if which in alias_list:
                which = key

        try:
            datapath = os.path.join(self.THpath, "output_TH.h5")
            fh5 = h5.File(datapath, "r")
        except OSError as err:
            if 'Unable to open file' in str(err):
                if not os.path.exists(datapath):
                    raise THOutputError(f"No output in directory {self.THpath}")
                else:
                    print()
                    raise THOutputError(f"{str(err)}\n{h5path} is probably corrupted!")
        if which in self.distributions:
            if which == "timeDistr":
                times = cp(np.asarray(fh5["distributions"]["timeDistr"])[()])
                # FIXME path for issue https://github.com/h5py/h5py/issues/2069
                times[0] = 0
                # --- close H5 file
                fh5.close()
                return times
            isdistr = True
            dictkey = "distributions"
            idx = self.distributions.index(which)
            # check core h5 is present
            if self.core is None:
                raise THOutputError(f'Cannot provide distributions. \
                                    No `core.h5` file in {self.casepath}')

            # --- PARAMETERS
            # select HAType to be parsed
            whichHexType = {k: [] for k in self.mapHAType.keys()}
            if hex is not None:
                if isinstance(hex, int):
                    hex = [hex-1]
                else:
                    hex.sort()
                    for h in hex:
                        for nchan, ass in self.mapHAType.items():
                            if h in ass:
                                whichHexType[nchan].append(h)
            else:
                whichHexType = self.mapHAType
                if self.core.dim == 1:
                    hex = [0]
                else:
                   hex = np.arange(0, nhex).tolist()

            # "t" refers to slicing
            if t is None:
                if self.core.trans:
                    t = cp(np.asarray(fh5[dictkey]["timeDistr"])[()])
                else:
                    t = [0]  # time instant, not python index!
            # "times" refers to all time instants
            if not self.core.trans:
                times = None
            else:  # parse time from h5 file
                times = cp(np.asarray(fh5[dictkey]["timeDistr"])[()])
                # FIXME path for issue https://github.com/h5py/h5py/issues/2069
                times[0] = 0
            # --- TIME AND AXIAL COORDINATE PARAMETERS
            idt, idz = self._shift_index(t, z, times=times)

            if t is not None:
                timesSnap = self.core.TimeSnap # TODO distinguish existence of snapshots in simulations

        else:  # InOut or Maximum data
            isdistr = False
            if which == "time":
                group = "maximum"
                dictkey = which
            else:
                notfound = True
                for k in self.maximum:
                    if which == k:
                        dictkey = k
                        notfound = False
                        group = "maximum"
                        break

                for k in self.inout:
                    if which == k:
                        dictkey = k
                        notfound = False
                        group = "inlet_outlet"
                        break

                if notfound:
                    raise THOutputError(f'{which} not found in data!')

                # --- PARAMETERS
                if hasattr(self.core, "FreneticNamelist"):
                    isSym = self.core.FreneticNamelist["PRELIMINARY"]["isSym"]
                else:
                    isSym = 0
                nhex = int((self.core.nAss-1)/6*isSym)+1 if isSym else self.core.nAss

                if hex is not None:
                    if isinstance(hex, int):
                        hex = [hex-1]
                    else:
                        hex = [h-1 for h in hex]
                else:
                    if self.core.dim == 1:
                        hex = [0]
                    else:
                        if isinstance(hex, int):
                            hex = [hex]
                        else:
                            hex = np.arange(0, nhex).tolist()

                # "t" refers to slicing
                times = np.asarray(fh5[group]["time"])
                if t is None:
                    if not self.core.trans:
                        idt = [0]  # time instant, not python index!
                    else:
                        # FIXME (here and in FRENETIC) current output misses "timeDistr"
                        t = cp(np.asarray(fh5[group]["time"])[()])
                        idt = np.arange(0, len(t)).tolist()
                else:
                    if isinstance(t, (list, np.ndarray)):
                        idt = [np.argmin(abs(ti-times)) for ti in t]
                    else:
                        idt = [np.argmin(abs(t-times))]

        # --- PARSE PROFILE FROM H5 FILE
        if isdistr:
            # allocate output profile
            profile = np.zeros((len(idt), len(idz), len(hex)), dtype=float)
            ihex = [h-1 for h in hex]
            dimlst = [None]*3
            dimlst[0] = idt
            dimlst[1] = idz
            prof = {}
            ichan = 0
            whichhex = []
            # look for various assemblies in Type_nH groups
            for nchan in whichHexType:
                # define 3rd dimension (index of matching hexagons)
                dimlst[2] = []
                for h in whichHexType[nchan]:
                    if h <= nhex:
                        ih = self.mapHAType[nchan].index(h)
                        dimlst[2].append(ih)

                if len(dimlst[2]) > 0:
                    # track all hexagons
                    add_hex = whichHexType[nchan]
                    if isSym:
                        add_hex = [h for h in add_hex if h <= nhex]
                    whichhex = whichhex + add_hex
                    # parse output
                    outprof = np.asarray(fh5[dictkey][f"Type_{nchan:02d}"][which])
                    outprof = outprof[np.ix_(*dimlst)]
                    # add each column
                    for icol in range(outprof.shape[2]):
                        profile[:, :, ichan] = outprof[:, :, icol]
                        ichan += 1
            # reshuffle last index order to match hex numeration
            idx = np.argsort(whichhex)
            profile = profile[:, :, idx]
            # dimlst = [idt, idz, ihex]
            # profile = profile[np.ix_(*dimlst)][()]
        else:
            profile = np.asarray(fh5[group][dictkey])
            if dictkey != "time":
                dimlst = [idt, hex]
                profile = profile[np.ix_(*dimlst)][()]

        # --- close H5 file
        fh5.close()

        return profile[:]

    def get_v2(self, what, hex=None, t=None, z=None, metadata=False):
        """Get profile from output.

        Parameters
        ----------
        what : string
            Name of the variable to be parsed
        hex : integer or iterable, optional
            Number of assembly, by default ``None``.
        t : float or list of float, optional
            Times in seconds; nearest available samples are selected, or all samples when omitted.
        z : float or list of float, optional
            Axial coordinates in m; nearest available nodes are selected, or all nodes when omitted.
        metadata : bool, optional
            Return descriptive metadata together with the profile when true.

        Returns
        -------
        profile : numpy.ndarray or scalar
            Requested data with dimensions determined by the dataset and selections.
            When ``metadata=True``, returns ``(profile, description, unit, colormap)``.
        """
        # check alias or derived quantities
        if what in self.MapVersion["alias"].keys():
            what = self.MapVersion["alias"][what]

        # --- open
        h5f = THoutput.myh5open(self.THpath)

        # group content of each list. If duplicates, put them into a list
        if what in self.dupl:
            raise THOutputError(f"More than one '{what}' dataset available. Add more details (e.g., group name 'distributions', 'inlet_outlet', 'peak')!")

        dsetpath = None
        for idx, path in enumerate(self.HDF5_path):
            if what in path:
                if "/" in what:
                    dset = what.split("/")[-1]
                    dset_in_path = path.split("/")[-1]
                else:
                    dset = what
                    dset_in_path = path.split("/")[-1]

                if dset == dset_in_path:
                    dsetpath = self.HDF5_path[idx]
                    break

        if dsetpath is None:
            raise THOutputError(f"{what} not available in THoutput v{self.version}")
        else:
            if "distributions/" in dsetpath:
                read_distr = True
                read_inout = False
                read_peak = False
            elif "inlet_outlet/" in dsetpath:
                read_distr = False
                read_inout = True
                read_peak = False
            elif "peak/" in dsetpath:
                read_distr = False
                read_inout = False
                read_peak = True
            else:
                raise THOutputError(f"{what} in THoutput v{self.version} cannot be read!")

        # read
        # if read_distr:
        if "time" not in what:
            # check core h5 is present
            if self.core is None:
                raise THOutputError(f'Cannot provide distributions. \
                                    No `core.h5` file in {self.casepath}')

            if hex is not None:
                # make FRENETIC numeration consistent with python indexing
                if isinstance(hex, int):
                    hex = [hex-1]
                else:
                    hex = [h-1 for h in hex] if self.core.dim != 1 else [0]
            else:
                if self.core.dim == 1:
                    hex = [0]  # 0 instead of 1 for python indexing
                else:
                    hex = np.arange(0, self.nhex).tolist()

            # "t" refers to slicing
            nTimeConfig = len(self.core.TH.BCtime)
            if t is None:
                if nTimeConfig == 1 and not self.core.trans:
                    t = [0]  # time instant, not python index!
            # "times" refers to all time instants
            if nTimeConfig == 1 and not self.core.trans:
                times = None
            else:  # parse time from h5 file
                if read_distr:
                    times = np.asarray(h5f["distributions/time"])
                elif read_inout:
                    times = np.asarray(h5f["inlet_outlet/time"])
                else:
                    times = np.asarray(h5f["peak/time"])
            # --- TIME AND AXIAL COORDINATE PARAMETERS
            idt, idz = self._shift_index(t, z, times=times)
            if read_distr:
                dimdict = {'iTime': idt, 'iAxNode': idz, 'iChan': hex}
            else:
                dimdict = {'iTime': idt, 'iChan': hex}

            if t is not None:
                timesSnap = self.core.TimeSnap # TODO distinguish existence of snapshots in simulations

        # else:  # integral data
        #     if dset != "time":
        #         # check core h5 is present
        #         if self.core is None:
        #             raise THOutputError(f'Cannot provide data in "inlet_outlet" or "peak" groups. \
        #                                 No `core.h5` file in {self.casepath}')
        #         # "t" refers to slicing
        #         nTimeConfig = len(self.core.TH.time)
        #         # "times" refers to all time instants
        #         if nTimeConfig == 1:
        #             times = None
        #         else:  # parse time from h5 file
        #             if read_inout:
        #                 times = np.asarray(h5f["inlet_outlet/time"])
        #             else:
        #                 times = np.asarray(h5f["peak/time"])

        #         # get t index
        #         if times is not None:
        #             if t is not None:
        #                 if isinstance(t, (list, np.ndarray)):
        #                     idt = [np.argmin(abs(ti-times)) for ti in t]
        #                 else:
        #                     idt = [np.argmin(abs(t-times))]
        #             else:
        #                 idt = np.arange(0, len(times)).tolist()
        #         else:
        #             idt = 0

        # --- PARSE PROFILE FROM H5 FILE
        if dset != "time":
            # parse specified time, assembly, axial node, group, prec. fam.
            if dsetpath not in h5f:
                raise THOutputError(f"{dsetpath} not present in HDF5 output TH file!")
            else:
                profile = np.asarray(h5f[dsetpath])

            dims = h5f[dsetpath].attrs['dimensions'][0].decode()
            dims = dims[1:-1].split(", ")
            dimlst = []

            for d in dims:
                x = dimdict[d]
                if x is None:
                    x = 0 if x == 'iTime' else slice(None)
                dimlst.append(x)

            profile = profile[np.ix_(*dimlst)]
        else:
            profile = np.asarray(h5f[dsetpath])

        # --- parse metadata (unit of measure and description)
        if metadata:
            rel_path = path.split("/")[-1]
            color = self.MapVersion["metadata"]["colormap"].get(rel_path, "viridis")

            if not read_distr:
                description = h5f[dsetpath].attrs["description"][0].decode()
                # FIXME FIXME FIXME
                try:
                    uom = h5f[dsetpath].attrs["unit of measure"][0].decode()
                except KeyError:
                    uom = h5f[dsetpath].attrs["unit of meaSrfe"][0].decode()
            else:
                
                    description = h5f[dsetpath].attrs["description"][0].decode()
                    try:
                        uom = h5f[dsetpath].attrs["unit of measure"][0].decode()
                    except KeyError: # patch for FRENETIC output typo
                        uom = h5f[dsetpath].attrs["unit of meaSrfe"][0].decode()

        # --- close H5 file
        h5f.close()

        if metadata:

            if profile.ndim > 0:
                return profile[:], description, uom, color
            else:
                return profile, description, uom, color

        else:

            if profile.ndim > 0:
                return profile[:]
            else:
                return profile

    def tplot1D(self, what, hex=None, z=None, ax=None,
               abscissas=None, leglabels=None, 
               figname=None, xlabel=None, label=None,
               xlims=None, ylims=None, ylabel=None, geometry=None,
               style='sty1D.mplstyle',
               legend=True, **kwargs):
        """Plot selected output profiles against time.

        Parameters
        ----------
        what : string
            Profile name according to FRENETIC namelist.
        hex : int or list of int, optional
            One-based FRENETIC assembly numbers; omitted to select all assemblies.
        z : float or list of float, optional
            Axial coordinate in m; the nearest node is selected.
        ax : matplotlib.axes.Axes, optional
            Axes to draw on; uses the current axes when omitted.
        abscissas : array_like, optional
            User-supplied horizontal coordinates for the profiles.
        leglabels : list of str, optional
            Legend labels for the selected profiles.
        figname : str, optional
            Output figure filename; no figure is saved when omitted.
        xlabel : str, optional
            Label for the horizontal axis.
        label : bool, optional
            Whether to annotate plotted assemblies or profiles.
        xlims : tuple of float, optional
            Lower and upper limits of the horizontal axis.
        ylims : tuple of float, optional
            Lower and upper limits of the vertical axis.
        ylabel : str, optional
            Label for the vertical axis.
        geometry : bool, optional
            Whether to mark material interfaces on axial profiles.
        style : str, optional
            Matplotlib style sheet name or path.
        legend : bool, optional
            Whether to display a legend.
        **kwargs : dict
            Additional keyword arguments forwarded to the plotting routine.
        """
        if style == 'sty1D.mplstyle':
            pwd = Path(__file__).parent.parent
            toolspath = Path.joinpath(pwd, "tools")
            if toolspath.exists():
                sty1D = str(Path.joinpath(pwd, "tools", style))
            else:
                raise THOutputError(f"{toolspath} not found!")
        else:
            if not Path(style).exists():
                logger.info(f'{style} style sheet not found! \
                                Switching to default...')
            else:
                sty1D = style

        # TODO add aliases
        # label = what
        # if what in self.MapVersion["alias"].keys():
        #     what = self.MapVersion["alias"][what]

        if isinstance(hex, int):
            hex = [hex]

        if isinstance(z, int):
            z = [z]
        # --- parse profile
        y, descr, uom, _ = self.get(what, hex=hex, z=z, metadata=True)
        # --- select independent variable
        for idx, path in enumerate(self.HDF5_path):
            if what in path:
                if "/" in what:
                    dset = what.split("/")[-1]
                    dset_in_path = path.split("/")[-1]
                else:
                    dset = what
                    dset_in_path = path.split("/")[-1]

                if dset == dset_in_path:
                    dsetpath = self.HDF5_path[idx]
                    break

        # select data type
        if "distributions/" in dsetpath:
            read_distr = True
            read_inout = False
            read_peak = False
        elif "inlet_outlet/" in dsetpath:
            read_distr = False
            read_inout = True
            read_peak = False
        elif "peak/" in dsetpath:
            read_distr = False
            read_inout = False
            read_peak = True

        if read_distr:
            t = self.get("distributions/time")
        elif read_inout:
            t = self.get("inlet_outlet/time")
        else:
            t = self.get("peak/time")

        xlabel = f"time [s]"
        times = None

        # nTimeConfig = len(self.core.TH.time)
        ax = plt.gca() if ax is None else ax
        if read_inout or read_peak:
            # plot against time
            with plt.style.context(sty1D):

                lin1, = ax.plot(t, y, **kwargs)
                ax.set_xlabel(xlabel)
                if ylabel is None:

                    if "/" in what:
                        dset = what.split("/")[-1]
                    else:
                        dset = what

                    if rcParams['text.usetex']:
                        ax.set_ylabel(rf"{dset} ${uom}$")
                    else:
                        ax.set_ylabel(f"{dset} {uom}")

                else:
                    ax.set_ylabel(ylabel)
        else:   # plot distribution
            if hex is None:
                raise THOutputError("'hex' argument must be specified to plot distributions!")
            if z is None:
                raise THOutputError("'z' argument must be specified to plot distributions!")

            if y.ndim > 1:
                y = np.squeeze(y)
            # get python-wise index for slicing
            idt, idz = self._shift_index(t, z, times=times)
            # map indexes from full- to sliced-array
            idt, idz = self._to_index(idt, idz)

            # --- DEFINE SLICES
            dimdict = {'iTime': idt, 'iAxNode': idz, 'iChan': hex}
            usrdict = {'iTime': t, 'iAxNode': z, 'iChan': hex}
            h5f = THoutput.myh5open(self.THpath)
            dims = h5f[dsetpath].attrs['dimensions'][0].decode()
            h5f.close()
            dims = dims[1:-1].split(", ")
            dimlst = [None]*len(dims)
            for k in dims:
                i = dims.index(k)
                dimlst[i] = dimdict[k]
            # define multi-index
            dim2plot = 'iTime'
            idx = dims.index('iTime')
            tmp = dimlst.pop(idx)
            indexes = list(itertools.product(*dimlst))
            indexes = [list(tup) for tup in indexes]
            for i in range(len(indexes)):
                indexes[i].insert(idx, tmp)

            # --- PLOT
            # plot against time
            with plt.style.context(sty1D):
                ax = plt.gca() if ax is None else ax
                handles = []
                handlesapp = handles.append
                ymin, ymax = np.inf, -np.inf

                lin1, = ax.plot(t, y, label=label, **kwargs)
                handlesapp(lin1)
                # track minimum and maximum
                if ylims is None:
                    ymin = y.min() if y.min() < ymin else ymin
                    ymax = y.max() if y.max() > ymax else ymax

                plt.xlabel(xlabel)
                if ylabel is None:

                    if "/" in what:
                        dset = what.split("/")[-1]
                    else:
                        dset = what

                    if rcParams['text.usetex']:
                        plt.ylabel(rf"{dset} ${uom}$")
                    else:
                        plt.ylabel(f"{dset} {uom}")
                else:
                    plt.ylabel(ylabel)

                # ax.set_ylim(ymin, ymax)
                ax.set_xlim(t.min(), t.max())

                legend_x = 0.50
                legend_y = 1.01
                ncol = 2 if len(indexes) < 4 else 4
                if leglabels is not None:
                    plt.legend(handles, leglabels, bbox_to_anchor=(legend_x, legend_y),
                            loc='lower center', ncol=ncol)
                else:
                    if legend:
                        plt.legend(bbox_to_anchor=(legend_x, legend_y),
                                loc='lower center', ncol=ncol)

                plt.tight_layout()
                # plt.show()
                if figname is not None:
                    ax.savefig(figname)

    def RadialMap(self, what, z=0, t=0,
                  label=False, figname=None, hex=None,
                  vmin=None, vmax=None, unit=None, uom=None, descr=None,
                  usetex=False, fill=True, axes=None, cmap=None,
                  thresh=None, cbarLabel=True, xlabel=None, ylabel=None,
                  log=None, title=True, scale=1, fmt="%.2f", **kwargs):
        """Plot an output field or supplied assembly values on a radial map.

        Parameters
        ----------
        what : str or numpy.ndarray or dict
            Output variable or radial array. Raw arrays require ``uom`` and ``descr``; dictionary comparison is an experimental path.
        z : float or list of float, optional
            Axial coordinate in m; the nearest node is selected.
        t : float or list of float, optional
            Output time in seconds; the nearest sample is selected.
        label : bool, optional
            plot label, by default ``False``
        figname : string, optional
            Name of the figure to be saved, with its extension, by default ``None``
        hex : list, optional
            List of assemblies to be plotted, by default ``None``
        vmin : float, optional
            Lower limit of the color scale.
        vmax : float, optional
            Upper limit of the color scale.
        unit : str, optional
            Target unit for supported conversions; omitted to keep the stored unit.
        uom : str, optional
            Override the unit text shown in the plot label.
        descr : str, optional
            Override the variable description shown in plot labels.
        usetex : bool, optional
            Compatibility argument; label rendering follows the global Matplotlib configuration.
        fill : bool, optional
            Compatibility argument; the current wrapper always passes ``fill=False``.
        axes : `matplotlib.axes.Axes`, optional
            Ax on which to plot the data, by default `None`. If not provided,
            a new figure is created.
        cmap : str, optional
            Matplotlib colormap; defaults to the variable metadata colormap.
        thresh : float, optional
            Lower threshold for values included in the radial plot.
        cbarLabel : bool or str, optional
            Use the variable description and unit when true, or supply custom colorbar text.
        xlabel : string, optional
            Label of the x-axis, by default ``None``
        ylabel : string, optional
            Label of the y-axis, by default ``None``
        log : bool, optional
            Use logarithmic axes, forwarded as ``loglog`` to the radial plotting helper.
        title : bool or str, optional
            Use a generated coordinate/time title when true, or supply title text.
        scale : float, optional
            Geometry scaling factor.
        fmt : str, optional
            Format string for assembly annotations.
        **kwargs : dict
            Additional keyword arguments forwarded to the plotting routine.
        """
        # check data type
        if isinstance(what, dict):  # comparison with FRENETIC and other vals.
            tallies = np.zeros((nhex, len(what.keys())))
            for i, k in enumerate(what.keys()):
                v2 = what[k]
                v1, descr, uom, color = self.get(k, hex=what, t=t, z=z, metadata=True, unit=unit)
                v1 = np.squeeze(v1)
                tmp = np.true_divide(norm(v1-v2), norm(v1))
                tmp[tmp == np.inf] = 0
                tmp = np.nan_to_num(tmp)
                tallies[:, i] = tmp*100

        # FIXME: is this really useful?

        # elif isinstance(what, list):  # list of output # TODO TO BE TESTED
        #     tallies = np.zeros((nhex, len(what)))
        #     for i, w in enumerate(what):
        #         _tmp = self.get(w, hex=what, t=t, z=z, 
        #                         pre=pre, gro=gro)
        #         tallies[:, i] = np.squeeze(_tmp)

        elif isinstance(what, str):  # single output
            tallies, descr, uom, color = self.get(what, t=t, z=z, metadata=True, unit=unit)
            tallies = np.squeeze(tallies)
        elif isinstance(what, (np.ndarray)):
            tallies = what+0
            what = None
            if uom is None:
                raise OSError("unit of measure should be provided!")
            if descr is None:
                raise OSError("data legend should be provided!")
            if unit is not None:
                tallies, uom = convert_units(tallies, uom, unit)
            if cmap is None:
                color = "inferno"
            else:
                color = cmap
        else:
            raise TypeError('Input must be str, dict or list!')

        if cmap is None:
            cmap = color

        if title is True:
            timeSnap = self.core.TimeSnap
            idt = np.argmin(abs(t-timeSnap))

            if self.core.dim != 2:
                nodes = self.core.TH.zcoord
                idz = np.argmin(abs(z-nodes))
                title = 'z=%.2f [cm], t=%.2f [s]' % (nodes[idz], timeSnap[idt])
            else:
                nodes = np.array([0])
                idz = 0
                title = 't=%.2f [s]' % (timeSnap[idt])

        if cbarLabel is True:

            uom = uom.replace('**', '^')
            changes = ['-1', '-2', '-3']
            for c in changes:
                uom = uom.replace(c, '{%s}' % c)
            uom = uom.replace('*', '~')
            # uom = '$%s$' % uom if usetex is True else uom
            cbarLabel = r'%s ($%s$)' % (descr, uom)

        RadialMap(self.core, tallies=tallies, z=z, time=t, 
                  label=label,
                  figname=figname,
                  which=hex,
                  fren=True,
                  whichconf='TH',
                  vmin=vmin,
                  vmax=vmax,
                  asstype=False,
                  dictname=None,
                  legend=False,
                  txtcol='k',
                  fill=False,
                  axes=axes,
                  cmap=cmap,
                  thresh=thresh,
                  cbarLabel=cbarLabel,
                  xlabel=xlabel,
                  ylabel=ylabel,
                  loglog=log,
                  logx=False, 
                  logy=False,
                  title=title,
                  scale=scale, 
                  fmt=fmt,
                  **kwargs)

    def _shift_index(self, t, z, times=None):
        """Convert input parameters to lists of indexes for slicing.

        Parameters
        ----------
        t : float or list of float or None
            Requested times in seconds; ``None`` selects all.
        z : float or list of float or None
            Requested axial coordinates in m; ``None`` selects all.
        times : array_like, optional
            Available output times used to select the nearest time samples.

        Returns
        -------
        list
            t and z converted in listed indexes
        """
        nodes = self.core.TH.zcoord if self.core.dim != 2 else np.array([0])
        if z is not None:
            if isinstance(z, (list, np.ndarray)):
                idz = [np.argmin(abs(zi-nodes)) for zi in z]
            else:
                idz = [np.argmin(abs(z-nodes))]
        else:
            idz = np.arange(0, len(nodes)).tolist()

        if times is not None:
            if t is not None:
                if isinstance(t, (list, np.ndarray)):
                    idt = [np.argmin(abs(ti-times)) for ti in t]
                else:
                    idt = [np.argmin(abs(t-times))]
            else:
                idt = np.arange(0, len(times)).tolist()
        else:
            idt = [0]

        return idt, idz

    def _to_index(self, t, z):
        """Map full-array indexes to sliced array indexes.

        Parameters
        ----------
        t : list
            Time instant indeces.
        z : list
            Axial coordinate indeces.

        Returns
        -------
        list
            idt and iz converted in listed indexes
        """
        if t is not None:
            idt = np.arange(0, len(t))
        else:
            idt = None

        if z is not None:
            idz = np.arange(0, len(z))
        else:
            idz = None

        return idt, idz

    @staticmethod
    def __wopen(h5name, ans=None):
        """Open the hdf5 file "h5name.hdf5" in "append" mode.

        Parameters
        ----------
        h5name : string
            File name
        ans : str, optional
            Existing-file decision (``create`` or ``overwrite``); prompts interactively if omitted.

        Returns
        -------
        fh5 : object
            h5py object
        """
        if os.path.isfile(h5name):
            print("File exists. Overwriting?")

            if ans is None:
                ans = input()

            elif isinstance(ans, str) is False:
                raise TypeError('ans argument type must be string!')

        else:  # if file do not exist, it creates it
            ans = "create"

        if ans == "yes" or ans == "y":
            os.remove(h5name)
            # open file in append mode
            fh5 = h5.File(h5name, "a")
            return fh5
        elif ans == "create":
            # create file in append mode
            fh5 = h5.File(h5name, "a")
            return fh5
        else:  # if answer is not positive, nothing is done
            return -1

    @staticmethod
    def __checkname(fname):
        """Check extension of filename and add if it is missed.

        Parameters
        ----------
        fname : string
            Input filename (optional extension).

        Returns
        -------
        fname : string
            Filename and proper extension.

        Raises
        ------
        OSError
            -File extension is wrong. Only HDF5 can be parsed
        """
        lst = fname.split(".")

        if len(lst) == 1:
            # add extension
            fname = "%s.hdf5" % fname
        else:
            if lst[-1] != "hdf5":
                lst[-1] = "hdf5"
                fname = ".".join(lst)
                raise FileNotFoundError("File extension is wrong. Only HDF5 can be parsed")

        return fname

    @staticmethod
    def myh5open(THpath, fname="output_TH.h5"):
        """Open FRENETIC HDF5 output read-only, with legacy and autosave fallbacks.

        Parameters
        ----------
        THpath : str or pathlib.Path
            Directory containing the TH output files.
        fname : str, optional
            Requested filename; defaults to ``output_TH.h5``.

        Returns
        -------
        h5py.File
            Open file handle. The caller must close it.

        Notes
        -----
        For the default filename, ``output.h5`` is tried if needed. If the requested file is absent, ``output_TH_asv.h5`` is tried.
        """
        try:
            h5path = os.path.join(THpath, fname)
            # back compatibility with v1 of FRENETIC 
            # (commit n.8aaa49a23fcc8ffc01077c2c58facb66fd9aae0c on FRENETIC development)
            if not os.path.exists(h5path) and fname == "output_TH.h5":
                h5path = os.path.join(THpath, "output.h5")

            if os.path.exists(h5path):
                h5f = h5.File(h5path, "r")
            else:
                h5path = os.path.join(THpath, "output_TH_asv.h5")
                if os.path.exists(h5path):
                    h5f = h5.File(h5path, "r")
                else:
                    raise OSError(f"No output in directory {THpath}")
        except OSError as err:
            if 'Unable to open file' in str(err):
                if not os.path.exists(h5path):
                    raise OSError(f"No output in directory {THpath}")
                else:
                    raise THOutputError(f"{str(err)}\n{h5path} is probably corrupted!")
            else:
                raise OSError(str(err))
        return h5f

    @staticmethod
    def get_output_version(THpath, MapOutput):
        """Detect the output version from the HDF5 file attribute.

        Parameters
        ----------
        THpath : str or pathlib.Path
            FRENETIC TH output directory.
        MapOutput : dict
            Version map used by the legacy text-detection branch.

        Returns
        -------
        str
            Stored version string, or ``1.0`` when the attribute is absent.

        Notes
        -----
        The code contains a legacy text fallback; its availability depends on the errors raised while opening HDF5 output.
        """
        try:
            h5f = THoutput.myh5open(THpath)
            # check version attribute
            h5f_attrs = h5f.attrs.keys()
            if "output version" in h5f_attrs:
                version = h5f.attrs["output version"][0].decode()
            else:
                version = "1.0"
        except OSError as err:
            if 'Unable to open file' in str(err):
                # look for txt files (deprecated format)
                inoutf = MapOutput["1.0"]["data"]["inlet_outlet"].keys()
                maxf = MapOutput["1.0"]["data"]["maximum"].keys()
                dostrf = MapOutput["1.0"]["data"]["distributions"]
                txt_files = distrf + inoutf + maxf
                for f in txt_files:
                    datapath = os.path.join(THpath, f"{f}.out")
                    if os.path.exists(datapath):
                        version = "0.0"
                        break
                if not os.path.exists(datapath):
                    if not os.path.exists(h5path):
                        raise THOutputError(f"No output in directory {THpath}")
                    else:
                        raise THOutputError(f"{str(err)}\n{h5path} is probably corrupted!")
            else:
                raise THOutputError(err)

        return version

    @staticmethod
    def get_duplicate_dset_names(mylst, keys=None):
        """Find repeated dataset names while updating a list of previously seen names.

        Parameters
        ----------
        mylst : list of str
            Dataset names to inspect.
        keys : list of str, optional
            Previously seen names; updated in place if supplied.

        Returns
        -------
        list of str
            Dataset names encountered more than once.
        """
        dupl = []
        if keys is None:
            keys = []

        for l in mylst:
            if l not in keys:
                keys.append(l)
            else:
                dupl.append(l)

        return dupl

    @staticmethod
    def is_h5path_valid(h5f, group, version):
        """Check that a named child exists in an open HDF5 handle.

        Parameters
        ----------
        h5f : h5py.File or h5py.Group
            Open handle whose name prefixes the child path.
        group : str
            Relative group or dataset path.
        version : str
            Output version included in error messages.

        Returns
        -------
        bool
            ``True`` if the path exists; missing paths raise ``THOutputError``.
        """
        path = "/".join([h5f.name, group])
        if path in h5f:
            return True
        else:
            raise THOutputError(f"`{path}` not found in TH output v{version}!")

    @staticmethod
    def build_HDF5_path(out_tree):
        """Flatten an output metadata tree into slash-separated dataset paths.

        Parameters
        ----------
        out_tree : dict
            Nested dictionaries and lists of dataset names.

        Returns
        -------
        list of str
            Paths derived from the tree.
        """
        HDF5_path = []
        # key = "distributions"
        for key, val in out_tree.items():

            if isinstance(val, list):
                tmp_lst = ["/".join([key, l]) for l in val]
                HDF5_path.extend(tmp_lst)

            elif isinstance(val, dict):

                for k, v in val.items():

                    if k == "time":
                        HDF5_path.append("/".join([key, k]))
                    elif isinstance(v, list):
                        tmp_lst = ["/".join([k, l]) for l in v]
                    elif isinstance(v, dict):
                        lst = THoutput.build_HDF5_path(v)
                        tmp_lst = []
                        for l in lst:
                            tmp_lst.append("/".join([k, l]))
                    else:
                        raise THOutputError(f"object of type {type(v)} cannot be handled!")

                    tmp_lst = ["/".join([key, l]) for l in tmp_lst]
                    HDF5_path.extend(tmp_lst)

            else:

                raise THOutputError(f"object of type {type(v)} cannot be handled!")

        return HDF5_path


class THOutputError(Exception):
    """Error raised by THOutput operations."""
    pass
