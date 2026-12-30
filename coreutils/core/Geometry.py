"""Assembly, lattice, pin and axial geometry models."""

import numpy as np
from coreutils.core.Map import Map
from coreutils.tools.utils import MyDict
from coreutils.core.UnfoldCore import UnfoldCore
from coreutils.core.MaterialData import IsotopicComposition


class Geometry:
    """Represent core geometry, assembly definitions, pins and lattices.

    Parameters
    ----------
    GEargs : dict, optional
        Parsed geometry input. Used in preference to ``inpdict`` when provided.
    inpdict : dict, optional
        Serialized geometry attributes to restore.

    Attributes
    ----------
    AssemblyGeometry : AssemblyGeometry
        Transverse assembly dimensions in cm and areas in cm squared.
    AssemblyDefinition : dict
        Axial material or lattice cuts for each assembly type.
    config : dict
        Assembly-type maps indexed by configuration time.
    assemblytypes : MyDict
        Integer assembly-type identifiers mapped to names.
    Map : Map
        Assembly numbering and coordinates, available for multidimensional cores.
    nAss : int
        Number of assemblies.
    Pin : dict
        Pin geometries, when pin input is supplied.
    LatticeGeometry : dict
        Lattice geometries, when lattice input is supplied.
    material_composition : dict
        Isotopic compositions, when material input is supplied.
    """

    def __init__(self, GEargs=None, inpdict=None):
        """Build geometry from parsed input or restore serialized attributes.

        Parameters
        ----------
        GEargs : dict, optional
            Parsed geometry input. Used in preference to ``inpdict`` when provided.
        inpdict : dict, optional
            Serialized geometry attributes to restore.
        """
        if GEargs is not None:
            self._init(GEargs)
        elif inpdict is not None:
            self._from_dict(inpdict)
        else:
            raise GeometryError("Both ``GEargs`` and ``inpdict`` are ``None``!")

    def _init(self, inpdict):
        # assign geometric quantities
        # --- ASSEMBLY
        """Build assembly maps, pins, lattices and compositions from parsed geometry input.

        Parameters
        ----------
        inpdict : dict
            Parsed GE input containing assembly, lattice, pin and material definitions.
        """
        self.AssemblyGeometry = AssemblyGeometry(inpdict['lattice_pitch'], inpdict['shape'])

        # assign further info, if provided
        # --- PARSE ASSEMBLY NAMES AND MAP
        # sanity check
        assembly_axial_scan = inpdict['assembly']
        if isinstance(inpdict['assembly'], list) and inpdict['dim'] == 2:
            assemblynames = inpdict['assembly']
        elif isinstance(inpdict['assembly'], dict):
            assemblynames = [a for a in inpdict['assembly'].keys()]
        else:
            raise TypeError(f"``assembly`` should be of type `dict` for a 3D object, not of type `{type(inpdict['assembly'])}`")

        self.config = {}
        assemblynames = MyDict(dict(zip(assemblynames, np.arange(1, len(assemblynames)+1))))
        # define dict mapping strings into ints for assembly type
        nReg = len(assemblynames)
        # FIXME FIXME keep this name but change AssemblyType to avoid confusion
        self.assemblytypes = MyDict(dict(zip(np.arange(1, nReg+1), assemblynames)))

        # --- define core time-dep. configurations 
        if inpdict['dim'] != 1:
            # TODO consider (and add) translations operated in the NE module
            self.config[0] = UnfoldCore(inpdict['filename'], inpdict['rotation'], assemblynames).coremap
        else:
            self.config[0] = [1]
        # --- assign axial regions (lattice)
        self.AssemblyDefinition = {}
        for SA, axlat in assembly_axial_scan.items():
            # TODO add sanity check on axlat
            nZ = len(axlat)
            upz = np.zeros((nZ,), dtype=float)
            loz = np.zeros((nZ,), dtype=float)
            reg = [None]*nZ
            for iax, s in enumerate(axlat):
                reg[iax] = s[0]
                upz[iax] = s[1] if s[1] > s[2] else s[2]
                loz[iax] = s[2] if s[1] > s[2] else s[1]
            self.AssemblyDefinition[SA] = AxialCuts(upz, loz, reg)
        # --- LATTICE
        if inpdict['lattice'] is not None:
            self.LatticeType = {}
            self.LatticeGeometry = {}
            latdict = inpdict['lattice']
            # sanity check
            if not isinstance(latdict, dict):
                raise TypeError(f"``lattice`` should be of type `dict`, not `{type(latdict)}`")
            # --- PIN
            if inpdict['pin'] is not None:
                # sanity check
                if not isinstance(latdict, dict):
                    raise TypeError(f"``pin`` should be of type `dict`, not `{type(inpdict['pin'])}`")
                self.Pin = {}
                for pinName, pindata in inpdict['pin'].items():
                    if isinstance(pindata, (dict, list)):
                        self.Pin[pinName] = PinGeometry(pindata)
                    else:
                        raise TypeError(f"{pinName} entry of `pin`` dict should be of type `dict`, not `{type(pindata)}`")

            for name, lat in latdict.items():
                lattype = inpdict['shape'] if 'shape' not in lat.keys() else lat['shape']
                # sanity check
                if "n_pins" in lat.keys():
                    if isinstance(lat['n_pins'], int):
                        n_pins = lat['n_pins']
                    else:
                        raise TypeError(f"``n_pins`` should be of type `float`, not {type(latdict['n_pins'])} in `{name}` entry of `lattice` dict in `GE`!")
                else:
                    raise GeometryError(f"Number of pins (`n_pins`) argument is missing in `{name}` entry of `lattice` dict in `GE`!")
                # sanity check
                if "pin_types" in lat.keys():
                    if isinstance(lat['pin_types'], list):
                        pin_types = lat['pin_types']
                    else:
                        raise TypeError(f"``pin_types`` should be of type `list`, not {type(lat['pin_types'])}")
                else:
                    raise GeometryError(f"List with pin types (`pin_types`) argument is missing in `{name}` entry of `lattice` dict in `GE`!")
                # sanity check
                if "pin_pitch" in lat.keys():
                    if isinstance(lat['pin_pitch'], float):
                        pin_pitch = lat['pin_pitch']
                    else:
                        raise TypeError(f"``pin_pitch`` should be of type `list`, not {type(lat['pin_pitch'])}")
                else:
                    pin_pitch = 0
                # sanity check
                if 'wrapper' in lat.keys():
                    if isinstance(lat["wrapper"][0], str):
                        wrap_mat = lat["wrapper"][0]
                        if isinstance(lat["wrapper"][1], (int, float)):
                            wrap_width = lat["wrapper"][1]
                        else:
                            raise TypeError(f"``wrapper`` list 2nd entry  should be of type `str`, not {type(lat['wrapper'][0])}")
                    else:
                        raise TypeError(f"``wrapper`` list 1st entry should be of type `str`, not {type(lat['wrapper'][0])}")
                else:
                    wrap_width = 0
                    wrap_mat = None
                # sanity check
                if 'inter_ass_width' in lat.keys():
                    if isinstance(lat['inter_ass_width'], (int, float)):
                        inter_ass_width = lat['inter_ass_width']
                    else:
                        raise TypeError(f"``inter_ass_width`` should be of type `float`, not {type(lat['inter_ass_width'])}")
                else:
                    inter_ass_width = 0

                if 'coolant' in lat.keys():
                    if isinstance(lat['coolant'], (str)):
                        coolant = lat['coolant']
                    else:
                        raise TypeError(f"``coolant`` should be of type `str`, not {type(lat['inter_ass_width'])}")
                else:
                    coolant = None

                self.LatticeType[name] = pin_types
                # FIXME assuming all pin_types have the same radius
                if pin_types[0] in self.Pin.keys():
                    pin_radius = self.Pin[pin_types[0]].radii.max()
                else:
                    raise GeometryError(f"{pin_types[0]} not in lattice {name}!")
                self.LatticeGeometry[name] = LatticeGeometry(self.AssemblyGeometry.pitch, n_pins, pin_radius, pin_pitch, 
                                                        lattype, wrap_width, wrap_mat, inter_ass_width, coolant)

        if inpdict['dim'] != 1:
            tmp = UnfoldCore(inpdict['filename'], inpdict['rotation'], assemblynames)
            GEcore = tmp.coremap
        else:
            GEcore = [1]

        if inpdict['dim'] != 1:
            self.Map = Map(GEcore, inpdict['rotation'], self.AssemblyGeometry, inp=tmp.inp)
            if not hasattr(self, 'Nass'):
                self.nAss = len((self.Map.serpcentermap))
        else:
            self.nAss = 1

        if inpdict["replacesa"] is not None:
            self.replaceSA(self.config[0], inpdict["replacesa"], 0, inpdict["dim"], 
                            isfren=inpdict['fren'])

        # --- Materials
        if inpdict['materials'] is not None:
            self.material_composition = {}
            for name in inpdict['materials'].keys():
                self.material_composition[name] = IsotopicComposition(name, inpdict['materials'][name])

        # additional parameters
        self.plot = {}
        self.plot['SAcolors'] = inpdict["sacolors"]
        self.plot['axplot'] = inpdict["axplot"]
        self.plot['radplot'] = inpdict["radplot"]

    def _from_dict(self, inpdict):
        """Parse object from dictionary.

        Parameters
        ----------
        inpdict : dict
            Input dictionary containing the class object (maybe read from 
            external file).
        """
        for k, v in inpdict.items():
            if k == "AssemblyGeometry":
                setattr(self, k, AssemblyGeometry(inpdict=v))
            elif k == "AssemblyDefinition" or k == "AssemblyType": # back-compatibility
                setattr(self, k, {})
                for AssType, inp in v.items():
                    self.__dict__[k][AssType] = AxialCuts(inpdict=inp)
            elif k == "LatticeGeometry":
                setattr(self, k, {})
                for AssType, inp in v.items():
                    self.LatticeGeometry[AssType] = LatticeGeometry(inpdict=inp)
            elif k == "Pin":
                setattr(self, k, {})
                for PinType, inp in v.items():
                    self.Pin[PinType] = PinGeometry(inpdict=inp)
            else:
                if isinstance(v, bytes):
                    v = v.decode()
                setattr(self, k, v)

    def replaceSA(self, core, repl, time, dim, isfren=False):
        """Replace full assemblies.

        Parameters
        ----------
        core : Core
            Core object providing geometry and assembly numbering.
        repl : dict
            Dictionary with SA name as key and list of SAs to be replaced as value
        time : float
            Configuration time in seconds.
        dim : int
            Number of spatial dimensions of the configuration.
        isfren : bool, optional
            Flag for FRENETIC numeration, by default ``False``.
        """
        if float(time) in self.config.keys():
            now = float(time)
        else:
            nt = self.time.index(float(time))
            now = self.time[nt-1]
            time = self.time[nt]
        
        asstypes = self.assemblytypes.reverse()
        for GEtype in repl.keys():
            if GEtype not in self.assemblytypes.values():
                raise OSError(f"SA {GEtype} not defined in Geometry! Replacement cannot be performed!")
            lst = repl[GEtype]
            if not isinstance(lst, (list, str)):
                raise OSError("replaceSA must be a dict with SA name as key and"
                                "a list with assembly numbers (int) to be replaced"
                                "as value or the SA name to be replaced!")
            # ensure current config. is taken when multiple replacement occurs at the same time
            if time in self.config.keys():
                current_config = self.config[time]
            else:
                current_config = self.config[now]

            if isinstance(lst, str):
                lst = core.getassemblylist(asstypes[lst], current_config, isfren=isfren)

            if dim == 1:
                newcore = [asstypes[GEtype]]
            else:
                # --- check map convention
                if isfren:
                    # translate FRENETIC numeration to Serpent
                    index = [self.Map.fren2serp[i]-1 for i in lst]  # -1 for index
                else:
                    index = [i-1 for i in lst]  # -1 to match python indexing
                # --- get coordinates associated to these assemblies
                index = (list(set(index)))
                rows, cols = np.unravel_index(index, self.Map.type.shape)
                newcore = current_config+0
                # --- load new assembly type
                newcore[rows, cols] = asstypes[GEtype]

            self.config[float(time)] = newcore

    def homogenise_pin(self, pin_types=None):

        """Store area-weighted isotopic compositions for the selected pins.

        Parameters
        ----------
        pin_types : str or list of str, optional
            Names to homogenise; all available types are processed when omitted.

        Notes
        -----
        Updates ``material_composition`` in place. Void regions contribute no mass.
        """
        if not hasattr(self, "Pin"):
            raise GeometryError("Geometry object does not have Pin attribute.")

        if pin_types is None:
            pin_types = list(self.Pin.keys())
        elif isinstance(pin_types, str):
            pin_types = [pin_types]
        elif not isinstance(pin_types, (list, tuple)):
            raise TypeError(f"Cannot handle 'lattice_types' of type {type(pin_types)}")

        for pin_name in pin_types:
            materials = self.Pin[pin_name].materials
            radii = self.Pin[pin_name].radii

            area_tot = np.pi * radii.max() ** 2

            mass_dens_homog = {}
            tot_mass_dens_homog = 0

            for i, mat in enumerate(materials):
                if mat == 'void':
                    continue
                elif mat not in self.material_composition.keys():
                    raise ValueError(f"Compsition for material {mat} is missing in 'material_compositions'")
                else:
                    if i == 0:
                        area_i = np.pi * radii[i] ** 2
                    else:
                        area_i = np.pi * (radii[i] ** 2 - radii[i-1] ** 2)

                    af = area_i / area_tot

                    for iso, mdf in self.material_composition[mat].mass_fraction.items():
                        delta = self.material_composition[mat].mass_density * mdf * af
                        if iso not in mass_dens_homog.keys():
                            mass_dens_homog[iso] = - delta
                        else:
                            mass_dens_homog[iso] += - delta

                        tot_mass_dens_homog += delta

            mat_dict = {'composition': mass_dens_homog, 'density': -tot_mass_dens_homog}
            self.material_composition[pin_name] = IsotopicComposition(pin_name, mat_dict)

    def homogenise_lattice(self, lattice_types=None):

        """Store area-weighted isotopic compositions for the selected lattices.

        Parameters
        ----------
        lattice_types : str or list of str, optional
            Names to homogenise; all available types are processed when omitted.

        Notes
        -----
        Updates ``material_composition`` in place. Void regions contribute no mass. Only lattices containing one pin type are supported.
        """
        if not hasattr(self, "LatticeGeometry"):
            raise GeometryError("Geometry object does not have LatticeGeometry attribute.")

        if lattice_types is None:
            lattice_types = list(self.LatticeGeometry.keys())
        elif isinstance(lattice_types, str):
            lattice_types = [lattice_types]
        elif not isinstance(lattice_types, (list, tuple)):
            raise TypeError(f"Cannot handle 'lattice_types' of type {type(lattice_types)}")

        for lat_name in lattice_types:

            list_pin_types = self.LatticeType[lat_name]
            lat = self.LatticeGeometry[lat_name]

            if len(list_pin_types) > 1:
                # FIXME consider more pin types 
                raise ValueError(f"Cannot homogenise with more pin types!") 

            self.homogenise_pin(pin_types=list_pin_types[0])

            area_tot = lat.coolArea + lat.pinArea + lat.wrapArea + lat.interassArea

            homog_dict = {}
            materials = [list_pin_types[0], lat.coolantMat, lat.wrapMat]
            areas = [lat.pinArea / area_tot, (lat.coolArea + lat.interassArea) / area_tot, lat.wrapArea / area_tot]
            for k, v in tuple(zip(materials, areas)):
                if k in homog_dict.keys():
                    homog_dict[k] += v
                else:
                    homog_dict[k] = v

            mass_dens_homog = {}
            tot_mass_dens_homog = 0

            for i, (mat_i, af_i) in enumerate(homog_dict.items()):
                if mat_i == 'void':
                    continue
                elif mat_i not in self.material_composition.keys():
                    raise ValueError(f"Compsition for material {mat_i} is missing in 'material_compositions'")
                else:
                    for iso, mdf in self.material_composition[mat_i].mass_fraction.items():
                        delta = self.material_composition[mat_i].mass_density * mdf * af_i
                        if iso not in mass_dens_homog.keys():
                            mass_dens_homog[iso] = - delta
                        else:
                            mass_dens_homog[iso] += - delta

                        tot_mass_dens_homog += delta

            homog_inpdict = {'composition': mass_dens_homog, 'density': -tot_mass_dens_homog}

            self.material_composition[lat_name] = IsotopicComposition(lat_name, homog_inpdict)



