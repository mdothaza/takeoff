"""Data classes shared by the whole pipeline."""
from dataclasses import dataclass, field


@dataclass
class Manhole:
    """One manhole read off a drawing, with where it was found."""

    mh_id: str
    page: int                      # 1-based page number in the PDF
    x: float                       # position of the label on the page (PDF points)
    y: float
    surface_level: float | None = None
    invert_level: float | None = None
    offset: float | None = None
    aspro_required: bool | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def markup_id(self) -> str:
        """ID written on the PDF markup, so an Excel row can be traced back."""
        return f"TO-{self.page}-{self.mh_id.replace(' ', '')}"

    @property
    def depth(self) -> float | None:
        if self.surface_level is None or self.invert_level is None:
            return None
        return round(self.surface_level - self.invert_level, 3)

    @property
    def status(self) -> str:
        return "CHECK" if self.notes else "OK"
