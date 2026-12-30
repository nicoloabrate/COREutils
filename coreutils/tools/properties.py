"""Liquid-lead thermophysical property correlations."""

import logging
logger = logging.getLogger(__name__)


class LeadProp():
    """Lead thermo-physical properties, provided by:
    `Handbook on Lead-bismuth Eutectic Alloy and Lead Properties, Materials
    Compatibility, Thermal-hydraulics and Technologies
    2007 Edition
    Chapter 2: Thermophysical and Electric Properties
    Section 2.10.1 (pag. 52)`

    """
    @staticmethod
    def density(T):
        """Calculate liquid-lead density.

        Parameters
        ----------
        T : float or numpy.ndarray
            Fluid temperature in K.

        Returns
        -------
        density : float or numpy.ndarray
            Property value in kg/m3.
        """
        return 11367-1.1944*T

    @staticmethod
    def specific_heat(T):
        """Calculate liquid-lead specific heat capacity.

        Parameters
        ----------
        T : numpy.ndarray
            Fluid temperature in K.

        Returns
        -------
        specific_heat : numpy.ndarray
            Property value in J/(kg K).

        Notes
        -----
        Uses ``max(T)`` for its validity check, so a scalar or plain list is not supported. Temperatures above 1300 K are logged without preventing evaluation.
        """
        A = 1.751E+02
        B = 4.961E-02
        C = 1.985E-05
        D = 2.099E-09
        E = 1.524E+06
        Tlim = 1300
        if max(T) > Tlim:
            logger.info(f"Inlet T > {Tlim} K, out of specific heat correlation range!")
        return A-B*T+C*(T**2)-D*(T**3)-E*(T**(-2))
    
    @staticmethod
    def conductivity(T):
        """Calculate liquid-lead thermal conductivity.

        Parameters
        ----------
        T : float
            Fluid temperature in K.

        Returns
        -------
        conductivity : float
            Property value in W/(m K).

        Notes
        -----
        Temperatures above 1300 K are logged without preventing evaluation.
        """
        A = 9.2E+00
        B = 1.1E-02
        Tlim = 1300
        if T > Tlim:
            logger.info(f"Inlet T > {Tlim} K, out of specific heat correlation range!")
        return A+B*T

    @staticmethod
    def viscosity(T):
        """Calculate liquid-lead dynamic viscosity.

        Parameters
        ----------
        T : float
            Fluid temperature in K.

        Returns
        -------
        viscosity : float
            Property value in Pa s.

        Notes
        -----
        Temperatures above 1470 K are logged. The current module does not import ``exp``, so evaluation raises ``NameError`` unless that name is supplied.
        """
        A = 4.550E-04
        B = 1.069E+03
        Tlim = 1470
        if T > Tlim:
            logger.info(f"Inlet T > {Tlim} K, out of specific heat correlation range!")
        return A*exp(B/T)

    @staticmethod
    def thermal_expansion_coefficient(T):
        """Calculate the liquid-lead volumetric thermal expansion coefficient.

        Parameters
        ----------
        T : float or numpy.ndarray
            Fluid temperature in K.

        Returns
        -------
        thermal_expansion_coefficient : float or numpy.ndarray
            Property value in 1/K.
        """
        A = 9.5169E+03
        return 1/(A-T)