class AssemblyGeometry:
    """Describe an assembly cross section.

    Parameters
    ----------
    pitch : float, optional
        Assembly pitch in cm (slab height for ``'1D'``).
    asstype : str, optional
        Assembly shape: ``'H'``, ``'S'`` or ``'1D'``.
    inpdict : dict, optional
        Serialized attributes used instead of the geometric input.

    Attributes
    ----------
    edge: float
        Assembly edge length in cm (H/S shapes)
    area: float
        Assembly cross-sectional area in cm2 (unit area for 1D)
    perimeter: float
        Assembly perimeter in cm (H/S shapes)
    type: str
        Assembly type.
    numedges: int
        Number of edges of the assembly
    pitch : float
        Assembly pitch in cm, assigned for hexagonal and slab shapes.
    """

    def __init__(self, pitch=None, asstype=None, inpdict=None):
        """Describe an assembly cross section.

        Parameters
        ----------
        pitch : float, optional
            Assembly pitch in cm (slab height for ``'1D'``).
        asstype : str, optional
            Assembly shape: ``'H'``, ``'S'`` or ``'1D'``.
        inpdict : dict, optional
            Serialized attributes used instead of the geometric input.
        """
        if inpdict is None:
            self._init(pitch, asstype)
        else:
            self._from_dict(inpdict)

    def _init(self, pitch, asstype):
        # --- hexagonal assembly
        """Initialize the geometric attributes from the supplied dimensions.

        Parameters
        ----------
        pitch : float
            Assembly pitch in cm (slab height for ``'1D'``).
        asstype : str
            Assembly shape: ``'H'``, ``'S'`` or ``'1D'``.
        """
        if asstype == 'H':
            # by definition of pitch between two hexagonal assemblies
            self.apothema = pitch/2
            self.pitch = pitch
            self.edge = 2*self.apothema/3**0.5
            self.area = 3*(3**0.5)/2*self.edge**2
            self.perimeter = 6*self.edge
            self.type = "H"
            self.numedges = 6
        # --- square assembly
        elif asstype == 'S':
            self.edge = pitch
            self.area = self.edge**2
            self.perimeter = 4*self.edge
            self.type = "S"
            self.numedges = 4
        # --- 1d slab
        elif asstype == '1D':
            self.height = pitch
            self.pitch = pitch
            self.type = "1D"
            self.area = 1
            self.numedges = 2
        else:
            raise GeometryError("Unknown geometry type!")

    def compute_volume(self, height):
        """Compute volume of the assembly slice.

        Parameters
        ----------
        height : float
            Axial width considered for the volume.

        Returns
        -------
        volume: float
            Volume of the assembly slice
        """
        volume = self.area*height
        return volume

    def _from_dict(self, inpdict):
        """Parse object from dictionary.

        Parameters
        ----------
        inpdict : dict
            Input dictionary containing the class object (maybe read from 
            external file).
        """
        for k, v in inpdict.items():
            if isinstance(v, bytes):
                v = v.decode()
            setattr(self, k, v)


