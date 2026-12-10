"""The reference truck: a standard US 5-axle tractor-semitrailer.

The user enters the weight of the *load*; routing needs the weight of the
whole vehicle, and the legal limit applies to that total. The weather risk
rules in the assessment are defined on the load alone, so `risk.py` never
sees these numbers.
"""

from dataclasses import dataclass

M_PER_FT = 0.3048


@dataclass(frozen=True)
class Truck:
    empty_weight_lb: float
    length_ft: float
    width_ft: float
    height_ft: float
    legal_gross_limit_lb: float

    def gross_weight_lb(self, load_lb: float) -> float:
        return self.empty_weight_lb + load_lb

    def is_overweight(self, load_lb: float) -> bool:
        return self.gross_weight_lb(load_lb) > self.legal_gross_limit_lb

    @property
    def max_legal_load_lb(self) -> float:
        return self.legal_gross_limit_lb - self.empty_weight_lb

    @property
    def length_m(self) -> float:
        return self.length_ft * M_PER_FT

    @property
    def width_m(self) -> float:
        return self.width_ft * M_PER_FT

    @property
    def height_m(self) -> float:
        return self.height_ft * M_PER_FT


STANDARD_TRUCK = Truck(
    empty_weight_lb=35_000,
    length_ft=70,
    width_ft=8.5,
    height_ft=13.5,
    legal_gross_limit_lb=80_000,
)
