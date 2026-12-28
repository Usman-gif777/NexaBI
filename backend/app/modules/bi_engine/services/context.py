from dataclasses import dataclass

from app.core.exceptions import NotFoundError
from app.models.worksheet import Worksheet
from app.modules.bi_engine.services.dataset_loader import DatasetLoader
from app.repositories.bi_repository import BIRepository
from app.repositories.worksheet_repository import WorksheetRepository


@dataclass
class BIContext:
    worksheets: WorksheetRepository
    bi: BIRepository
    loader: DatasetLoader

    def worksheet(self, worksheet_id) -> Worksheet:
        ws = self.worksheets.get(worksheet_id)
        if ws is None:
            raise NotFoundError(f"Worksheet {worksheet_id} was not found.")
        return ws