class LatticeGeometry:
    """Describe identical pins, coolant and wrapper in a lattice.

    Parameters
    ----------
    ass_pitch : float, optional
        Assembly pitch in cm.
    n_pins : int, optional
        Number of identical pins.
    pin_radius : float, optional
        Outer pin radius in cm.
    pin_pitch : float, optional
        Distance between adjacent pin centers in cm.
    lattype : str, optional
        Lattice shape: ``'H'``, ``'S'`` or ``'HC'``.
    wrap_width : float, optional
        Wrapper thickness in cm; defaults to zero.
    wrap_mat : str, optional
        Wrapper material name.
    inter_ass_width : float, optional
        Inter-assembly gap width in cm; defaults to zero.
    coolant : str, optional
        Coolant material name.
    inpdict : dict, optional
        Serialized attributes used instead of the geometric input.

    Attributes
    ----------
    type: str
        Lattice type.
    nPins: int
        Number of pins.
    pinRad: float
        Radius of the pin.
    pitch: float
        Lattice pitch.
    wrapWidth: float
        Thickness of the wrapper (box) enclosing the pins and the coolant.
    interassWidth: float
        Thickness of the coolant layer between each lattice and its neighbour (inter-assembly clearance).
    coolArea: float
        Area occupied by the coolant.
    flowArea: float
        Area of the transverse flow in the elementary cell.
    pinArea: float
        Area occupied by the pins.
    wrapArea: float
        Area occupied by the wrapper.
    interassArea: float
        Area occupied by the inter-assembly clearance.
    wetPerimeter: float
        Wet perimeter inside the lattice.
    """

    def __init__(self, ass_pitch=None, n_pins=None, pin_radius=None, 
                 pin_pitch=None, lattype=None, wrap_width=0, wrap_mat=None,
                 inter_ass_width=0, coolant=None, inpdict=None):
        """Describe identical pins, coolant and wrapper in a lattice.

        Parameters
        ----------
        ass_pitch : float, optional
            Assembly pitch in cm.
        n_pins : int, optional
            Number of identical pins.
        pin_radius : float, optional
            Outer pin radius in cm.
        pin_pitch : float, optional
            Distance between adjacent pin centers in cm.
        lattype : str, optional
            Lattice shape: ``'H'``, ``'S'`` or ``'HC'``.
        wrap_width : float, optional
            Wrapper thickness in cm; defaults to zero.
        wrap_mat : str, optional
            Wrapper material name.
        inter_ass_width : float, optional
            Inter-assembly gap width in cm; defaults to zero.
        coolant : str, optional
            Coolant material name.
        inpdict : dict, optional
            Serialized attributes used instead of the geometric input.
        """
        if inpdict is None:
            self._init(ass_pitch, n_pins, pin_radius, pin_pitch, lattype, 
                       wrap_width=wrap_width, wrap_mat=wrap_mat, inter_ass_width=inter_ass_width, coolant=coolant)
        else:
            self._from_dict(inpdict)

    def _init(self, ass_pitch, n_pins, pin_radius, pin_pitch, lattype, 
              wrap_width, wrap_mat, inter_ass_width, coolant):
        """Initialize the geometric attributes from the supplied dimensions.

        Parameters
        ----------
        ass_pitch : float
            Assembly pitch in cm.
        n_pins : int
            Number of identical pins.
        pin_radius : float
            Outer pin radius in cm.
        pin_pitch : float
            Distance between adjacent pin centers in cm.
        lattype : str
            Lattice shape: ``'H'``, ``'S'`` or ``'HC'``.
        wrap_width : float
            Wrapper thickness in cm; defaults to zero.
        wrap_mat : str
            Wrapper material name.
        inter_ass_width : float
            Inter-assembly gap width in cm; defaults to zero.
        coolant : str
            Coolant material name.
        """
        self.type = lattype
        self.nPins = n_pins
        self.pinRad = pin_radius
        self.pitch = pin_pitch
        self.interassWidth = inter_ass_width
        self.wrapWidth = wrap_width
        self.wrapMat = wrap_mat
        self.pinArea = self.nPins * ( np.pi * self.pinRad ** 2 )
        self.wetPerimeter = self.nPins * ( np.pi * 2 * self.pinRad )
        self.coolantMat = coolant
        # --- hexagonal lattice (LFRs)
        if lattype == 'H':
            inner_pitch = ass_pitch - 2 * inter_ass_width
            self.wrapArea = np.sqrt(3)/2 * (inner_pitch)**2 - np.sqrt(3)/2 * (inner_pitch-2*wrap_width)**2
            self.interassArea = np.sqrt(3)/2*(ass_pitch)**2 - np.sqrt(3)/2 * (inner_pitch)**2
            self.coolArea = np.sqrt(3)/2 * (inner_pitch-2*wrap_width)**2-self.pinArea
            self.flowArea = np.sqrt(3)/4 * pin_pitch - np.pi/2 * pin_radius ** 2
        # --- square lattice (LWRs)
        elif lattype == 'S':
            inner_pitch = ass_pitch-2*inter_ass_width
            self.wrapArea = inner_pitch**2-(inner_pitch-2*wrap_width)**2
            self.interassArea = ass_pitch**2-inner_pitch**2
            self.coolArea = (inner_pitch-2*wrap_width)**2-self.pinArea
            self.flowArea = pin_pitch**2-np.pi*pin_radius**2
        # --- circular cluster array in a hexagonal channel
        elif lattype == 'HC':
            inner_pitch = ass_pitch-2*inter_ass_width
            self.wrapArea = np.sqrt(3)/2*(inner_pitch)**2-np.sqrt(3)/2*(inner_pitch-2*wrap_width)**2
            self.interassArea = np.sqrt(3)/2*(ass_pitch)**2-np.sqrt(3)/2*(inner_pitch)**2
            self.coolArea = np.sqrt(3)/2*(inner_pitch-2*wrap_width)**2-self.pinArea
            self.flowArea = None
        else:
            raise GeometryError(f"Unknown type of geometry {lattype}!")

    def _from_dict(self, inpdict):
        """Parse object from dictionary.

        Parameters
        ----------
        inpdict : dict
            Input dictionary containing the class object (maybe read from 
            external file).
        """
        for k, v in inpdict.items():
            if isinstance(v, bytes):
                v = v.decode()
            setattr(self, k, v)


