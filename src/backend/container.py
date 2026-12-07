"""Composition root: the one place that builds the object graph (manual dependency injection).

To swap an implementation (another LLM provider, a fake transcriber), change it here.
"""

from .ai.agenda_generator import AgendaGenerator
from .ai.agenda_tracker import AgendaTracker
from .ai.item_extractor import ItemExtractor
from .ai.meeting_assistant import MeetingAssistant
from .ai.minutes_writer import MinutesWriter
from .core.config import Config
from .infra.db.engine import create_session_factory, create_tables
from .infra.db.repositories import MeetingRepository, WorkspaceRepository
from .infra.documents.markitdown_converter import MarkItDownConverter
from .infra.llm.providers import GroqProvider, OpenRouterProvider
from .infra.llm.resilient_client import ResilientLLMClient
from .infra.storage.local_archive import LocalArchiveStorage
from .infra.stt.elevenlabs_realtime import ElevenLabsRealtimeTranscriber
from .services.agenda_service import AgendaService
from .services.document_service import DocumentService
from .services.extraction_service import ExtractionService
from .services.live_meeting import LiveMeetingService
from .services.meeting_service import MeetingService
from .services.minutes_service import MinutesService
from .services.qa_service import QAService
from .services.session_registry import SessionRegistry
from .services.settings_service import SettingsService
from .services.workspace_service import WorkspaceService

PRIMARY_MODEL = "openai/gpt-oss-20b"
FALLBACK_MODEL = "nvidia/nemotron-3.5-super-vl:free"


class Container:
    def __init__(self, config: Config):
        self.config = config
        self._db = create_session_factory(config.database_url, config.sql_echo)

        meetings = MeetingRepository(self._db)
        workspaces = WorkspaceRepository(self._db)
        self.registry = SessionRegistry(meetings, config.data_dir)

        primary = GroqProvider(PRIMARY_MODEL)
        llm = ResilientLLMClient([primary, primary, OpenRouterProvider(FALLBACK_MODEL)])

        self.settings = SettingsService(config.data_dir)
        self.meetings = MeetingService(self.registry, meetings, workspaces)
        self.workspaces = WorkspaceService(workspaces, self.registry)
        self.documents = DocumentService(self.registry, meetings, MarkItDownConverter())
        self.agenda = AgendaService(self.registry, meetings, AgendaGenerator(llm))
        self.extractions = ExtractionService(self.registry, ItemExtractor(llm))
        self.qa = QAService(self.registry, MeetingAssistant(llm))
        self.minutes = MinutesService(
            self.registry,
            meetings,
            MinutesWriter(llm),
            self.extractions,
            LocalArchiveStorage(config.data_dir / "archive"),
        )
        self.live = LiveMeetingService(
            self.registry, meetings, ElevenLabsRealtimeTranscriber(), AgendaTracker(llm), self.extractions
        )

    def start(self) -> None:
        create_tables(self._db)
        # Keys saved in the app replace the ones from .env, so they must be in place before the first request.
        self.settings.apply_saved()
