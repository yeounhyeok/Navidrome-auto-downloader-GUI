from abc import ABC, abstractmethod
from typing import List

from metadata.models import MetadataCandidates, MetadataMatch


class MetadataProvider(ABC):
    name = "base"

    @abstractmethod
    def search(self, candidates: MetadataCandidates) -> List[MetadataMatch]:
        raise NotImplementedError

