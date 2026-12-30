"""Parse and normalize COREutils JSON input sections."""

import os
import json
import logging
from collections import OrderedDict
from coreutils.tools.utils import uppcasedict, lowcasedict
from coreutils.frenetic.frenetic_namelists import FreneticNamelist
from pathlib import Path

CImandatory = ()
GEmandatory = ('dim', 'shape', 'lattice_pitch', 'assembly') # 'lattice_pitch' only if shape!='1D', 'cuts' only in '1D'
NEmandatory = ('filename', 'assemblynames', 'rotation', 'cuts')
THmandatory = ('bcfile', 'massflowrate', 'temperature', 'rotation', 'pressure', 'bcnames', 'htdata')
# TODO add check on data types (e.g., rotation and dim must be integers)
# set to value in dict if this key is missing
setToValue = {
                'CI': {
                        'power': 1.,
                        'nSnap': 1,
                        'tEnd': 0.,
                        'coolant': None,
                      },
                'GE': {
                        'rotation': None,
                        'materials': None,
                        'pin': None,
                        'lattice': None,
                        'assembly': None,
                        'replaceSA': None,
                        'fren': True,
                        'axplot': False,
                        'radplot': False,
                        'SAcolors': None,
                      },
                'NE': {
                        'MMGCdata': None,
                        'labels': None,
                        'splitz': None,
                        'energy_grid_name': None,
                        'xscuts': None,
                        'zcuts': None,
                        'fren': True,
                        'config': None,
                        'replace': None,
                        'replaceSA': None,
                        'assemblylabel': None,
                        'regionslabel': None,
                        'axplot': False,
                        'radplot': False,
                        'SAcolors': None,
                        'AXcolors': None,
                        'worksheet': False,
                      },
                'TH': {
                        'fren': True,
                        'replace': None,
                        'nelems': None,
                        'nelref': None,
                        'zref': None,
                        'zmesh': None,
                        'HTconfig': None,
                        'BCconfig': None,
                        'BClabels': None,
                        'HTlabels' : None,
                        'BCs': None,
                        'axplot': False,
                        'radplot': False,
                        'SAcolors_TH': None,
                        'SAcolors_BC': None,
                        'worksheet': False,
                       },
                "FRENETIC-NML": None
              }

logger = logging.getLogger(__name__)



def parse(inp):
    """Parse .json input file.

    Parameters
    ----------
    inp : str
        Path for .json file.

    Returns
    -------
    CIargs : dict
        Common input arguments.
    GEargs : dict
        Geometry input arguments.
    NEargs : dict or None
        Neutronics arguments, or ``None`` when the section is absent.
    THargs : dict or None
        Thermal-hydraulic arguments, or ``None`` when the section is absent.
    FRNargs : dict or None
        FRENETIC namelist arguments, or ``None`` when the section is absent.

    Raises
    ------
    ParserError
        -Input file path is missing!
        -File %s is missing!
        -Something is wrong with the input .json file!
    """
    if isinstance(inp, str) is False:
        logger.critical("Input .json input file missing or not found!")
        raise ParserError("Input file path is missing!")

    # parse .json file
    try:
        with open(inp) as f:
            try:
                inp = json.load(f)
            except json.JSONDecodeError as err:
                print(err.args[0])
                logger.critical(err.args[0])
                raise ParserError(f"{err.args[0]} in {inp}")
    except FileNotFoundError:
        raise ParserError(f"File {inp} not found!")

    # assign default args
    NEargs, THargs = None, None
    FRNargs = None

    # parse .json dict
    if isinstance(inp, dict):

        # convert into an upper-case dict
        inp = uppcasedict(inp)
        # check NE, TH and other optional dictionaries
        if 'CI' in inp.keys():
            CIargs = __parseCI(inp['CI'])
        else:
            raise ParserError('CI input part is missing in .json file!')

        if 'GE' in inp.keys():
            GEargs = __parseGE(inp['GE'])
        else:
            raise ParserError('GE input part is missing in .json file!')

        dim = GEargs['dim']

        if 'NE' in inp.keys():
            NEargs = __parseNE(inp['NE'], dim)

        if 'TH' in inp.keys():
            if dim != 3:
                logger.warning(f'cannot write TH input for {dim}-D core')
            THargs = __parseTH(inp['TH'])

        if 'FRENETIC-NML' in inp.keys():
            FRNargs = __parseFRN(inp['FRENETIC-NML'], CIargs, GEargs, NEargs, THargs)

    else:
        raise ParserError(f"Input file {f} was not dumped into a dict by `json.load` method!")

    return CIargs, GEargs, NEargs, THargs, FRNargs