class PinGeometry:
    """Describe concentric pin regions sorted by outer radius.

    Parameters
    ----------
    pindata : dict or list, optional
        Material-to-radius mapping or list of material/radius pairs, with radii in cm.
    inpdict : dict, optional
        Serialized attributes used instead of the geometric input.

    Attributes
    ----------
    materials: list
        List of material strings.
    radii: np.array
        Array with pin radii in increasing order.
    """

    def __init__(self, pindata=None, inpdict=None):
        """Describe concentric pin regions sorted by outer radius.

        Parameters
        ----------
        pindata : dict or list, optional
            Material-to-radius mapping or list of material/radius pairs, with radii in cm.
        inpdict : dict, optional
            Serialized attributes used instead of the geometric input.
        """
        if inpdict is None:
            self._init(pindata)
        else:
            self._from_dict(inpdict)

    def _init(self, pindata):
        # parse materials and radii
        """Initialize the geometric attributes from the supplied dimensions.

        Parameters
        ----------
        pindata : dict or list
            Material-to-radius mapping or list of material/radius pairs, with radii in cm.
        """
        if isinstance(pindata, dict):
            mats = [k for k in pindata.keys()]
            radi = [v for v in pindata.values()]
        elif isinstance(pindata, list):
            mats = []
            radi = []
            for vals in pindata:
                mats.append(vals[0])
                radi.append(vals[1])
        # sort from smaller to larger
        idx = np.argsort(radi).tolist()
        mats = [mats[i] for i in idx]
        radi = np.asarray([radi[i] for i in idx])

        if "void" in mats[0] and radi.min() > 0:
            self.isAnnular = True
        else:
            self.isAnnular = False

        self.materials = mats
        self.radii = radi

    def _from_dict(self, inpdict):
        """Parse object from dictionary.

        Parameters
        ----------
        inpdict : dict
            Input dictionary containing the class object (maybe read from 
            external file).
        """
        for k, v in inpdict.items():
            if isinstance(v, bytes):
                v = v.decode()
            setattr(self, k, v)


