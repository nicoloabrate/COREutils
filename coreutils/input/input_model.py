"""Input validation adapters."""

from pydantic import TypeAdapter, BaseModel
from typing import Any

class CaseInsensitiveAdapter(TypeAdapter[Any]):
    """Pydantic adapter lowercasing keys in directly nested dictionaries."""
    def validate_python(self, value: Any) -> Any:
        """Lower dictionary keys recursively before Pydantic validation.

        Parameters
        ----------
        value : object
            Input to normalize. Dictionaries inside lists are not traversed.

        Returns
        -------
        object
            Validated normalized input.
        """
        def __lower__(value: Any) -> Any:
            """Lower keys in directly nested dictionaries.

            Parameters
            ----------
            value : object
                Dictionary or leaf value to normalize.

            Returns
            -------
            object
                Dictionary with lower-case keys, or the unchanged leaf value.
            """
            if isinstance(value, dict):
                return {k.lower(): __lower__(v) for k, v in value.items()}
            return value

        value = __lower__(value)
        return super().validate_python(value)