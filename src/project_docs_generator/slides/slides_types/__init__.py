"""Slide types. Each module defines NAME, LAYOUT, DESCRIPTION, FIELDS, EXAMPLE and build(slide, data, canvas).

To add a type: create a module here and add it to ORDER.
"""

from . import (agenda, cards, closing, flow, milestone, process, section, showcase, statement, stats, status, tables,
               title, workflow)

ORDER = [title, agenda, section, statement, cards, stats, tables, process, flow, milestone, status, showcase,
         workflow, closing]
TYPES = {m.NAME: m for m in ORDER}