class AxialConfig:
    """Build axial neutronics regions and homogenisation weights.

    Parameters
    ----------
    cuts : dict, optional
        Fine ``xscuts`` per assembly type and coarse axial ``zcuts`` in cm.
    splitz : array_like, optional
        Number of computational cells in each coarse axial interval.
    labels : dict, optional
        Region names mapped to plot labels; names are used when omitted.
    NE_dim : int, optional
        Spatial dimension, retained for compatibility; currently unused.
    assemblynames : iterable of str, optional
        Assembly type names in configuration order; required for a new configuration.
    colors : dict, optional
        Region names mapped to colors for fine-to-coarse mapping.
    inpdict : dict, optional
        Serialized attributes used instead of the geometric input.

    Attributes
    ----------
    cuts : ordered dict
        Dictionary with values ``AxialCuts`` objects assigned to assembly type
    zcuts : list
        List of cuts common to the whole reactor
    nZ: int
        Number of coarse axial intervals, equal to len(zcuts) - 1.
    cutsregions: ordered dict
        Dict containing the regions composing the various cuts
        of each assembly type. It is useful to identify the 
        regions involved in the the spatial homogenisation.
    cutslabels: ordered dict
        Dict containing the labels of the regions composing the various cuts
        of each assembly type. It is useful to identify the 
        regions involved in the the spatial homogenisation.
    cutsweights: ordered dict
        Dict containing the weight of each regions composing 
        the various cuts of each assembly type. 
        It is useful to identify the percentage of each
        regions involved in the the spatial homogenisation.
    regions: ordered dict
        Dict mapping the number identifying each region (integer) 
        with its name (string)
    labels: ordered dict
        Dict mapping the name of each region with its own label. More
        regions could share the same label.
    config_str: ordered dict
        Dict containing the axial regions (as string)
        inside each assembly type (dict keys).
    config: ordered dict
        Assembly type identifiers mapped to ordered lists of region identifiers.
    homogenised: bool
        Flag to indicate if regions are homogenised.
    splitz: np.array
        Number of elements in each axial region. The array has length
        equal to the number of zcuts -1.
    AxNodes: np.array
        Axial coordinates. The array has length
        equal to the sum of all the numbers in 
        splitz.
    dz: np.array
        Height of each axial element. The array has length
        equal to the sum of all the numbers in 
        splitz.
    """

    def __init__(self, cuts=None, splitz=None, labels=None,
                 NE_dim=3, inpdict=None, assemblynames=None,
                 colors=None):
        """Build axial neutronics regions and homogenisation weights.

        Parameters
        ----------
        cuts : dict, optional
            Fine ``xscuts`` per assembly type and coarse axial ``zcuts`` in cm.
        splitz : array_like, optional
            Number of computational cells in each coarse axial interval.
        labels : dict, optional
            Region names mapped to plot labels; names are used when omitted.
        NE_dim : int, optional
            Spatial dimension, retained for compatibility; currently unused.
        inpdict : dict, optional
            Serialized attributes used instead of the geometric input.
        assemblynames : iterable of str, optional
            Assembly type names in configuration order; required for a new configuration.
        colors : dict, optional
            Region names mapped to colors for fine-to-coarse mapping.
        """
        if inpdict is None:
            self._init(cuts, splitz, labels=labels, NE_dim=NE_dim,
                       assemblynames=assemblynames, colors=colors)
        else:
            self._from_dict(inpdict)

    def _init(self, cuts, splitz, labels=None, NE_dim=3, assemblynames=None, colors=None):
        """Initialize the geometric attributes from the supplied dimensions.

        Parameters
        ----------
        cuts : dict
            Fine ``xscuts`` per assembly type and coarse axial ``zcuts`` in cm.
        splitz : array_like
            Number of computational cells in each coarse axial interval.
        labels : dict
            Region names mapped to plot labels; names are used when omitted.
        NE_dim : int
            Spatial dimension, retained for compatibility; currently unused.
        assemblynames : iterable of str
            Assembly type names in configuration order; required for a new configuration.
        colors : dict
            Region names mapped to colors for fine-to-coarse mapping.
        """
        if isinstance(splitz, list):
            splitz = np.asarray(splitz, dtype=int)

        # cuts defining different material regions
        xscuts = cuts['xscuts']
        # homogenisation cuts
        self.zcuts = [float(z) for z in cuts['zcuts']]
        if len(self.zcuts) != len(set(self.zcuts)):
            raise GeometryError(f"Axial cuts are repeated and/or not sorted --> {cuts['zcuts']}")
        self.zcuts.sort()

        self.nZ = len(self.zcuts)-1
        if len(splitz) != self.nZ:
            raise OSError(f"Number of splitz ({len(splitz)}) does not match with number of cuts ({self.nZ})!")

        # initialise dict
        attributes = ['regions', 'labels', 'cuts', 'config', 'config_str',
                      'cutsregions', 'cutslabels', 'cutsweights', 'cutscolors']
        for at in attributes:
            self.__dict__[at] = MyDict()
        if labels is None:
            labels = MyDict()
            for asstype, cuts in xscuts.items():
                for r1, u1, l1 in cuts:
                    labels[r1] = r1

        homog = False
        nReg = 0
        iType = 0
        for asstype in assemblynames:
            iType += 1
            cuts = xscuts[asstype]
            # unpack lists
            up, lo, r, lb = [], [], [], []
            uap, lap, rap, lbp = up.append, lo.append, r.append, lb.append
            for r1, u1, l1 in cuts:
                rap(r1), uap(u1), lap(l1)
                if r1 in labels.keys():
                    lbp(labels[r1])
            # force ascending order to be consistent with FRENETIC
            idx = sorted(range(len(up)), key=lambda k: up[k])
            tmp1, tmp2, tmp3 = lo[:], r[:], lb[:]
            for i in idx:
                lo[i] = tmp1[i]
                r[i] = tmp2[i]
                # FIXME label should be mandatory argument
                lb[i] = tmp3[i]
            lbl = []
            if labels is None:
                labels.update()
            for ir in r:
                if ir in labels.keys():
                    lbl.append(labels[ir])
            self.cuts[asstype] = AxialCuts(up, lo, r, lbl)
            cuts = tuple(zip(r, lbl, lo, up))
            zr, zl, zw, col = self.mapFine2Coarse(cuts, self.zcuts, colors)
            self.cutsregions[asstype] = zr
            self.cutslabels[asstype] = zl
            self.cutsweights[asstype] = zw
            self.cutscolors[asstype] = col
            if not homog:
                # check if homogenisation is needed
                if any(y < 1 for y in zw['M1']):
                    homog = True

            regs = []
            regsapp = regs.append
            lbls = []
            lblsapp = lbls.append

            for k, val in zr.items():
                # loop over each axial region
                for iz in range(self.nZ):
                    if k == 'M1':
                        regsapp(val[iz])
                        lblsapp(labels[val[iz]])
                    else:
                        mystr = val[iz]
                        if mystr != 0: # mix name
                            regs[iz] = f'{regs[iz]} + {mystr}'
                            lbls[iz] = f'{lbls[iz]} + {labels[mystr]}'
            # make mixture name unique wrt iType and axial coordinates
            iMix = 1
            for jReg, r in enumerate(regs): # axial loop
                if '+' in r:
                    # update counter if mix already exists
                    if r in regs[:jReg]:
                        iMix += 1 
                    # add SAs type
                    regs[jReg] = f'{asstype}_n.{iMix}: {r}'
                    l = lbls[jReg]
                    lbls[jReg] = f'{l}'
            # get unique regions without changing list order
            ureg = set()
            ureg_add = ureg.add
            tmp_dict = {}
            for iz in range(self.nZ):
                if not (regs[iz] in ureg or ureg_add(regs[iz])):
                    if regs[iz] not in self.regions.values():
                        self.regions[self.nReg+1] = regs[iz]
                        self.labels[regs[iz]] = lbls[iz]
                        tmp_dict[regs[iz]] = self.nReg
                    else:
                        tmp_dict[regs[iz]] = list(self.regions.values()).index(regs[iz])+1
            # --- assign axial configuration of iType SA 
            self.config_str.update({asstype: regs})
            self.config.update({iType: [tmp_dict[r] for r in regs]})
        # --- assign homog. flag
        self.homogenised = homog
        if splitz is not None:
            self.splitz = splitz
            mesh, centers = AxialCuts.mesh1d(splitz, self.zcuts)
            self.AxNodes = centers
            self.dz = mesh[1:]-mesh[:-1]

    def _from_dict(self, inpdict):
        """Parse object from dictionary.

        Parameters
        ----------
        inpdict : dict
            Input dictionary containing the class object (maybe read from 
            external file).
        """
        mydicts = ['regions', 'labels', 'config', 
                    'config_str', 'cutsregions', 'cutslabels',
                    'cutsweights']
        for k, v in inpdict.items():
            if k in mydicts:
                setattr(self, k, MyDict(v))
            elif k == "cuts":
                self.cuts = {}
                for k2, v2 in v.items():
                    self.cuts[k2] = AxialCuts(inpdict=v2)
            else:
                setattr(self, k, v)

    @property
    def nReg(self):
        """Returns the number of NE axial regions.

        Returns
        -------
        int
            Number of NE regions in the object.
        """
        return len(self.regions)

    @staticmethod
    def mapFine2Coarse(cuts, zcuts, colors):
        """Generate dictionaries with region names, labels and weights for homogenisation.

        Parameters
        ----------
        cuts : iterable of tuple
            Fine regions as ``(region_name, label, lower_z, upper_z)`` tuples,
            ordered by axial position.
        zcuts : list
            List of cuts common to the whole reactor
        colors : dict or None
            Region-label-to-color mapping; omitted colors are stored as ``None``.

        Returns
        -------
        cutsregions : dict
            Region-name arrays by mixture component (M1, M2, ...).
        cutslabels : dict
            Matching label arrays.
        cutsweights : dict
            Axial overlap fractions used for homogenisation.
        cutscolors : dict
            Matching region colors.
        """
        NZ = len(zcuts)-1
        cutsregions = {'M1': np.zeros((NZ,), dtype=object)}
        cutslabels = {'M1': np.zeros((NZ,), dtype=object)}
        cutscolors = {'M1': np.zeros((NZ,), dtype=object)}
        cutsweights = {'M1': np.zeros((NZ,))}
        for iz in range(NZ): # loop over axial partitions
            lo, up = zcuts[iz], zcuts[iz+1]
            nmix = 1
            for r1, l1, lf, uf in cuts:
                if uf > lo and lf < up:
                    # --> belongs to partition
                    idx = f'M{nmix}'
                    if idx not in cutsregions.keys():
                        cutsregions[idx] = np.zeros((NZ,), dtype=object)
                        cutslabels[idx] = np.zeros((NZ,), dtype=object)
                        cutscolors[idx] = np.zeros((NZ,), dtype=object)
                        cutsweights[idx] = np.zeros((NZ,))

                    cutsregions[idx][iz] = r1
                    cutslabels[idx][iz] = l1
                    if colors is None:
                        cutscolors[idx][iz] = None
                    else:
                        if l1 not in colors.keys():
                            raise GeometryError(f"The color for region {l1} is missing from the .json input!")
                        else:
                            cutscolors[idx][iz] = colors[l1]
                    dzc = (up-lo)
                    isInCrs = lf >= lo and uf <= up
                    crssCrs = lf < lo or uf > up
                    if isInCrs or crssCrs: # (up-lf) < dzc or (uf-lo) < dzc: #(l1 >= lo and u1 < up) or (l1 > lo and u1 <= up):
                        nmix += 1
                        if isInCrs:
                            dzf = uf-lf
                        else:
                            if uf > up and lf < lo:
                                dzf = dzc # no homogenisation, only this region
                            elif lf < lo:
                                dzf = uf-lo
                            else:
                                dzf = up-lf
                        cutsweights[idx][iz] = dzf/dzc
                    else:
                        cutsweights[idx][iz] = 1

                elif lf >= up:
                    break
        # convert to list to avoid issue with h5 storage
        for k in cutsregions.keys():
            cutsregions[k] = cutsregions[k].tolist()
            cutslabels[k] = cutslabels[k].tolist()
            cutsweights[k] = cutsweights[k].tolist()
            cutscolors[k] = cutscolors[k].tolist()

        # sanity check on weights
        checkw = np.zeros((NZ, ))
        for m, wm in cutsweights.items():
            checkw += wm
        if np.any(abs(checkw-1) > 1E-5):
            raise OSError("Weights for homogenisation are not"
                            f" normalised in {m}!")
        return cutsregions, cutslabels, cutsweights, cutscolors