def __parseCI(inp):
    """Parse CI input from .json dict.

    Parameters
    ----------
    inp : dict
        json input.

    Returns
    -------
    CIargs : dict
        Dict of arguments.

    Raises
    ------
    ParserError
        Missing mandatory arguments.
    """
    # assign keys
    CIargs = {}
    # make keys lower case to be case insensitive
    inp = lowcasedict(inp)
    for k in inp.keys():
        CIargs[k] = inp[k]
    # --- parse mandatory keys
    for k in CImandatory:
        k = k.casefold()
        if k in inp.keys():
            pass
        else:
            raise ParserError(f'Mandatory {k} key missing in CI input file!')                            

    # check non-mandatory arguments
    if 'tEnd'.lower() not in inp.keys():
        logger.info("No final simulation time is provided in CI!")

    if 'nSnap'.lower() not in inp.keys():
        logger.info("No number of time profiles is provided in CI!")

    # set missing (not mandatory) keys to default value
    for k, v in setToValue['CI'].items():
        if k.lower() not in CIargs.keys():
            CIargs[k.lower()] = v
    
    if 'trans' not in CIargs.keys():
        CIargs['trans'] = True if CIargs['tEnd'.lower()] != 0 else False

    return CIargs


def __parseGE(inp):
    """Parse GE input from .json dict.

    Parameters
    ----------
    inp : dict
        json input.

    Returns
    -------
    GEargs : dict
        Dict of arguments.

    Raises
    ------
    ParserError
        Missing mandatory arguments.
    """
    # assign keys
    GEargs = {}
    # make keys lower case to be case insensitive
    inp = lowcasedict(inp)
    for k in inp.keys():
        GEargs[k] = inp[k]
    # --- parse mandatory keys
    for k in GEmandatory:
        k = k.casefold()
        if k in inp.keys():
            pass
        else:
            if k == 'shape' and GEargs['dim'] == 1:
                GEargs[k] = '1D'
            elif k == 'lattice_pitch' and GEargs['dim'] == 1:
                GEargs[k] = 1.1547005383792517**0.5
                pass
            else:
                raise ParserError(f'Mandatory {k} key missing in GE input file!')                            

    # check non-mandatory arguments
    if GEargs['dim'] != 1:
        warn_keys = ["pin", "lattice"]
        for k in warn_keys:
            if k.lower() not in inp.keys():
                logger.info(f"No {k} info is provided in GE!")

    # set missing (not mandatory) keys to default value
    for k, v in setToValue['GE'].items():
        if k.lower() not in GEargs.keys():
            GEargs[k.lower()] = v

    if GEargs['dim'] != 1:
        if not os.path.isabs(GEargs['filename']):
            p = str(Path(GEargs['filename']).resolve())
            logger.warning(f'relative path {GEargs["filename"]} converted into absolute path {str(p)}')
            GEargs['filename'] = p

    return GEargs


def __parseNE(inp, dim):
    """Parse NE input from .json dict.

    Parameters
    ----------
    inp : dict
        NE input.
    dim : int
        Number of spatial dimensions from the geometry section.

    Returns
    -------
    NEargs : dict
        Dict of arguments.

    Raises
    ------
    ParserError
        Missing mandatory arguments.
    """
    # make keys lower case to be case insensitive
    inp = lowcasedict(inp)
    # assign keys
    NEargs = {}
    for k in inp.keys():
        if k == 'cuts':
            NEargs['xscuts'] = inp[k]
        else:
            NEargs[k] = inp[k]
    # --- parse mandatory keys
    for k in NEmandatory:
        k = k.casefold()
        if k in inp.keys():
            pass
        else:
            # check mandatory args not needed for 1D and 2D
            if k in ['filename', 'assemblynames', 'rotation']:
                if dim == 1:
                    NEargs['filename'] = None
                    if 'assemblynames' not in NEargs.keys():
                        NEargs['assemblynames'] = ["slab"]
                    NEargs['rotation'] = None
                else:
                    raise ParserError(f"Mandatory '{k}' key missing in NE input file!")
            elif k == 'cuts':
                if dim != 2:
                    raise ParserError(f"Mandatory '{k}' key missing in NE input file!")
            elif k in ['energy_grid', 'energy_grid_name']:
                pass
            else:
                raise ParserError(f"Mandatory '{k}' key missing in NE input file!")

    # set missing (not mandatory) keys to default value
    for k, v in setToValue['NE'].items():
        if k.lower() not in NEargs.keys():
            NEargs[k.lower()] = v 

    # sanity check
    if dim != 1:
        if not os.path.isabs(NEargs['filename']):
            p = str(Path(NEargs['filename']).resolve())
            logger.warning(f'relative path {NEargs["filename"]} converted into absolute path {str(p)}')
            NEargs['filename'] = p
    return NEargs