class AxialCuts:
    """Store and check axial material cuts.

    Parameters
    ----------
    up : array_like, optional
        Upper axial coordinates in cm; inconsistent bounds are swapped in place.
    lo : array_like, optional
        Lower axial coordinates in cm; must have the same length as ``up``.
    r : list of str, optional
        Region names in axial order.
    labels : list of str, optional
        Plot labels associated with the regions.
    inpdict : dict, optional
        Serialized attributes used instead of the geometric input.

    Attributes
    ----------
    upz: list
        Upper z-coordinate
    loz: list
        Lower z-coordinate
    reg: list
        String identifying the region within upz and lowz
    labels: list
        Label for the region within upz and lowz.
    """

    def __init__(self, up=None, lo=None, r=None, labels=None,
                 inpdict=None):
        """Store and check axial material cuts.

        Parameters
        ----------
        up : array_like, optional
            Upper axial coordinates in cm; inconsistent bounds are swapped in place.
        lo : array_like, optional
            Lower axial coordinates in cm; must have the same length as ``up``.
        r : list of str, optional
            Region names in axial order.
        labels : list of str, optional
            Plot labels associated with the regions.
        inpdict : dict, optional
            Serialized attributes used instead of the geometric input.
        """
        if inpdict is None:
            self._init(up, lo, r, labels)
        else:
            self._from_dict(inpdict)

    def _init(self, up, lo, r, labels):
        # -- check axial cuts consistency
        # check dimensions
        """Initialize the geometric attributes from the supplied dimensions.

        Parameters
        ----------
        up : array_like
            Upper axial coordinates in cm; inconsistent bounds are swapped in place.
        lo : array_like
            Lower axial coordinates in cm; must have the same length as ``up``.
        r : list of str
            Region names in axial order.
        labels : list of str
            Plot labels associated with the regions.
        """
        nelz = len(up)
        if nelz != len(lo):
            raise OSError('Upper and lower axial coordinates number mismatch!')

        # check order
        for nz in range(0, nelz):
            # swap if lower and upper are not consistent
            if up[nz] < lo[nz]:
                lo[nz], up[nz] = up[nz], lo[nz]

        for i in range(1, nelz-1):
            if lo[i+1] != up[i]:
                raise OSError('Some axial bin is void!')

        # check upz and loz are monotonically increasing/decreasing
        checkupz = (all(up[i] <= up[i+1] for i in range(len(up) - 1)) or
                    all(up[i] >= up[i+1] for i in range(len(up) - 1)))

        checkloz = (all(lo[i] <= lo[i+1] for i in range(len(lo) - 1)) or
                    all(lo[i] >= lo[i+1] for i in range(len(lo) - 1)))

        if not checkupz or not checkloz:
            raise OSError('Axial coordinates are not monotonic!' +
                          ' Check cuts or translation dz.')

        self.upz = up
        self.loz = lo
        self.reg = r
        self.labels = labels

    def _from_dict(self, inpdict):
        """Parse object from dictionary.

        Parameters
        ----------
        inpdict : dict
            Input dictionary containing the class object (maybe read from 
            external file).
        """
        for k, v in inpdict.items():
            setattr(self, k, v)

    def mesh1d(split, mesh0):
        """Compute nodes according to FRENETIC mesh1d.f90

        Parameters
        ----------
        split : np.array
            Array with axial split.
        mesh0 : list or np.array
            Iterable with axial boundaries.

        Returns
        -------
        mesh : np.array
            Axial mesh
        centers : np.array
            Centers of each axial cell
        
        """
        # --- 
        nelz = split.sum()
        mesh = np.zeros((nelz+1,))
        idz = 0
        for iz in range(len(mesh0)-1):
            dz = (mesh0[iz+1]-mesh0[iz])/split[iz]
            for i in range(split[iz]+1):
                mesh[idz+i] = mesh0[iz]+i*dz
            idz += split[iz]
        centers = (mesh[1:]+mesh[:-1])/2 
        return mesh, centers


class GeometryError(Exception):
    """Error raised by Geometry operations."""
    pass