def __parseTH(inp):
    """Parse TH input from .json dict.

    Parameters
    ----------
    inp : dict
        TH input.

    Returns
    -------
    THargs : dict
        Dict of arguments.

    Raises
    ------
    ParserError
        Missing mandatory arguments.
    """
    # make keys lower case to be case insensitive
    inp = lowcasedict(inp)
    # assign keys
    THargs = {}
    for k in inp.keys():
        THargs[k] = inp[k]
    # --- parse mandatory keys
    for k in THmandatory:
        k = k.casefold()
        if k in inp.keys():
            pass
        else:
            # check mandatory args not needed for 1D case
            if k in ['bcnames']:
                # in case of misplelling
                if 'bcnames' in inp.keys():
                    THargs[k.lower()] = inp['bcnames']
                else:
                    raise ParserError(f"Mandatory '{k}' key missing in TH input file!")
            else:
                raise ParserError(f"Mandatory '{k}' key missing in TH input file!")

    # set missing (not mandatory) keys to default value
    for k, v in setToValue['TH'].items():
        if k.lower() not in THargs.keys():
            THargs[k.lower()] = v

    # input sanity check
    if "nelems" in THargs:
        if "zmesh" not in THargs:
            raise ParserError("zmesh args needed for TH mesh!")
        if "nelref" in THargs:
            if "zref" not in THargs:
                raise ParserError("`zref` list with beginning and end of the mesh refinement zone is missing!")

    htdata = THargs["htdata"]
    mandatory_args = ["htc_corr", "frict_corr", "chan_coupling_corr"]

    if htdata is not None:
        if "data" not in htdata.keys():
            raise ParserError("'data' dict missing in HTdata dict in input .json file!")
        else:
            if isinstance(htdata["data"], dict):
                for thtype, v in htdata["data"].items():
                    v = lowcasedict(v)
                    for k in mandatory_args:
                        if k.casefold() not in v.keys():
                            raise ParserError(f"{k} is missing in HTdata['data'] dict in input .json!")
            else:
                raise ParserError("'data' key in HTdata dict in input .json should be associated with a dict!")

        if not os.path.isabs(htdata['filename']):
            p = str(Path(htdata['filename']).resolve())
            logger.warning(f'relative path {htdata["filename"]} converted into absolute path {str(p)}')
            htdata['filename'] = p

        if not os.path.isabs(THargs['bcfile']):
            p = str(Path(THargs['bcfile']).resolve())
            logger.warning(f'relative path {THargs["bcfile"]} converted into absolute path {str(p)}')
            THargs['bcfile'] = p

    return THargs


def __parseFRN(inp, CIargs, GEargs, NEargs, THargs):
    """Parse FRENETIC keywords from .json dict.

    Parameters
    ----------
    inp : dict
        FRENETIC-NML input.
    CIargs : dict
        Common input arguments.
    GEargs : dict
        Geometry input arguments.
    NEargs : dict
        Neutronic input arguments.
    THargs : dict
        Thermal-hydraulic input arguments.

    Returns
    -------
    FRNargs : dict
        Dict of arguments.

    Raises
    ------
    ParserError
        Missing mandatory arguments.
    """
    # make keys lower case to be case insensitive
    inp = lowcasedict(inp)
    # initialise FreneticNamelist
    frenml = FreneticNamelist()
    # assign default values
    FRNargs = FreneticNamelist().DefaultValue

    # --- check existence of mandatory keys or assign derivate values (many of them assigned later)
    NE = False if NEargs is None else True
    TH = False if THargs is None else True
    for inptype, lst in frenml.mandatory.items(): # check each input type
        for k in lst: # check each kw
            # check each argument
            if inptype == "NE" and NE:
                if k.lower() not in inp.keys():
                    if k == "SplitZ":
                        if "splitz" in NEargs.keys():
                            pass
                        elif CIargs["dim"] == 2:
                            pass
                        else:
                            raise ParserError(f"'splitz' kw is mandatory for FRENETIC-NML and is missing in .json file!")
                    else:
                        raise ParserError(f"Mandatory '{k}' key missing in FRENETIC-NML dict!")
            elif inptype == "TH" and TH:
                if GEargs["dim"] == 3:
                    if k.lower() not in inp.keys():
                        if k.lower() == "xLengt".lower():
                            if "zmesh" in THargs.keys():
                                pass
                            else:
                                raise ParserError(f"'zmesh' kw is mandatory for FRENETIC-NML but is missing in .json file!")
                        else:
                            raise ParserError(f"Mandatory '{k}' key missing in FRENETIC-NML dict!")
            # else:
            #     raise ParserError(f"Consistency check for {inptype} not implemented!")

    # override default value with keys provided by the user
    lowcaseFRNargs = [s.lower() for s in FRNargs.keys()]
    cassensFRNargs = [s for s in FRNargs.keys()]
    for k, v in inp.items():
        idx = lowcaseFRNargs.index(k.lower())
        FRNargs[cassensFRNargs[idx]] = v 

    return FRNargs


class ParserError(Exception):
    """Invalid or incomplete COREutils input."""
    pass